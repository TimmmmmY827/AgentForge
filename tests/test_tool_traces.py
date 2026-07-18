from pathlib import Path

import pytest

from agentforge.observability import InMemoryTraceRecorder, ToolCallStatus
from agentforge.tools import FileTool, ToolNotFoundError, ToolRegistry


def test_registry_records_successful_tool_calls(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge", encoding="utf-8")
    recorder = InMemoryTraceRecorder()
    registry = ToolRegistry([FileTool(root=tmp_path)], trace_recorder=recorder)

    registry.execute("read_file", {"path": "notes.txt"}, run_id="run_123")

    trace = recorder.tool_calls[0]
    assert trace.run_id == "run_123"
    assert trace.tool_name == "read_file"
    assert trace.arguments == {"path": "notes.txt"}
    assert trace.status == ToolCallStatus.SUCCEEDED
    assert trace.result_content_length == len("AgentForge")
    assert trace.result_metadata == {"path": "notes.txt", "size_bytes": 10}
    assert trace.error_message is None
    assert trace.duration_ms >= 0


def test_recorder_truncates_attributes_and_accepts_a_custom_sanitizer() -> None:
    recorder = InMemoryTraceRecorder()
    registry = ToolRegistry(trace_recorder=recorder)

    with pytest.raises(ToolNotFoundError):
        registry.execute("missing", {"content": "x" * 257})

    assert recorder.tool_calls[0].arguments == {"content": "<truncated string: 257 characters>"}

    custom_recorder = InMemoryTraceRecorder(attribute_sanitizer=lambda _: {"redacted": True})
    custom_registry = ToolRegistry(trace_recorder=custom_recorder)
    with pytest.raises(ToolNotFoundError):
        custom_registry.execute("missing", {"api_key": "secret"})

    assert custom_recorder.tool_calls[0].arguments == {"redacted": True}


def test_registry_records_tool_result_errors(tmp_path: Path) -> None:
    recorder = InMemoryTraceRecorder()
    registry = ToolRegistry([FileTool(root=tmp_path)], trace_recorder=recorder)

    result = registry.execute("read_file", {"path": "missing.txt"})

    trace = recorder.tool_calls[0]
    assert result.is_error
    assert trace.status == ToolCallStatus.FAILED
    assert trace.result_content_length == len("The requested file does not exist.")
    assert trace.error_type is None


def test_registry_records_exceptions_before_reraising_them() -> None:
    recorder = InMemoryTraceRecorder()
    registry = ToolRegistry(trace_recorder=recorder)

    with pytest.raises(ToolNotFoundError, match="No tool named 'missing' is registered"):
        registry.execute("missing", {})

    trace = recorder.tool_calls[0]
    assert trace.status == ToolCallStatus.FAILED
    assert trace.error_type == "ToolNotFoundError"
    assert trace.error_message == '"No tool named \'missing\' is registered."'
