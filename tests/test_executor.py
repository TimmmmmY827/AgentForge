from pathlib import Path

from agentforge.agents import Executor, StepExecutionStatus
from agentforge.observability import InMemoryTraceRecorder
from agentforge.planning import Plan, PlanStep
from agentforge.tools import FileTool, ToolRegistry


def test_executor_runs_tool_steps_and_defers_reasoning_steps(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge", encoding="utf-8")
    recorder = InMemoryTraceRecorder()
    executor = Executor(ToolRegistry([FileTool(root=tmp_path)], trace_recorder=recorder))
    plan = Plan(
        goal="Summarize notes",
        steps=(
            PlanStep(
                id="read_notes",
                description="Read the notes",
                tool_name="read_file",
                arguments={"path": "notes.txt"},
            ),
            PlanStep(
                id="summarize",
                description="Summarize the contents",
                depends_on=("read_notes",),
            ),
        ),
    )

    result = executor.execute(plan, run_id="run_123")

    assert result.run_id == "run_123"
    assert result.is_successful
    assert result.steps[0].status is StepExecutionStatus.SUCCEEDED
    assert result.steps[0].result is not None
    assert result.steps[0].result.content == "AgentForge"
    assert result.steps[1].status is StepExecutionStatus.DEFERRED
    assert recorder.tool_calls[0].run_id == "run_123"


def test_executor_blocks_dependents_after_a_tool_failure(tmp_path: Path) -> None:
    executor = Executor(ToolRegistry([FileTool(root=tmp_path)]))
    plan = Plan(
        goal="Read and summarize notes",
        steps=(
            PlanStep(
                id="read_notes",
                description="Read the notes",
                tool_name="read_file",
                arguments={"path": "missing.txt"},
            ),
            PlanStep(
                id="summarize",
                description="Summarize the contents",
                depends_on=("read_notes",),
            ),
        ),
    )

    result = executor.execute(plan)

    assert not result.is_successful
    assert result.steps[0].status is StepExecutionStatus.FAILED
    assert result.steps[0].error_message == "The requested file does not exist."
    assert result.steps[1].status is StepExecutionStatus.BLOCKED
    assert result.steps[1].blocked_by == ("read_notes",)


def test_executor_keeps_running_independent_steps_after_an_exception(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("AgentForge", encoding="utf-8")
    executor = Executor(ToolRegistry([FileTool(root=tmp_path)]))
    plan = Plan(
        goal="Read notes",
        steps=(
            PlanStep(id="missing_tool", description="Use a missing tool", tool_name="missing"),
            PlanStep(
                id="read_notes",
                description="Read the notes",
                tool_name="read_file",
                arguments={"path": "notes.txt"},
            ),
        ),
    )

    result = executor.execute(plan)

    assert result.steps[0].status is StepExecutionStatus.FAILED
    assert result.steps[0].error_message is not None
    assert result.steps[0].error_message.startswith("ToolNotFoundError:")
    assert result.steps[1].status is StepExecutionStatus.SUCCEEDED


def test_executor_returns_a_clear_failure_for_missing_dependencies(tmp_path: Path) -> None:
    executor = Executor(ToolRegistry([FileTool(root=tmp_path)]))
    plan = Plan(
        goal="Read notes",
        steps=(
            PlanStep(
                id="read_notes",
                description="Read the notes",
                tool_name="read_file",
                arguments={"path": "notes.txt"},
                depends_on=("missing",),
            ),
        ),
    )

    result = executor.execute(plan)

    assert result.steps[0].status is StepExecutionStatus.FAILED
    assert result.steps[0].blocked_by == ("missing",)
    assert result.steps[0].error_message == (
        "Step 'read_notes' has missing or later dependencies: ['missing']."
    )
