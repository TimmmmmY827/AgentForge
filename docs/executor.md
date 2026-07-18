---
title: Executor
tags:
  - agentforge
  - phase4
  - executor
status: active
---

# Executor

`Executor` consumes a [[planner|Plan]] and dispatches tool-backed steps through
`ToolRegistry`. Every execution receives one `run_id`, so the tool traces from a
single plan can be queried together.

## Step Outcomes

- `succeeded`: the tool completed and returned a normal `ToolResult`.
- `failed`: the tool returned an error result or raised an exception.
- `blocked`: an earlier dependency did not succeed.
- `deferred`: the step needs LLM reasoning rather than a direct tool call.

An Executor continues with independent steps after a failure, giving the later
Agent Loop the maximum available context. It deliberately does not call the
LLM or synthesize a final answer; that responsibility belongs to the Agent
Loop.
