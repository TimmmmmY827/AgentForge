"""Safe, read-only file access for agents."""

from pathlib import Path
from typing import Any

from agentforge.tools.base import BaseTool, ToolResult


class FileTool(BaseTool):
    """Read UTF-8 text files from a configured workspace directory."""

    def __init__(self, *, root: str | Path, max_bytes: int = 100_000) -> None:
        workspace_root = Path(root).resolve()
        if not workspace_root.is_dir():
            raise ValueError("FileTool root must be an existing directory.")
        if max_bytes <= 0:
            raise ValueError("FileTool max_bytes must be greater than zero.")

        super().__init__(
            name="read_file",
            description="Read a UTF-8 text file from the configured workspace.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path relative to the workspace root.",
                    }
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        )
        self._root = workspace_root
        self._max_bytes = max_bytes

    def _run(self, **arguments: Any) -> ToolResult:
        requested_path = arguments["path"]
        file_path = (self._root / requested_path).resolve()
        if not self._is_within_root(file_path):
            return ToolResult(content="The requested path is outside the workspace.", is_error=True)
        if not file_path.is_file():
            return ToolResult(content="The requested file does not exist.", is_error=True)

        size = file_path.stat().st_size
        if size > self._max_bytes:
            return ToolResult(
                content=(
                    f"The requested file is {size} bytes, which exceeds the "
                    f"{self._max_bytes}-byte read limit."
                ),
                is_error=True,
                metadata={"path": self._relative_path(file_path), "size_bytes": size},
            )

        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return ToolResult(
                content="The requested file is not valid UTF-8 text.",
                is_error=True,
                metadata={"path": self._relative_path(file_path), "size_bytes": size},
            )
        except OSError:
            return ToolResult(content="The requested file could not be read.", is_error=True)

        return ToolResult(
            content=content,
            metadata={"path": self._relative_path(file_path), "size_bytes": size},
        )

    def _is_within_root(self, file_path: Path) -> bool:
        try:
            file_path.relative_to(self._root)
        except ValueError:
            return False
        return True

    def _relative_path(self, file_path: Path) -> str:
        return file_path.relative_to(self._root).as_posix()
