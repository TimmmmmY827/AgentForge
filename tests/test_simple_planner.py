import pytest

from agentforge.llms import LLMResponse, MockLLM
from agentforge.planning import PlannerOutputError, SimplePlanner


READ_FILE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "read_file",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}


def test_simple_planner_parses_a_tool_backed_plan() -> None:
    llm = MockLLM(
        [
            LLMResponse(
                content="""```json
{
  "goal": "Summarize the notes",
  "steps": [
    {
      "id": "read_notes",
      "description": "Read the notes file",
      "tool_name": "read_file",
      "arguments": {"path": "notes.md"},
      "depends_on": []
    },
    {
      "id": "summarize",
      "description": "Summarize the file contents",
      "depends_on": ["read_notes"]
    }
  ]
}
```""",
                model="mock-llm",
            )
        ]
    )
    planner = SimplePlanner(llm)
    schemas = [READ_FILE_SCHEMA]

    plan = planner.plan("Summarize the notes", tool_schemas=schemas)

    assert plan.goal == "Summarize the notes"
    assert [step.id for step in plan.steps] == ["read_notes", "summarize"]
    assert plan.steps[0].arguments == {"path": "notes.md"}
    assert plan.steps[1].depends_on == ("read_notes",)
    assert llm.calls[0].temperature == 0
    assert '"read_file"' in llm.calls[0].messages[1].content


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not json", "valid JSON"),
        (
            '{"goal":"Read","steps":[{"id":"read","description":"Read","tool_name":"missing"}]}',
            "unknown tool 'missing'",
        ),
        (
            '{"goal":"Read","steps":[{"id":"read","description":"Read","depends_on":["missing"]}]}',
            "unknown dependencies",
        ),
        (
            '{"goal":"Read","steps":[{"id":"finish","description":"Finish","depends_on":["read"]},{"id":"read","description":"Read"}]}',
            "only on earlier steps",
        ),
    ],
)
def test_simple_planner_rejects_invalid_model_output(content: str, message: str) -> None:
    planner = SimplePlanner(
        MockLLM(
            [
                LLMResponse(content=content, model="mock-llm"),
                LLMResponse(content=content, model="mock-llm"),
            ]
        )
    )

    with pytest.raises(PlannerOutputError, match=message):
        planner.plan("Read", tool_schemas=[READ_FILE_SCHEMA])


def test_simple_planner_extracts_json_from_explanatory_text_and_retries_once() -> None:
    llm = MockLLM(
        [
            LLMResponse(content="I cannot make a plan right now.", model="mock-llm"),
            LLMResponse(
                content='Here is the plan: {"goal":"Read","steps":[{"id":"read","description":"Read","tool_name":"read_file","arguments":{"path":"notes.md"}}]} Thanks!',
                model="mock-llm",
            ),
        ]
    )

    plan = SimplePlanner(llm).plan("Read", tool_schemas=[READ_FILE_SCHEMA])

    assert plan.steps[0].tool_name == "read_file"
    assert llm.call_count == 2
    assert "previous response was invalid" in llm.calls[1].messages[-1].content


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('{"goal":"Read","steps":[]}', "Plan steps must be a JSON array"),
        (
            '{"goal":"Read","steps":[{"id":"read","description":"Read","tool_name":"read_file","arguments":{"path":123}}]}',
            "invalid arguments",
        ),
        (
            '{"goal":"Read","steps":[{"id":"think","description":"Think"},{"id":"read","description":"Read","tool_name":"read_file","arguments":{"path":"notes.md"},"depends_on":["think"]}]}',
            "cannot depend on reasoning-only",
        ),
    ],
)
def test_simple_planner_rejects_invalid_plan_contracts(content: str, message: str) -> None:
    planner = SimplePlanner(
        MockLLM(
            [
                LLMResponse(content=content, model="mock-llm"),
                LLMResponse(content=content, model="mock-llm"),
            ]
        )
    )

    with pytest.raises(PlannerOutputError, match=message):
        planner.plan("Read", tool_schemas=[READ_FILE_SCHEMA])
