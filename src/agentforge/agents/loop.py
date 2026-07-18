"""A minimal end-to-end loop that plans, executes tools, and answers."""

from dataclasses import dataclass
import json
from typing import Any
from uuid import uuid4

from agentforge.agents.executor import ExecutionResult, Executor
from agentforge.llms import BaseLLM, LLMMessage, LLMResponse, LLMUsage, MessageRole
from agentforge.observability.context import trace_run
from agentforge.planning import Plan, SimplePlanner
from agentforge.tools import ToolRegistry


@dataclass(frozen=True, slots=True)
class AgentRunResult:
    """The plan, execution evidence, and final model answer for one run."""

    run_id: str
    goal: str
    plan: Plan
    execution: ExecutionResult
    planning_response: LLMResponse
    response: LLMResponse

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of this complete agent run."""
        return {
            "run_id": self.run_id,
            "goal": self.goal,
            "plan": {
                "goal": self.plan.goal,
                "steps": [
                    {
                        "id": step.id,
                        "description": step.description,
                        "tool_name": step.tool_name,
                        "arguments": dict(step.arguments),
                        "depends_on": list(step.depends_on),
                    }
                    for step in self.plan.steps
                ]
            },
            "execution": [
                {
                    "step_id": step.step_id,
                    "status": step.status.value,
                    "result": (
                        {
                            "content": step.result.content,
                            "is_error": step.result.is_error,
                            "metadata": dict(step.result.metadata),
                        }
                        if step.result is not None
                        else None
                    ),
                    "error_message": step.error_message,
                    "blocked_by": list(step.blocked_by),
                }
                for step in self.execution.steps
            ],
            "answer": self.response.content,
            "models": {
                "planner": self.planning_response.model,
                "answer": self.response.model,
            },
            "usage": {
                "planning": self._usage_dict(self.planning_response.usage),
                "answer": self._usage_dict(self.response.usage),
                "total": self._usage_dict(
                    LLMUsage(
                        prompt_tokens=(
                            self.planning_response.usage.prompt_tokens
                            + self.response.usage.prompt_tokens
                        ),
                        completion_tokens=(
                            self.planning_response.usage.completion_tokens
                            + self.response.usage.completion_tokens
                        ),
                    )
                ),
            },
        }

    def to_json(self, *, indent: int | None = 2) -> str:
        """Serialize :meth:`to_dict` for a CLI, API response, or log sink."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @staticmethod
    def _usage_dict(usage: LLMUsage) -> dict[str, int]:
        return {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }


class AgentLoop:
    """Coordinate one planning, tool-execution, and answer-synthesis cycle."""

    _FINAL_ANSWER_PROMPT = """You are a helpful AI assistant.
Answer the user's goal using only the execution results supplied below. Be
clear about failures or unavailable information. Do not claim to have executed
steps that are marked failed, blocked, or deferred."""

    def __init__(self, *, llm: BaseLLM, tool_registry: ToolRegistry) -> None:
        self._llm = llm
        self._tool_registry = tool_registry
        self._planner = SimplePlanner(llm)
        self._executor = Executor(tool_registry)

    def run(self, goal: str, *, run_id: str | None = None) -> AgentRunResult:
        """Plan a goal, execute its tool steps, then synthesize a final answer."""
        active_run_id = run_id or str(uuid4())
        with trace_run(active_run_id):
            planning = self._planner.plan_with_response(
                goal, tool_schemas=self._tool_registry.openai_schemas()
            )
            plan = planning.plan
            execution = self._executor.execute(plan, run_id=active_run_id)
            response = self._llm.generate(
                (
                    LLMMessage(role=MessageRole.SYSTEM, content=self._FINAL_ANSWER_PROMPT),
                    LLMMessage(
                        role=MessageRole.USER,
                        content=self._final_answer_context(goal, plan, execution),
                    ),
                ),
            )
        return AgentRunResult(
            run_id=active_run_id,
            goal=goal,
            plan=plan,
            execution=execution,
            planning_response=planning.response,
            response=response,
        )

    @staticmethod
    def _final_answer_context(goal: str, plan: Plan, execution: ExecutionResult) -> str:
        evidence: dict[str, Any] = {
            "goal": goal,
            "plan": {
                "goal": plan.goal,
                "steps": [
                    {
                        "id": step.id,
                        "description": step.description,
                        "tool_name": step.tool_name,
                        "arguments": dict(step.arguments),
                        "depends_on": list(step.depends_on),
                    }
                    for step in plan.steps
                ],
            },
            "execution": [
                {
                    "step_id": step.step_id,
                    "status": step.status.value,
                    "content": step.result.content if step.result is not None else None,
                    "error_message": step.error_message,
                    "blocked_by": list(step.blocked_by),
                }
                for step in execution.steps
            ],
        }
        return "User goal and execution evidence:\n" + json.dumps(evidence, ensure_ascii=True)
