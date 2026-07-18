---
title: Agent Loop
tags:
  - agentforge
  - phase4
  - agent-loop
status: active
---

# Agent Loop

`AgentLoop` connects the implemented roles into one task execution:

1. `SimplePlanner` asks the LLM for a validated JSON `Plan`.
2. `Executor` runs tool-backed steps through `ToolRegistry` with one `run_id`.
3. The LLM receives the plan plus execution evidence and writes the final answer.

The loop uses two model calls. Planning receives tool schemas, while answer
synthesis receives only the goal and execution evidence. This prevents the
final-answer call from issuing untracked tool calls.

The current mainline is **plan-executor**. The OpenAI-compatible adapter also
supports native function-calling contracts (`ToolCall`, `LLMMessage.tool_calls`,
and `openai_schemas()`), but AgentLoop does not yet use an iterative ReAct loop.
That path remains foundation work for a future loop with tool-result messages,
maximum-step guards, and replanning after failures.

> [!note]
> Tool-backed steps may depend only on earlier tool-backed steps. Reasoning-only
> steps are deferred to final synthesis, so a tool step depending on one is
> rejected during planning instead of being silently blocked during execution.

## Structured Result

`AgentRunResult.to_dict()` and `to_json()` provide one stable output containing
the `run_id`, original `goal`, validated `plan` (including the Planner's
restated goal), per-step execution result, final answer, model names, and
planning/answer/total token usage. This is the boundary used by a future API
layer, UI, trace viewer, and evaluation suite.

> [!warning]
> API keys belong in the local `.env` file or process environment only. They
> must never appear in source files, documentation, tests, or commits.

## Real Provider Demo

Set `AGENTFORGE_OPENAI_BASE_URL`, `AGENTFORGE_OPENAI_API_KEY`, and
`AGENTFORGE_OPENAI_MODEL` in the ignored local `.env`, then run:

```powershell
Get-Content .env | ForEach-Object {
    if ($_ -match '^[^#=]+=.+') {
        $key, $value = $_ -split '=', 2
        Set-Item -Path "Env:$key" -Value $value
    }
}
python examples/run_agent_demo.py
```

The example prints the structured JSON result and writes local trace events.
