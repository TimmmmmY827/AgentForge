"""Execute tool-backed planning steps through the shared tool registry."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Mapping
from uuid import uuid4

from agentforge.planning import Plan, PlanStep
from agentforge.tools import ToolRegistry, ToolResult


class StepExecutionStatus(StrEnum):
    """Terminal states for a planned step during one executor run."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    DEFERRED = "deferred"


@dataclass(frozen=True, slots=True)
class StepExecution:
    """The outcome of executing, blocking, or deferring one plan step."""

    step_id: str
    status: StepExecutionStatus
    result: ToolResult | None = None
    error_message: str | None = None
    blocked_by: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """All outcomes produced while attempting to execute one plan."""

    run_id: str
    plan: Plan
    steps: tuple[StepExecution, ...]

    @property
    def is_successful(self) -> bool:
        """Return whether every executable step completed successfully."""
        return all(
            step.status in {StepExecutionStatus.SUCCEEDED, StepExecutionStatus.DEFERRED}
            for step in self.steps
        )


class Executor:
    """Run tool-backed plan steps in order and preserve dependency boundaries.

    Non-tool steps are deferred to the Agent Loop, which will later use the LLM
    to reason over the completed tool results.
    """

    def __init__(self, tool_registry: ToolRegistry) -> None:
        self._tool_registry = tool_registry

    def execute(self, plan: Plan, *, run_id: str | None = None) -> ExecutionResult:
        """Execute independent tool steps and return structured outcomes.

        A failed or deferred dependency blocks a dependent step. Independent
        steps still execute so callers receive as much useful information as
        possible from a single run.
        """
        execution_run_id = run_id or str(uuid4())
        outcomes: list[StepExecution] = []
        outcomes_by_id: dict[str, StepExecution] = {}

        for step in plan.steps:
            outcome = self._execute_step(step, outcomes_by_id, execution_run_id)
            outcomes.append(outcome)
            outcomes_by_id[step.id] = outcome

        return ExecutionResult(run_id=execution_run_id, plan=plan, steps=tuple(outcomes))

    def _execute_step(
        self,
        step: PlanStep,
        outcomes_by_id: Mapping[str, StepExecution],
        run_id: str,
    ) -> StepExecution:
        missing_dependencies = tuple(
            dependency for dependency in step.depends_on if dependency not in outcomes_by_id
        )
        if missing_dependencies:
            return StepExecution(
                step_id=step.id,
                status=StepExecutionStatus.FAILED,
                error_message=(
                    f"Step '{step.id}' has missing or later dependencies: "
                    f"{list(missing_dependencies)}."
                ),
                blocked_by=missing_dependencies,
            )
        blocked_by = tuple(
            dependency
            for dependency in step.depends_on
            if outcomes_by_id[dependency].status is not StepExecutionStatus.SUCCEEDED
        )
        if blocked_by:
            return StepExecution(
                step_id=step.id,
                status=StepExecutionStatus.BLOCKED,
                blocked_by=blocked_by,
            )
        if step.tool_name is None:
            return StepExecution(step_id=step.id, status=StepExecutionStatus.DEFERRED)

        try:
            result = self._tool_registry.execute(step.tool_name, step.arguments, run_id=run_id)
        except Exception as error:
            return StepExecution(
                step_id=step.id,
                status=StepExecutionStatus.FAILED,
                error_message=f"{type(error).__name__}: {error}",
            )

        if result.is_error:
            return StepExecution(
                step_id=step.id,
                status=StepExecutionStatus.FAILED,
                result=result,
                error_message=result.content,
            )
        return StepExecution(
            step_id=step.id,
            status=StepExecutionStatus.SUCCEEDED,
            result=result,
        )
