---
title: Simplified Planner
tags:
  - agentforge
  - planning
  - phase4
status: active
---

# Simplified Planner

`SimplePlanner` transforms one user goal into a typed `Plan`. It makes one LLM
request and asks for JSON containing a restated goal and ordered `PlanStep`
objects.

Each step has a unique `id`, a `description`, optional `tool_name` and
`arguments`, plus `depends_on` for prerequisite steps. The Planner validates
the JSON structure, duplicate step IDs, dependency references, and tool names
against the schemas made available to it.

> [!note]
> Planning does not execute a tool. [[executor|Executor]] consumes a plan and
> executes its tool-backed steps through `ToolRegistry`. The later Agent Loop
> will feed those results back to the LLM.

## Boundary

- `SimplePlanner`: converts an intent into a validated plan.
- `ToolRegistry`: owns tool lookup, argument validation, execution, and traces.
- `Executor`: owns tool-step execution and dependency boundaries.
- Future Agent Loop: owns LLM reasoning and the final response.

This separation lets us test planning without model-network calls by using
`MockLLM`, and keeps planning policies replaceable as the project evolves.
