"""Provider-neutral model tracing wrapper."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from agentforge.llms import BaseLLM, LLMMessage, LLMResponse
from agentforge.observability.context import get_current_run_id
from agentforge.observability.trace import ModelCallStatus, TraceRecorder


class TracedLLM(BaseLLM):
    """Record success and failure metadata for every delegated LLM invocation."""

    def __init__(self, llm: BaseLLM, *, trace_recorder: TraceRecorder) -> None:
        super().__init__(model=llm.model)
        self._llm = llm
        self._trace_recorder = trace_recorder

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> LLMResponse:
        """Delegate a request and record metadata without retaining prompt text."""
        started_at = datetime.now(UTC)
        start_time = perf_counter()
        run_id = get_current_run_id()
        try:
            response = self._llm.generate(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
            )
        except Exception as error:
            self._record(
                run_id=run_id,
                messages=messages,
                tools=tools,
                started_at=started_at,
                start_time=start_time,
                status=ModelCallStatus.FAILED,
                error=error,
            )
            raise

        self._record(
            run_id=run_id,
            messages=messages,
            tools=tools,
            started_at=started_at,
            start_time=start_time,
            status=ModelCallStatus.SUCCEEDED,
            response=response,
        )
        return response

    def _record(
        self,
        *,
        run_id: str | None,
        messages: Sequence[LLMMessage],
        tools: Sequence[Mapping[str, Any]] | None,
        started_at: datetime,
        start_time: float,
        status: ModelCallStatus,
        response: LLMResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self._trace_recorder.record_model_call(
            run_id=run_id,
            model=response.model if response is not None else self.model,
            message_count=len(messages),
            tool_schema_count=len(tools) if tools is not None else 0,
            status=status,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            duration_ms=(perf_counter() - start_time) * 1_000,
            prompt_tokens=response.usage.prompt_tokens if response is not None else 0,
            completion_tokens=response.usage.completion_tokens if response is not None else 0,
            finish_reason=response.finish_reason if response is not None else None,
            error=error,
        )
