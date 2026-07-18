from types import SimpleNamespace

import pytest

from agentforge.llms import LLMMessage, MessageRole, OpenAICompatibleLLM, ToolCall


class FakeCompletions:
    def __init__(self, response) -> None:
        self.response = response
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        return self.response


def make_client(response):
    completions = FakeCompletions(response)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return client, completions


def test_openai_compatible_llm_serializes_request_and_normalizes_response() -> None:
    response = SimpleNamespace(
        model="test-model-2026",
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content="Hello!", tool_calls=None),
            )
        ],
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=4),
        model_dump=lambda mode: {"id": "chatcmpl_1", "mode": mode},
    )
    client, completions = make_client(response)
    llm = OpenAICompatibleLLM(model="configured-model", client=client)

    result = llm.generate(
        [
            LLMMessage(role=MessageRole.SYSTEM, content="Be concise."),
            LLMMessage(role=MessageRole.USER, content="Hello", name="Tim"),
        ],
        temperature=0.2,
        max_tokens=64,
    )

    assert completions.requests == [
        {
            "model": "configured-model",
            "messages": [
                {"role": "system", "content": "Be concise."},
                {"role": "user", "content": "Hello", "name": "Tim"},
            ],
            "temperature": 0.2,
            "max_completion_tokens": 64,
        }
    ]
    assert result.content == "Hello!"
    assert result.model == "test-model-2026"
    assert result.usage.total_tokens == 16
    assert result.raw is None


def test_openai_compatible_llm_omits_unset_controls_and_serializes_tool_history() -> None:
    response = SimpleNamespace(
        model="configured-model",
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Done", tool_calls=None))],
        usage=None,
    )
    client, completions = make_client(response)
    llm = OpenAICompatibleLLM(model="configured-model", client=client)

    llm.generate(
        [
            LLMMessage(
                role=MessageRole.ASSISTANT,
                content="",
                tool_calls=(ToolCall(id="call_1", name="read_file", arguments={"path": "README.md"}),),
            ),
            LLMMessage(role=MessageRole.TOOL, content="# AgentForge", tool_call_id="call_1"),
        ]
    )

    assert completions.requests == [
        {
            "model": "configured-model",
            "messages": [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "read_file",
                                "arguments": '{"path": "README.md"}',
                            },
                        }
                    ],
                },
                {"role": "tool", "content": "# AgentForge", "tool_call_id": "call_1"},
            ],
        }
    ]


def test_openai_compatible_llm_captures_raw_only_when_requested() -> None:
    response = SimpleNamespace(
        model="configured-model",
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Done", tool_calls=None))],
        usage=None,
        model_dump=lambda mode: {"id": "chatcmpl_1", "mode": mode},
    )
    client, _ = make_client(response)
    llm = OpenAICompatibleLLM(model="configured-model", client=client, capture_raw=True)

    result = llm.generate([LLMMessage(role=MessageRole.USER, content="Hello")])

    assert result.raw == {"id": "chatcmpl_1", "mode": "json"}


def test_openai_compatible_llm_can_use_legacy_max_tokens_parameter() -> None:
    response = SimpleNamespace(
        model="configured-model",
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Done", tool_calls=None))],
        usage=None,
    )
    client, completions = make_client(response)
    llm = OpenAICompatibleLLM(
        model="configured-model",
        client=client,
        max_tokens_parameter="max_tokens",
    )

    llm.generate([LLMMessage(role=MessageRole.USER, content="Hello")], max_tokens=64)

    assert completions.requests[0]["max_tokens"] == 64


def test_openai_compatible_llm_parses_tool_calls() -> None:
    tool_call = SimpleNamespace(
        id="call_1",
        function=SimpleNamespace(name="search_docs", arguments='{"query": "BaseLLM"}'),
    )
    response = SimpleNamespace(
        model="configured-model",
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(content=None, tool_calls=[tool_call]),
            )
        ],
        usage=None,
    )
    client, _ = make_client(response)
    llm = OpenAICompatibleLLM(model="configured-model", client=client)

    result = llm.generate(
        [LLMMessage(role=MessageRole.USER, content="Search BaseLLM")],
        tools=[{"type": "function", "function": {"name": "search_docs"}}],
    )

    assert result.content == ""
    assert result.requested_tool_call
    assert result.tool_calls[0].name == "search_docs"
    assert result.tool_calls[0].arguments == {"query": "BaseLLM"}


def test_openai_compatible_llm_rejects_empty_choices() -> None:
    client, _ = make_client(SimpleNamespace(choices=[]))
    llm = OpenAICompatibleLLM(model="configured-model", client=client)

    with pytest.raises(RuntimeError, match="no choices"):
        llm.generate([LLMMessage(role=MessageRole.USER, content="Hello")])
