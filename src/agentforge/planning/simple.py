"""A small LLM-backed planner for decomposing a goal into typed steps."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import json
from typing import Any

from agentforge.llms import BaseLLM, LLMMessage, LLMResponse, MessageRole
from jsonschema import Draft202012Validator


class PlannerOutputError(ValueError):
    """Raised when an LLM response is not a valid AgentForge plan."""


@dataclass(frozen=True, slots=True)
class PlanStep:
    """One ordered unit of work proposed by a planner."""

    id: str
    description: str
    tool_name: str | None = None
    arguments: Mapping[str, Any] = field(default_factory=dict)
    depends_on: Sequence[str] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class Plan:
    """A validated, executable-in-principle plan for one user goal."""

    goal: str
    steps: Sequence[PlanStep]


@dataclass(frozen=True, slots=True)
class PlanningResult:
    """A parsed plan together with the LLM response that produced it."""

    plan: Plan
    response: LLMResponse


class SimplePlanner:
    """Ask an LLM to turn a goal into a small JSON plan.

    This planner only proposes work. A future Agent Loop will decide when and
    how to execute each tool-backed step.
    """

    _SYSTEM_PROMPT = """You are a task planner for an AI agent.
Return only a JSON object with this shape:
{
  "goal": "restated user goal",
  "steps": [
    {
      "id": "unique_step_id",
      "description": "what to do",
      "tool_name": "optional_registered_tool_name",
      "arguments": {},
      "depends_on": []
    }
  ]
}
Use tool_name only for a tool in the available tools list. Keep the plan concise.
"""

    def __init__(self, llm: BaseLLM) -> None:
        self._llm = llm

    def plan(
        self,
        goal: str,
        *,
        tool_schemas: Sequence[Mapping[str, Any]] = (),
    ) -> Plan:
        """Generate and validate a plan for ``goal`` in one LLM request."""
        return self.plan_with_response(goal, tool_schemas=tool_schemas).plan

    def plan_with_response(
        self,
        goal: str,
        *,
        tool_schemas: Sequence[Mapping[str, Any]] = (),
    ) -> PlanningResult:
        """Generate a plan while retaining the provider response metadata."""
        if not goal.strip():
            raise ValueError("Planning goal cannot be empty.")

        tool_parameters = self._tool_parameters(tool_schemas)
        messages = (
            LLMMessage(role=MessageRole.SYSTEM, content=self._SYSTEM_PROMPT),
            LLMMessage(
                role=MessageRole.USER,
                content=self._user_prompt(goal, tool_schemas),
            ),
        )
        response = self._llm.generate(messages, temperature=0)
        try:
            plan = self._parse_plan(response.content, tool_parameters)
        except PlannerOutputError:
            retry_messages = messages + (
                LLMMessage(role=MessageRole.ASSISTANT, content=response.content),
                LLMMessage(
                    role=MessageRole.USER,
                    content="Your previous response was invalid. Return only one valid JSON plan object.",
                ),
            )
            response = self._llm.generate(retry_messages, temperature=0)
            plan = self._parse_plan(response.content, tool_parameters)
        return PlanningResult(plan=plan, response=response)

    @staticmethod
    def _user_prompt(goal: str, tool_schemas: Sequence[Mapping[str, Any]]) -> str:
        return "User goal:\n" + goal + "\n\nAvailable tools:\n" + json.dumps(
            list(tool_schemas), ensure_ascii=True
        )

    @staticmethod
    def _tool_parameters(
        tool_schemas: Sequence[Mapping[str, Any]],
    ) -> dict[str, Mapping[str, Any]]:
        parameters_by_name: dict[str, Mapping[str, Any]] = {}
        for schema in tool_schemas:
            function = schema.get("function")
            if not isinstance(function, Mapping) or not isinstance(function.get("name"), str):
                raise ValueError("Each tool schema must contain function.name.")
            parameters = function.get("parameters")
            if not isinstance(parameters, Mapping):
                raise ValueError("Each tool schema must contain function.parameters.")
            parameters_by_name[function["name"]] = parameters
        return parameters_by_name

    def _parse_plan(self, content: str, tool_parameters: Mapping[str, Mapping[str, Any]]) -> Plan:
        try:
            payload = self._extract_json_object(content)
        except json.JSONDecodeError as error:
            raise PlannerOutputError("Planner response must be valid JSON.") from error

        if not isinstance(payload, Mapping):
            raise PlannerOutputError("Planner response must be a JSON object.")
        goal = self._required_string(payload, "goal", "plan")
        raw_steps = payload.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise PlannerOutputError("Plan steps must be a JSON array.")

        steps = tuple(self._parse_step(raw_step, tool_parameters) for raw_step in raw_steps)
        step_ids = {step.id for step in steps}
        if len(step_ids) != len(steps):
            raise PlannerOutputError("Plan step ids must be unique.")
        completed_step_ids: set[str] = set()
        for step in steps:
            unknown_dependencies = set(step.depends_on) - step_ids
            if unknown_dependencies:
                raise PlannerOutputError(
                    f"Step '{step.id}' has unknown dependencies: {sorted(unknown_dependencies)}."
                )
            if step.id in step.depends_on:
                raise PlannerOutputError(f"Step '{step.id}' cannot depend on itself.")
            later_dependencies = set(step.depends_on) - completed_step_ids
            if later_dependencies:
                raise PlannerOutputError(
                    f"Step '{step.id}' must depend only on earlier steps: "
                    f"{sorted(later_dependencies)}."
                )
            deferred_dependencies = {
                dependency
                for dependency in step.depends_on
                if next(candidate for candidate in steps if candidate.id == dependency).tool_name is None
            }
            if step.tool_name is not None and deferred_dependencies:
                raise PlannerOutputError(
                    f"Tool step '{step.id}' cannot depend on reasoning-only steps: "
                    f"{sorted(deferred_dependencies)}."
                )
            completed_step_ids.add(step.id)
        return Plan(goal=goal, steps=steps)

    def _parse_step(
        self,
        raw_step: Any,
        tool_parameters: Mapping[str, Mapping[str, Any]],
    ) -> PlanStep:
        if not isinstance(raw_step, Mapping):
            raise PlannerOutputError("Every plan step must be a JSON object.")
        step_id = self._required_string(raw_step, "id", "step")
        description = self._required_string(raw_step, "description", f"step '{step_id}'")
        tool_name = raw_step.get("tool_name")
        if tool_name is not None and (not isinstance(tool_name, str) or not tool_name):
            raise PlannerOutputError(f"Step '{step_id}' tool_name must be a string or null.")
        if tool_name and tool_name not in tool_parameters:
            raise PlannerOutputError(f"Step '{step_id}' references unknown tool '{tool_name}'.")
        arguments = raw_step.get("arguments", {})
        if not isinstance(arguments, Mapping):
            raise PlannerOutputError(f"Step '{step_id}' arguments must be a JSON object.")
        if tool_name:
            errors = sorted(
                Draft202012Validator(tool_parameters[tool_name]).iter_errors(dict(arguments)),
                key=lambda error: list(error.absolute_path),
            )
            if errors:
                error = errors[0]
                location = ".".join(str(part) for part in error.absolute_path) or "<root>"
                raise PlannerOutputError(
                    f"Step '{step_id}' has invalid arguments at {location}: {error.message}"
                )
        depends_on = raw_step.get("depends_on", [])
        if not isinstance(depends_on, list) or not all(isinstance(item, str) for item in depends_on):
            raise PlannerOutputError(f"Step '{step_id}' depends_on must be an array of strings.")
        return PlanStep(
            id=step_id,
            description=description,
            tool_name=tool_name,
            arguments=dict(arguments),
            depends_on=tuple(depends_on),
        )

    @staticmethod
    def _required_string(payload: Mapping[str, Any], key: str, subject: str) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise PlannerOutputError(f"The {subject} field '{key}' must be a non-empty string.")
        return value

    @staticmethod
    def _extract_json_object(content: str) -> Mapping[str, Any]:
        decoder = json.JSONDecoder()
        for index, character in enumerate(content):
            if character != "{":
                continue
            try:
                payload, _ = decoder.raw_decode(content[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(payload, Mapping):
                return payload
        raise json.JSONDecodeError("No JSON object found", content, 0)
