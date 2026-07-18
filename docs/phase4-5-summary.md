---
title: Phase 4-5 Implementation Summary
tags:
  - agentforge
  - phase4
  - phase5
  - review
status: active
---

# Phase 4-5 Implementation Summary

Phase 4 turns a user goal into an executable Agent workflow. Phase 5 makes the
workflow observable: each model and tool call can be linked, inspected, and
persisted locally.

## Phase 4: Planning And Execution

### What Changed

1. Added a simplified Planner that asks the LLM to return a validatedJSON
   plan.
2. Added an Executor that runs tool-backed plan steps in dependency order.
3. Added an Agent Loop that joins planning, tool execution, and final-answer
   synthesis.
4. Added one unified `AgentRunResult` output with a JSON-friendly `to_dict()`
   and `to_json()` interface.
5. Added a provider-neutral real-provider demo using the existing
   OpenAI-compatible LLM adapter.

### Modules

| Module | Purpose |
|---|---|
| `planning.SimplePlanner` | Converts the user goal into a typed `Plan`; validates JSON shape, step IDs, dependencies, tool names, and arguments. |
| `planning.Plan` / `PlanStep` | The internal contract for a planned task and its ordered steps. |
| `planning.PlanningResult` | Retains both the parsed plan and its planning LLM response, including model and token metadata. |
| `agents.Executor` | Dispatches a tool-backed step to `ToolRegistry`; returns `succeeded`, `failed`, `blocked`, or `deferred`. |
| `agents.AgentLoop` | Orchestrates `Planner -> Executor -> final LLM answer` in one `run_id`. |
| `agents.AgentRunResult` | Combines the original goal, plan, execution outcomes, answer, model names, and total token usage for an API or UI. |
| `examples/run_agent_demo.py` | Runs a complete task using a configured OpenAI-compatible provider and prints the structured result. |

### Execution Flow

```mermaid
sequenceDiagram
    participant U as User
    participant L as AgentLoop
    participant P as SimplePlanner
    participant M as LLM
    participant E as Executor
    participant T as ToolRegistry

    U->>L: goal
    L->>P: plan(goal, run_id)
    P->>M: request plan JSON
    M-->>P: plan JSON
    P-->>L: Plan
    L->>E: execute(Plan, run_id)
    E->>T: execute tool steps
    T-->>E: ToolResult
    E-->>L: ExecutionResult
    L->>M: goal + execution evidence
    M-->>L: final answer
    L-->>U: AgentRunResult JSON
```

### Key Design Choices

- The Planner proposes work but never performs the work.
- The Executor performs only direct tool steps. A reasoning-only step is marked
  `deferred`; the Agent Loop performs the final LLM reasoning.
- Failed dependencies block dependent steps, but independent steps continue.
- The final answer receives execution evidence rather than direct tool access,
  preventing untracked tool calls during synthesis.

See [[planner]], [[executor]], and [[agent-loop]] for the detailed contracts.

## Phase 5: Trace And Logs

### What Changed

1. Extended the trace model from tool-only events to model and tool events.
2. Added the `TracedLLM` decorator so every `BaseLLM` implementation can emit
   model traces without provider-specific observability code.
3. Propagated the AgentLoop `run_id` into planning LLM calls, final-answer LLM
   calls, and tool calls.
4. Added `JsonlTraceRecorder` for append-only local trace persistence.
5. Added a command-line trace viewer with optional `run_id` filtering.

### Modules

| Module | Purpose |
|---|---|
| `observability.ModelCallTrace` | Captures model name, message/tool-schema counts, token usage, finish reason, duration, status, and error metadata. |
| `observability.ToolCallTrace` | Captures tool name, sanitized arguments, result length/metadata, duration, status, and error metadata. |
| `observability.TraceRecorder` | Protocol that decouples `ToolRegistry` and `TracedLLM` from a specific storage implementation. |
| `observability.InMemoryTraceRecorder` | Stores traces in memory for tests and local inspection. |
| `observability.JsonlTraceRecorder` | Stores the same sanitized events in memory and appends them to a JSONL file. |
| `observability.TracedLLM` | Decorates any `BaseLLM`, timing every model request and recording success or failure. |
| `agentforge trace show` | Reads a JSONL trace file and prints filtered JSON events, optionally for one run. |
| `agentforge.__main__` | Enables the portable `python -m agentforge ...` CLI form. |

### Trace Flow

```mermaid
flowchart LR
    AL["AgentLoop run_id"] --> PL["Planner LLM call"]
    AL --> EX["Executor tool call"]
    AL --> FA["Final-answer LLM call"]
    PL --> TL["TracedLLM"]
    FA --> TL
    TL --> TR["TraceRecorder"]
    EX --> TR
    TR --> MEM["InMemoryTraceRecorder"]
    TR --> JSONL["JsonlTraceRecorder"]
    JSONL --> CLI["agentforge trace show"]
```

### Privacy And Failure Handling

- Model prompts and full model outputs are not kept in Trace.
- Tool output content is represented by its length in `ToolCallTrace`; arguments
  and metadata are truncated by default and can use a custom PII sanitizer.
- Both model and tool exceptions are recorded with error type and message before
  the original exception is re-raised where appropriate.
- The provider demo writes traces to `storage/traces.jsonl`; `storage/` and
  `.env` are ignored by Git.

### Viewing One Run

```powershell
python -m agentforge trace show storage/traces.jsonl --run-id <run_id>
```

The `run_id` is included in the structured `AgentRunResult` JSON. The output
shows the planning model call, tool calls, and final-answer model call in their
recorded order.

See [[trace]] for the full Trace contract.

## Phase 4-5 Result

The project can now execute a real provider-backed task, return a structured
result, and expose the model/tool timeline needed to debug failures, inspect
latency, calculate token use, and support later API, evaluation, and UI work.
