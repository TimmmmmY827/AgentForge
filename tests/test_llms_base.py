import pytest

from agentforge.llms import BaseLLM, LLMMessage, LLMResponse, LLMUsage, MessageRole, ToolCall


class EchoLLM(BaseLLM):
    def generate(
        self,
        messages,
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tools=None,
        run_id: str | None = None,
    ) -> LLMResponse:
        return LLMResponse(
            content=messages[-1].content,
            model=self.model,
            usage=LLMUsage(prompt_tokens=3, completion_tokens=4),
        )


def test_base_llm_requires_generate() -> None:
    with pytest.raises(TypeError):
        BaseLLM(model="abstract")  # type: ignore[abstract]


def test_llm_response_tracks_usage_and_model() -> None:
    llm = EchoLLM(model="mock-echo")

    response = llm.generate([LLMMessage(role=MessageRole.USER, content="hello")])

    assert response.content == "hello"
    assert response.model == "mock-echo"
    assert response.usage.total_tokens == 7
    assert not response.requested_tool_call


def test_llm_response_detects_tool_calls() -> None:
    response = LLMResponse(
        content="",
        model="mock-tool",
        tool_calls=(ToolCall(id="call_1", name="read_file", arguments={"path": "README.md"}),),
    )

    assert response.requested_tool_call
    assert response.tool_calls[0].arguments["path"] == "README.md"
