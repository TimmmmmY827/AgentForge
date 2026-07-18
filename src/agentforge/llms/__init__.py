"""LLM adapters and shared model contracts."""

from agentforge.llms.base import (
    BaseLLM,
    LLMMessage,
    LLMResponse,
    LLMUsage,
    MessageRole,
    ToolCall,
)
from agentforge.llms.mock import LLMCall, MockLLM
from agentforge.llms.openai_compatible import OpenAICompatibleLLM

__all__ = [
    "BaseLLM",
    "LLMMessage",
    "LLMCall",
    "LLMResponse",
    "LLMUsage",
    "MessageRole",
    "MockLLM",
    "OpenAICompatibleLLM",
    "ToolCall",
]
