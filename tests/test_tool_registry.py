import pytest

from agentforge.tools import FileTool, ToolAlreadyRegisteredError, ToolNotFoundError, ToolRegistry


def test_registry_registers_dispatches_and_exports_schemas(tmp_path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge", encoding="utf-8")
    file_tool = FileTool(root=tmp_path)
    registry = ToolRegistry([file_tool])

    result = registry.execute("read_file", {"path": "notes.txt"})

    assert len(registry) == 1
    assert "read_file" in registry
    assert registry.get("read_file") is file_tool
    assert result.content == "AgentForge"
    assert registry.openai_schemas() == [file_tool.to_openai_schema()]


def test_registry_rejects_duplicate_tool_names(tmp_path) -> None:
    registry = ToolRegistry([FileTool(root=tmp_path)])

    with pytest.raises(ToolAlreadyRegisteredError, match="already registered"):
        registry.register(FileTool(root=tmp_path))


def test_registry_rejects_unknown_tool_calls() -> None:
    registry = ToolRegistry()

    with pytest.raises(ToolNotFoundError, match="No tool named 'missing' is registered"):
        registry.execute("missing", {})
