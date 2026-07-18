import pytest

from agentforge.tools import BaseTool, ToolResult, ToolValidationError


class RepeatTool(BaseTool):
    def __init__(self) -> None:
        super().__init__(
            name="repeat",
            description="Repeat a message a chosen number of times.",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                    "times": {"type": "integer"},
                },
                "required": ["message"],
            },
        )

    def _run(self, **arguments) -> ToolResult:
        return ToolResult(content=arguments["message"] * arguments.get("times", 1))


def test_base_tool_requires_an_execution_implementation() -> None:
    with pytest.raises(TypeError):
        BaseTool(  # type: ignore[abstract]
            name="incomplete",
            description="An incomplete tool.",
            parameters={"type": "object"},
        )


def test_tool_runs_after_validating_arguments() -> None:
    tool = RepeatTool()

    result = tool.run({"message": "ha", "times": 2})

    assert result.content == "haha"
    assert not result.is_error
    assert tool.to_openai_schema() == {
        "type": "function",
        "function": {
            "name": "repeat",
            "description": "Repeat a message a chosen number of times.",
            "parameters": tool.parameters,
        },
    }


def test_tool_rejects_missing_or_invalid_arguments() -> None:
    tool = RepeatTool()

    with pytest.raises(ToolValidationError, match="'message' is a required property"):
        tool.run({})

    with pytest.raises(ToolValidationError, match="'two' is not of type 'integer'"):
        tool.run({"message": "ha", "times": "two"})


@pytest.mark.parametrize("name", ["contains space", "contains.dot", "x" * 65])
def test_tool_rejects_names_that_openai_cannot_accept(name: str) -> None:
    class InvalidNameTool(BaseTool):
        def _run(self, **arguments) -> ToolResult:
            return ToolResult(content="unused")

    with pytest.raises(ValueError, match="OpenAI function naming rules"):
        InvalidNameTool(
            name=name,
            description="Invalid tool name.",
            parameters={"type": "object"},
        )


def test_tool_rejects_invalid_json_schema() -> None:
    class InvalidSchemaTool(BaseTool):
        def _run(self, **arguments) -> ToolResult:
            return ToolResult(content="unused")

    with pytest.raises(ValueError, match="not a valid JSON Schema"):
        InvalidSchemaTool(
            name="invalid_schema",
            description="Invalid schema.",
            parameters={"type": "object", "required": "message"},
        )


def test_tool_validates_nested_fields_and_schema_constraints() -> None:
    class SearchTool(BaseTool):
        def __init__(self) -> None:
            super().__init__(
                name="search",
                description="Search documents.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "minLength": 2},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 5},
                        "filters": {
                            "type": "object",
                            "properties": {"source": {"enum": ["docs", "notes"]}},
                            "additionalProperties": False,
                        },
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            )

        def _run(self, **arguments) -> ToolResult:
            return ToolResult(content=arguments["query"])

    tool = SearchTool()

    with pytest.raises(ToolValidationError, match="query: 'a' is too short"):
        tool.run({"query": "a"})
    with pytest.raises(ToolValidationError, match="limit: 6 is greater than the maximum"):
        tool.run({"query": "agent", "limit": 6})
    with pytest.raises(ToolValidationError, match="filters.source: 'web' is not one of"):
        tool.run({"query": "agent", "filters": {"source": "web"}})
    with pytest.raises(ToolValidationError, match="Additional properties are not allowed"):
        tool.run({"query": "agent", "unknown": True})
