"""In-memory LLM adapter for deterministic tests and examples."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agentforge.llms.base import BaseLLM, LLMMessage, LLMResponse


@dataclass(frozen=True, slots=True)
class LLMCall:
    """One request captured by :class:`MockLLM`."""

    messages: Sequence[LLMMessage]
    temperature: float | None
    max_tokens: int | None
    tools: Sequence[Mapping[str, Any]] | None


class MockLLM(BaseLLM):
    """Return scripted responses without making a network request.

    Each invocation consumes one response in order and records the request.
    This makes agent behavior deterministic and directly inspectable in tests.
    """

    def __init__(
        self,
        responses: Sequence[LLMResponse],
        *,
        model: str = "mock-llm",
    ) -> None:
        super().__init__(model=model)
        self._responses = list(responses)
        self.calls: list[LLMCall] = []

    @property
    def call_count(self) -> int:
        """Return the number of generation requests received."""
        return len(self.calls)

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> LLMResponse:
        """Record a request and return the next scripted response."""
        self.calls.append(
            LLMCall(
                messages=tuple(messages),
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
            )
        )
        if not self._responses:
            raise RuntimeError("MockLLM has no scripted response remaining.")

        return self._responses.pop(0)
