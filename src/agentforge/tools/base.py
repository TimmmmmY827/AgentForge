"""Shared contracts for tools that an agent can invoke."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
import re
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError


class ToolValidationError(ValueError):
    """Raised when tool arguments do not match the declared input schema."""


@dataclass(frozen=True, slots=True)
class ToolResult:
    """The normalized result of a tool invocation."""

    content: str
    is_error: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Abstract base class for agent-callable tools.

    ``parameters`` follows the object-shaped JSON Schema used by OpenAI-style
    function calling. The base class validates the full JSON Schema before
    delegating the actual work to ``_run``.
    """

    def __init__(
        self,
        *,
        name: str,
        description: str,
        parameters: Mapping[str, Any],
    ) -> None:
        if not name:
            raise ValueError("Tool name cannot be empty.")
        if not self._OPENAI_FUNCTION_NAME.fullmatch(name):
            raise ValueError(
                "Tool name must match OpenAI function naming rules: "
                "^[a-zA-Z0-9_-]{1,64}$."
            )
        if parameters.get("type") != "object":
            raise ValueError("Tool parameters must declare an object JSON Schema.")
        try:
            Draft202012Validator.check_schema(parameters)
        except SchemaError as error:
            raise ValueError(f"Tool parameters are not a valid JSON Schema: {error.message}") from error

        self._name = name
        self._description = description
        self._parameters = dict(parameters)
        self._validator = Draft202012Validator(self._parameters)

    @property
    def name(self) -> str:
        """Return the unique tool name exposed to the model."""
        return self._name

    @property
    def description(self) -> str:
        """Return the tool description shown to the model."""
        return self._description

    @property
    def parameters(self) -> Mapping[str, Any]:
        """Return the tool's object-shaped JSON Schema."""
        return self._parameters

    def to_openai_schema(self) -> dict[str, Any]:
        """Return the OpenAI-compatible function-tool definition."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def run(self, arguments: Mapping[str, Any]) -> ToolResult:
        """Validate model-provided arguments and execute the tool."""
        self._validate_arguments(arguments)
        return self._run(**arguments)

    @abstractmethod
    def _run(self, **arguments: Any) -> ToolResult:
        """Execute the tool after arguments have passed validation."""

    def _validate_arguments(self, arguments: Mapping[str, Any]) -> None:
        errors = sorted(
            self._validator.iter_errors(dict(arguments)),
            key=lambda error: list(error.absolute_path),
        )
        if not errors:
            return

        error = errors[0]
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        raise ToolValidationError(f"Invalid arguments at {location}: {error.message}")
    _OPENAI_FUNCTION_NAME = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
