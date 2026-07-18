"""Shared contracts for language model adapters.

The rest of AgentForge talks to LLMs through this module so model providers can
change without leaking provider-specific response shapes into agents or tools.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class MessageRole(StrEnum):
    """Supported chat message roles."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """A provider-neutral chat message."""

    role: MessageRole
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: Sequence["ToolCall"] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A structured tool call requested by the model."""

    id: str
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LLMUsage:
    """Token accounting returned by an LLM provider."""

    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """Return total tokens consumed by the request."""
        return self.prompt_tokens + self.completion_tokens


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """A provider-neutral model response."""

    content: str
    model: str
    usage: LLMUsage = field(default_factory=LLMUsage)
    tool_calls: Sequence[ToolCall] = field(default_factory=tuple)
    finish_reason: str | None = None
    raw: Mapping[str, Any] | None = None

    @property
    def requested_tool_call(self) -> bool:
        """Return whether the model requested at least one tool call."""
        return len(self.tool_calls) > 0


class BaseLLM(ABC):
    """Abstract base class for all language model adapters."""

    def __init__(self, *, model: str) -> None:
        self._model = model

    @property
    def model(self) -> str:
        """Return the configured provider model name."""
        return self._model

    @abstractmethod
    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> LLMResponse:
        """Generate a response from chat messages.

        Args:
            messages: Provider-neutral chat messages.
            temperature: Sampling temperature.
            max_tokens: Optional provider output token cap.
            tools: Optional provider-neutral tool schemas.
        """
