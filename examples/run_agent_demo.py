"""Run one real AgentLoop task against an OpenAI-compatible endpoint."""

import os
from pathlib import Path

from agentforge.agents import AgentLoop
from agentforge.llms import OpenAICompatibleLLM
from agentforge.observability import JsonlTraceRecorder, TracedLLM
from agentforge.tools import FileTool, ToolRegistry


def main() -> None:
    """Read the sample note through FileTool and ask the LLM for a summary."""
    api_key = os.getenv("AGENTFORGE_OPENAI_API_KEY")
    if not api_key:
        raise SystemExit(
            "Missing AGENTFORGE_OPENAI_API_KEY. Set it in local .env or the process environment."
        )
    project_root = Path(__file__).resolve().parents[1]
    trace_recorder = JsonlTraceRecorder(project_root / "storage" / "traces.jsonl")
    llm = TracedLLM(
        OpenAICompatibleLLM(
            model=os.environ.get("AGENTFORGE_OPENAI_MODEL", "glm-5.2"),
            api_key=api_key,
            base_url=os.environ.get(
                "AGENTFORGE_OPENAI_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/"
            ),
            max_tokens_parameter="max_tokens",
        ),
        trace_recorder=trace_recorder,
    )
    loop = AgentLoop(
        llm=llm,
        tool_registry=ToolRegistry([FileTool(root=project_root)], trace_recorder=trace_recorder),
    )
    result = loop.run(
        "Read examples/documents/agent_notes.md and summarize what AgentForge covers."
    )
    print(result.to_json())


if __name__ == "__main__":
    main()
