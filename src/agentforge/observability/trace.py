"""Trace contracts and an in-memory recorder for agent runtime events."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import uuid4


class ToolCallStatus(StrEnum):
    """The terminal status of a tool invocation."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


TraceAttributeSanitizer = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class TraceRecorder(Protocol):
    """Record tool-call traces without coupling callers to a storage backend."""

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


class InMemoryTraceRecorder:
    """Collect runtime traces for local development and tests."""

    def __init__(
        self,
        *,
        attribute_sanitizer: TraceAttributeSanitizer | None = None,
    ) -> None:
        self._tool_calls: list[ToolCallTrace] = []
        self._attribute_sanitizer = attribute_sanitizer or truncate_trace_attributes

    @property
    def tool_calls(self) -> tuple[ToolCallTrace, ...]:
        """Return recorded tool calls in execution order."""
        return tuple(self._tool_calls)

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
        self._tool_calls.clear()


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
