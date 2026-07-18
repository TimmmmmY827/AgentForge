"""Adapter for providers exposing the OpenAI Chat Completions API."""

import json
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from agentforge.llms.base import (
    BaseLLM,
    LLMMessage,
    LLMResponse,
    LLMUsage,
    ToolCall,
)


class OpenAICompatibleLLM(BaseLLM):
    """Call an OpenAI-compatible Chat Completions endpoint.

    Set ``base_url`` for compatible providers such as a hosted model gateway or
    local inference server. Supplying ``client`` is useful for tests and lets
    applications manage the underlying SDK client themselves.
    """

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        client: Any | None = None,
        capture_raw: bool = False,
        max_tokens_parameter: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens",
    ) -> None:
        super().__init__(model=model)
        self._client = client or self._create_client(api_key=api_key, base_url=base_url)
        self._capture_raw = capture_raw
        self._max_tokens_parameter = max_tokens_parameter

    @staticmethod
    def _create_client(*, api_key: str | None, base_url: str | None) -> Any:
        try:
            from openai import OpenAI
        except ImportError as error:
            raise RuntimeError(
                "The OpenAI-compatible adapter requires the 'openai' package. "
                "Install the 'openai' extra before creating this adapter: "
                "pip install -e '.[openai]'"
            ) from error

        options: dict[str, str] = {}
        if api_key is not None:
            options["api_key"] = api_key
        if base_url is not None:
            options["base_url"] = base_url
        return OpenAI(**options)

    def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> LLMResponse:
        """Send messages to the configured endpoint and normalize its response."""
        request: dict[str, Any] = {
            "model": self.model,
            "messages": [self._serialize_message(message) for message in messages],
        }
        if temperature is not None:
            request["temperature"] = temperature
        if max_tokens is not None:
            request[self._max_tokens_parameter] = max_tokens
        if tools is not None:
            request["tools"] = list(tools)

        completion = self._client.chat.completions.create(**request)
        if not completion.choices:
            raise RuntimeError("OpenAI-compatible endpoint returned no choices.")

        choice = completion.choices[0]
        message = choice.message
        usage = getattr(completion, "usage", None)
        return LLMResponse(
            content=message.content or "",
            model=getattr(completion, "model", self.model),
            usage=LLMUsage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
            ),
            tool_calls=tuple(self._parse_tool_call(call) for call in message.tool_calls or ()),
            finish_reason=choice.finish_reason,
            raw=self._serialize_raw_response(completion) if self._capture_raw else None,
        )

    @staticmethod
    def _serialize_message(message: LLMMessage) -> dict[str, Any]:
        serialized = {"role": message.role.value, "content": message.content}
        if message.name is not None:
            serialized["name"] = message.name
        if message.tool_call_id is not None:
            serialized["tool_call_id"] = message.tool_call_id
        if message.tool_calls:
            serialized["tool_calls"] = [
                {
                    "id": tool_call.id,
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "arguments": json.dumps(tool_call.arguments),
                    },
                }
                for tool_call in message.tool_calls
            ]
        return serialized

    @staticmethod
    def _parse_tool_call(tool_call: Any) -> ToolCall:
        arguments = json.loads(tool_call.function.arguments or "{}")
        if not isinstance(arguments, dict):
            raise ValueError("OpenAI-compatible tool call arguments must decode to a JSON object.")

        return ToolCall(
            id=tool_call.id,
            name=tool_call.function.name,
            arguments=arguments,
        )

    @staticmethod
    def _serialize_raw_response(completion: Any) -> Mapping[str, Any] | None:
        model_dump = getattr(completion, "model_dump", None)
        if model_dump is None:
            return None
        return model_dump(mode="json")
