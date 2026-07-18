import pytest

from agentforge.llms import LLMMessage, LLMResponse, MessageRole, MockLLM, ToolCall


def test_mock_llm_returns_scripted_responses_and_records_calls() -> None:
    expected = LLMResponse(content="first answer", model="mock-llm")
    llm = MockLLM([expected])
    messages = [LLMMessage(role=MessageRole.USER, content="What is an agent?")]
    tools = [{"name": "search_docs"}]

    response = llm.generate(messages, temperature=0.3, max_tokens=100, tools=tools)

    assert response is expected
    assert llm.call_count == 1
    assert llm.calls[0].messages == tuple(messages)
    assert llm.calls[0].temperature == 0.3
    assert llm.calls[0].max_tokens == 100
    assert llm.calls[0].tools == tools


def test_mock_llm_supports_scripted_tool_calls() -> None:
    llm = MockLLM(
        [
            LLMResponse(
                content="",
                model="mock-llm",
                tool_calls=(ToolCall(id="call_1", name="search_docs"),),
            )
        ]
    )

    response = llm.generate([LLMMessage(role=MessageRole.USER, content="Find BaseLLM")])

    assert response.requested_tool_call
    assert response.tool_calls[0].name == "search_docs"


def test_mock_llm_fails_when_scripted_responses_are_exhausted() -> None:
    llm = MockLLM([])

    with pytest.raises(RuntimeError, match="no scripted response"):
        llm.generate([LLMMessage(role=MessageRole.USER, content="hello")])

    assert llm.call_count == 1
