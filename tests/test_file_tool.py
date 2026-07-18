from pathlib import Path

import pytest

from agentforge.tools import FileTool, ToolValidationError


def test_file_tool_reads_a_utf8_file_inside_the_workspace(tmp_path: Path) -> None:
    file_path = tmp_path / "notes.md"
    file_path.write_text("# AgentForge\n", encoding="utf-8")
    tool = FileTool(root=tmp_path)

    result = tool.run({"path": "notes.md"})

    assert result.content == "# AgentForge\n"
    assert not result.is_error
    assert result.metadata == {"path": "notes.md", "size_bytes": file_path.stat().st_size}


def test_file_tool_blocks_paths_outside_the_workspace(tmp_path: Path) -> None:
    tool = FileTool(root=tmp_path)

    result = tool.run({"path": "../private.txt"})

    assert result.is_error
    assert result.content == "The requested path is outside the workspace."


def test_file_tool_rejects_undeclared_arguments(tmp_path: Path) -> None:
    tool = FileTool(root=tmp_path)

    with pytest.raises(ToolValidationError, match="Additional properties are not allowed"):
        tool.run({"path": "notes.md", "unused": True})


def test_file_tool_reports_missing_non_text_and_oversized_files(tmp_path: Path) -> None:
    (tmp_path / "binary.bin").write_bytes(b"\xff\xfe")
    (tmp_path / "large.txt").write_text("12345", encoding="utf-8")
    tool = FileTool(root=tmp_path, max_bytes=4)

    missing = tool.run({"path": "missing.txt"})
    binary = tool.run({"path": "binary.bin"})
    oversized = tool.run({"path": "large.txt"})

    assert missing.is_error
    assert missing.content == "The requested file does not exist."
    assert binary.is_error
    assert binary.content == "The requested file is not valid UTF-8 text."
    assert oversized.is_error
    assert "exceeds the 4-byte read limit" in oversized.content
