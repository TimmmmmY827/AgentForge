"""Trace contracts and an in-memory recorder for agent runtime events."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
import json
from pathlib import Path
from threading import RLock
from typing import Any, Protocol
from uuid import uuid4


class ToolCallStatus(StrEnum):
    """The terminal status of a tool invocation."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ModelCallStatus(StrEnum):
    """The terminal status of a model invocation."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


TraceAttributeSanitizer = Callable[[Mapping[str, Any]], Mapping[str, Any]]
TRACE_SCHEMA_VERSION = 1


class TraceRecorder(Protocol):
    """Record model and tool traces without coupling callers to a storage backend."""

    def record_model_call(
        self,
        *,
        run_id: str | None,
        model: str,
        message_count: int,
        tool_schema_count: int,
        status: ModelCallStatus,
        started_at: datetime,
        finished_at: datetime,
        duration_ms: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        finish_reason: str | None = None,
        error: Exception | None = None,
    ) -> "ModelCallTrace": ...

    def record_tool_call(
        self,
        *,
        run_id: str | None,
        tool_name: str,
        arguments: Mapping[str, Any],
        status: ToolCallStatus,
        started_at: datetime,
        finished_at: datetime,
        duration_ms: float,
        result_content_length: int | None = None,
        result_metadata: Mapping[str, Any] | None = None,
        error: Exception | None = None,
    ) -> "ToolCallTrace": ...


@dataclass(frozen=True, slots=True)
class ToolCallTrace:
    """An audit record for one tool invocation."""

    trace_id: str
    run_id: str | None
    tool_name: str
    arguments: Mapping[str, Any]
    status: ToolCallStatus
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    result_content_length: int | None = None
    result_metadata: Mapping[str, Any] | None = None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class ModelCallTrace:
    """An audit record for one LLM request without retaining prompt content."""

    trace_id: str
    run_id: str | None
    model: str
    message_count: int
    tool_schema_count: int
    status: ModelCallStatus
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None
    error_type: str | None = None
    error_message: str | None = None


class InMemoryTraceRecorder:
    """Collect runtime traces for local development and tests."""

    def __init__(
        self,
        *,
        attribute_sanitizer: TraceAttributeSanitizer | None = None,
    ) -> None:
        self._tool_calls: list[ToolCallTrace] = []
        self._model_calls: list[ModelCallTrace] = []
        self._lock = RLock()
        self._attribute_sanitizer = attribute_sanitizer or truncate_trace_attributes

    @property
    def tool_calls(self) -> tuple[ToolCallTrace, ...]:
        """Return recorded tool calls in execution order."""
        with self._lock:
            return tuple(self._tool_calls)

    @property
    def model_calls(self) -> tuple[ModelCallTrace, ...]:
        """Return recorded model calls in execution order."""
        with self._lock:
            return tuple(self._model_calls)

    def record_model_call(
        self,
        *,
        run_id: str | None,
        model: str,
        message_count: int,
        tool_schema_count: int,
        status: ModelCallStatus,
        started_at: datetime,
        finished_at: datetime,
        duration_ms: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        finish_reason: str | None = None,
        error: Exception | None = None,
    ) -> ModelCallTrace:
        """Create and store one immutable model-call trace."""
        with self._lock:
            trace = ModelCallTrace(
                trace_id=str(uuid4()),
                run_id=run_id,
                model=model,
                message_count=message_count,
                tool_schema_count=tool_schema_count,
                status=status,
                started_at=started_at,
                finished_at=finished_at,
                duration_ms=duration_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                finish_reason=finish_reason,
                error_type=type(error).__name__ if error is not None else None,
                error_message=str(error) if error is not None else None,
            )
            self._model_calls.append(trace)
        return trace

    def record_tool_call(
        self,
        *,
        run_id: str | None,
        tool_name: str,
        arguments: Mapping[str, Any],
        status: ToolCallStatus,
        started_at: datetime,
        finished_at: datetime,
        duration_ms: float,
        result_content_length: int | None = None,
        result_metadata: Mapping[str, Any] | None = None,
        error: Exception | None = None,
    ) -> ToolCallTrace:
        """Create and store one immutable tool-call trace."""
        with self._lock:
            trace = ToolCallTrace(
                trace_id=str(uuid4()),
                run_id=run_id,
                tool_name=tool_name,
                arguments=self._attribute_sanitizer(arguments),
                status=status,
                started_at=started_at,
                finished_at=finished_at,
                duration_ms=duration_ms,
                result_content_length=result_content_length,
                result_metadata=(
                    self._attribute_sanitizer(result_metadata) if result_metadata is not None else None
                ),
                error_type=type(error).__name__ if error is not None else None,
                error_message=str(error) if error is not None else None,
            )
            self._tool_calls.append(trace)
        return trace

    def clear(self) -> None:
        """Remove all recorded traces."""
        with self._lock:
            self._tool_calls.clear()
            self._model_calls.clear()


class JsonlTraceRecorder(InMemoryTraceRecorder):
    """Persist sanitized traces as JSON Lines while retaining in-memory access."""

    def __init__(
        self,
        path: str | Path,
        *,
        attribute_sanitizer: TraceAttributeSanitizer | None = None,
    ) -> None:
        super().__init__(attribute_sanitizer=attribute_sanitizer)
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        """Return the JSONL file receiving trace events."""
        return self._path

    def record_model_call(self, **kwargs: Any) -> ModelCallTrace:
        """Store a model trace in memory and append it to JSONL."""
        with self._lock:
            trace = super().record_model_call(**kwargs)
            self._append("model_call", trace)
        return trace

    def record_tool_call(self, **kwargs: Any) -> ToolCallTrace:
        """Store a tool trace in memory and append it to JSONL."""
        with self._lock:
            trace = super().record_tool_call(**kwargs)
            self._append("tool_call", trace)
        return trace

    def _append(self, event_type: str, trace: ModelCallTrace | ToolCallTrace) -> None:
        event = {
            "schema_version": TRACE_SCHEMA_VERSION,
            "event_type": event_type,
            **asdict(trace),
        }
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event, ensure_ascii=False, default=_json_default) + "\n")


def read_jsonl_traces(path: str | Path, *, run_id: str | None = None) -> list[dict[str, Any]]:
    """Read persisted trace events, optionally restricted to one agent run."""
    events: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL trace at line {line_number}.") from error
            if not isinstance(event, dict):
                raise ValueError(f"Trace at line {line_number} must be a JSON object.")
            _validate_trace_event(event, line_number)
            if run_id is None or event.get("run_id") == run_id:
                events.append(event)
    return events


def _validate_trace_event(event: Mapping[str, Any], line_number: int) -> None:
    event_type = event.get("event_type")
    if event_type not in {"model_call", "tool_call"}:
        raise ValueError(f"Trace at line {line_number} has an unknown event_type.")
    if event.get("schema_version") != TRACE_SCHEMA_VERSION:
        raise ValueError(f"Trace at line {line_number} uses an unsupported schema version.")
    required_fields = {
        "model_call": {"model", "message_count", "prompt_tokens", "completion_tokens"},
        "tool_call": {"tool_name", "arguments", "result_content_length"},
    }
    common_fields = {"trace_id", "run_id", "status", "started_at", "finished_at", "duration_ms"}
    missing_fields = (common_fields | required_fields[event_type]) - event.keys()
    if missing_fields:
        raise ValueError(f"Trace at line {line_number} is missing fields: {sorted(missing_fields)}.")


def _json_default(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot serialize trace value of type {type(value).__name__}.")


def truncate_trace_attributes(attributes: Mapping[str, Any]) -> Mapping[str, Any]:
    """Limit retained trace attribute values while allowing a custom redactor."""
    return {key: _truncate_trace_value(value) for key, value in attributes.items()}


def _truncate_trace_value(value: Any, *, limit: int = 256) -> Any:
    if isinstance(value, str):
        if len(value) <= limit:
            return value
        return f"<truncated string: {len(value)} characters>"
    if isinstance(value, Mapping):
        return {key: _truncate_trace_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return [_truncate_trace_value(item) for item in value]
    if isinstance(value, (bytes, bytearray)):
        return f"<redacted {type(value).__name__}: {len(value)} bytes>"
    return value
