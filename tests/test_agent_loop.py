from pathlib import Path

from agentforge.agents import AgentLoop, StepExecutionStatus
from agentforge.llms import LLMResponse, LLMUsage, MockLLM
from agentforge.observability import InMemoryTraceRecorder, TracedLLM
from agentforge.tools import FileTool, ToolRegistry


def test_agent_loop_plans_executes_and_synthesizes_an_answer(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge covers tool calling.", encoding="utf-8")
    llm = MockLLM(
        [
            LLMResponse(
                content="""{
                    "goal": "Summarize notes",
                    "steps": [{
                        "id": "read_notes",
                        "description": "Read notes",
                        "tool_name": "read_file",
                        "arguments": {"path": "notes.txt"},
                        "depends_on": []
                    }]
                }""",
                model="mock-llm",
                usage=LLMUsage(prompt_tokens=3, completion_tokens=5),
            ),
            LLMResponse(
                content="AgentForge covers tool calling.",
                model="mock-llm",
                usage=LLMUsage(prompt_tokens=7, completion_tokens=11),
            ),
        ]
    )
    recorder = InMemoryTraceRecorder()
    loop = AgentLoop(
        llm=llm,
        tool_registry=ToolRegistry([FileTool(root=tmp_path)], trace_recorder=recorder),
    )

    result = loop.run("Summarize notes", run_id="run_123")

    assert result.run_id == "run_123"
    assert result.execution.steps[0].status is StepExecutionStatus.SUCCEEDED
    assert result.response.content == "AgentForge covers tool calling."
    assert llm.call_count == 2
    assert "AgentForge covers tool calling." in llm.calls[1].messages[1].content
    assert recorder.tool_calls[0].run_id == "run_123"
    payload = result.to_dict()
    assert payload["goal"] == "Summarize notes"
    assert payload["plan"]["goal"] == "Summarize notes"
    assert payload["plan"]["steps"][0]["tool_name"] == "read_file"
    assert payload["execution"][0]["status"] == "succeeded"
    assert payload["execution"][0]["result"]["content"] == "AgentForge covers tool calling."
    assert payload["usage"]["total"] == {
        "prompt_tokens": 10,
        "completion_tokens": 16,
        "total_tokens": 26,
    }
    assert '"run_id": "run_123"' in result.to_json()


def test_agent_loop_records_model_and_tool_traces_under_one_run_id(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge", encoding="utf-8")
    recorder = InMemoryTraceRecorder()
    llm = TracedLLM(
        MockLLM(
            [
                LLMResponse(
                    content='{"goal":"Read","steps":[{"id":"read","description":"Read","tool_name":"read_file","arguments":{"path":"notes.txt"}}]}',
                    model="mock-llm",
                ),
                LLMResponse(content="AgentForge", model="mock-llm"),
            ]
        ),
        trace_recorder=recorder,
    )
    loop = AgentLoop(
        llm=llm,
        tool_registry=ToolRegistry([FileTool(root=tmp_path)], trace_recorder=recorder),
    )

    loop.run("Read", run_id="run_123")

    assert [trace.run_id for trace in recorder.model_calls] == ["run_123", "run_123"]
    assert [trace.run_id for trace in recorder.tool_calls] == ["run_123"]


def test_agent_loop_returns_a_final_answer_after_a_tool_failure(tmp_path: Path) -> None:
    llm = MockLLM(
        [
            LLMResponse(
                content='{"goal":"Read","steps":[{"id":"read","description":"Read","tool_name":"read_file","arguments":{"path":"missing.txt"}}]}',
                model="mock-llm",
            ),
            LLMResponse(content="The file could not be read.", model="mock-llm"),
        ]
    )
    loop = AgentLoop(llm=llm, tool_registry=ToolRegistry([FileTool(root=tmp_path)]))

    result = loop.run("Read")

    assert result.execution.steps[0].status is StepExecutionStatus.FAILED
    assert result.to_dict()["execution"][0]["error_message"] == "The requested file does not exist."
    assert result.response.content == "The file could not be read."
