"""Registration and dispatch for agent-callable tools."""

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from agentforge.observability import ToolCallStatus, TraceRecorder
from agentforge.tools.base import BaseTool, ToolResult


class ToolAlreadyRegisteredError(ValueError):
    """Raised when a tool name is registered more than once."""


class ToolNotFoundError(KeyError):
    """Raised when an agent requests an unknown tool name."""


class ToolRegistry:
    """Maintain named tools and dispatch validated tool calls to them."""

    def __init__(
        self,
        tools: Iterable[BaseTool] = (),
        *,
        trace_recorder: TraceRecorder | None = None,
    ) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._trace_recorder = trace_recorder
        for tool in tools:
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        """Register a tool under its declared name."""
        if tool.name in self._tools:
            raise ToolAlreadyRegisteredError(f"A tool named '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool:
        """Return a registered tool by name."""
        try:
            return self._tools[name]
        except KeyError as error:
            raise ToolNotFoundError(f"No tool named '{name}' is registered.") from error

    def execute(
        self,
        name: str,
        arguments: Mapping[str, Any],
        *,
        run_id: str | None = None,
    ) -> ToolResult:
        """Run a registered tool with model-provided arguments."""
        started_at = datetime.now(UTC)
        start_time = perf_counter()
        try:
            result = self.get(name).run(arguments)
        except Exception as error:
            self._record_trace(
                name=name,
                run_id=run_id,
                arguments=arguments,
                started_at=started_at,
                start_time=start_time,
                status=ToolCallStatus.FAILED,
                error=error,
            )
            raise

        status = ToolCallStatus.FAILED if result.is_error else ToolCallStatus.SUCCEEDED
        self._record_trace(
            name=name,
            run_id=run_id,
            arguments=arguments,
            started_at=started_at,
            start_time=start_time,
            status=status,
            result=result,
        )
        return result

    def openai_schemas(self) -> list[dict[str, Any]]:
        """Return schemas suitable for an OpenAI-compatible LLM request."""
        return [tool.to_openai_schema() for tool in self._tools.values()]

    def __contains__(self, name: object) -> bool:
        """Return whether a tool name is registered."""
        return name in self._tools

    def __len__(self) -> int:
        """Return the number of registered tools."""
        return len(self._tools)

    def _record_trace(
        self,
        *,
        name: str,
        run_id: str | None,
        arguments: Mapping[str, Any],
        started_at: datetime,
        start_time: float,
        status: ToolCallStatus,
        result: ToolResult | None = None,
        error: Exception | None = None,
    ) -> None:
        if self._trace_recorder is None:
            return

        self._trace_recorder.record_tool_call(
            run_id=run_id,
            tool_name=name,
            arguments=arguments,
            status=status,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            duration_ms=(perf_counter() - start_time) * 1_000,
            result_content_length=len(result.content) if result is not None else None,
            result_metadata=result.metadata if result is not None else None,
            error=error,
        )
