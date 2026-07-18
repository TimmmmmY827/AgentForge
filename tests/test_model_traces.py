from datetime import UTC, datetime
import json

import pytest

from agentforge.llms import LLMMessage, LLMResponse, LLMUsage, MessageRole, MockLLM
from agentforge.main import main
from agentforge.observability.context import trace_run
from agentforge.observability import (
    InMemoryTraceRecorder,
    JsonlTraceRecorder,
    ModelCallStatus,
    ToolCallStatus,
    TracedLLM,
    read_jsonl_traces,
)


def test_traced_llm_records_model_metadata_and_preserves_run_id() -> None:
    recorder = InMemoryTraceRecorder()
    inner_llm = MockLLM(
        [
            LLMResponse(
                content="Done",
                model="provider-model",
                usage=LLMUsage(prompt_tokens=13, completion_tokens=8),
                finish_reason="stop",
            )
        ]
    )
    llm = TracedLLM(inner_llm, trace_recorder=recorder)

    with trace_run("run_123"):
        llm.generate(
            [LLMMessage(role=MessageRole.USER, content="Hello")],
            tools=[{"type": "function"}],
        )

    trace = recorder.model_calls[0]
    assert trace.run_id == "run_123"
    assert trace.model == "provider-model"
    assert trace.message_count == 1
    assert trace.tool_schema_count == 1
    assert trace.status is ModelCallStatus.SUCCEEDED
    assert trace.prompt_tokens == 13
    assert trace.completion_tokens == 8
    assert trace.finish_reason == "stop"
    assert trace.duration_ms >= 0


def test_traced_llm_records_failures() -> None:
    recorder = InMemoryTraceRecorder()
    llm = TracedLLM(MockLLM([]), trace_recorder=recorder)

    with trace_run("run_fail"), pytest.raises(RuntimeError, match="no scripted response"):
        llm.generate([LLMMessage(role=MessageRole.USER, content="Hello")])

    trace = recorder.model_calls[0]
    assert trace.run_id == "run_fail"
    assert trace.status is ModelCallStatus.FAILED
    assert trace.error_type == "RuntimeError"
    assert trace.error_message == "MockLLM has no scripted response remaining."


def test_jsonl_recorder_and_trace_cli_filter_by_run_id(tmp_path, capsys) -> None:
    recorder = JsonlTraceRecorder(tmp_path / "traces.jsonl")
    timestamp = datetime.now(UTC)
    recorder.record_model_call(
        run_id="run_123",
        model="mock-llm",
        message_count=2,
        tool_schema_count=1,
        status=ModelCallStatus.SUCCEEDED,
        started_at=timestamp,
        finished_at=timestamp,
        duration_ms=1.5,
        prompt_tokens=5,
        completion_tokens=3,
    )
    recorder.record_tool_call(
        run_id="run_other",
        tool_name="read_file",
        arguments={"path": "notes.txt"},
        status=ToolCallStatus.SUCCEEDED,
        started_at=timestamp,
        finished_at=timestamp,
        duration_ms=2.5,
    )

    assert [event["event_type"] for event in read_jsonl_traces(recorder.path)] == [
        "model_call",
        "tool_call",
    ]
    assert main(["trace", "show", str(recorder.path), "--run-id", "run_123"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {
            "schema_version": 1,
            "event_type": "model_call",
            "trace_id": recorder.model_calls[0].trace_id,
            "run_id": "run_123",
            "model": "mock-llm",
            "message_count": 2,
            "tool_schema_count": 1,
            "status": "succeeded",
            "started_at": timestamp.isoformat(),
            "finished_at": timestamp.isoformat(),
            "duration_ms": 1.5,
            "prompt_tokens": 5,
            "completion_tokens": 3,
            "finish_reason": None,
            "error_type": None,
            "error_message": None,
        }
    ]


def test_trace_reader_rejects_invalid_jsonl_and_cli_reports_help_or_bad_files(tmp_path, capsys) -> None:
    corrupted = tmp_path / "corrupted.jsonl"
    corrupted.write_text("not json\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSONL trace at line 1"):
        read_jsonl_traces(corrupted)

    assert main([]) == 0
    assert "usage: agentforge" in capsys.readouterr().out
    with pytest.raises(SystemExit) as error:
        main(["trace", "show", str(tmp_path / "missing.jsonl")])
    assert error.value.code == 2
