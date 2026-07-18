---
title: AgentForge Optimization Backlog
tags:
  - agentforge
  - optimization
  - backlog
status: active
---

# AgentForge Optimization Backlog

Record architecture and engineering improvements that are intentionally
deferred while the project is being built. See [[architecture|Architecture]]
for the system boundaries these items affect.

## O-001: Avoid Sending Every Tool Schema on Every LLM Call

- Status: Backlog
- Priority: Medium
- Area: Tool Calling / Token Cost

### Problem

The Agent Loop currently obtains all registered tools through
`ToolRegistry.openai_schemas()` and sends the full list with every LLM request.
As the number of tools grows, their names, descriptions, and JSON Schemas use
more context tokens even when most tools are irrelevant to the current task.

### Impact

- Higher input-token cost and request latency.
- Less context budget for user instructions, retrieved documents, and memory.
- More opportunities for the model to choose an irrelevant tool.

### Current Decision

Keep the full Schema list while AgentForge has only a few tools. This is easier
to understand and debug during the first Agent Loop implementation.

### Candidate Solutions

- Filter tools by task context and runtime permissions before each LLM call.
- Add a lightweight Tool Router that chooses a small tool group by intent.
- Retrieve top-K relevant tools from a tool-description index when the catalog
  becomes large.
- Consolidate genuinely similar tools behind a clear parameterized interface.

### Acceptance Criteria

- The Agent Loop can receive a selected subset of registered tools.
- The selected schemas remain valid OpenAI-compatible function definitions.
- Trace records show the number of tools and estimated Schema token cost per
  LLM call.
- Tool-selection tests cover both relevant-tool inclusion and irrelevant-tool
  exclusion.

## O-002: Define the Async Boundary for a Future API Layer

- Status: Backlog
- Priority: Medium
- Area: Runtime / API

### Problem

The current LLM and Tool contracts are synchronous, which keeps the learning
path direct. A future FastAPI layer must avoid blocking its event loop while
calling synchronous providers and tools.

### Current Decision

Keep the core synchronous through the first Agent Loop. When an API layer is
introduced, use a threadpool bridge for synchronous adapters or add explicit
async contracts and adapters; do not call blocking work directly from an async
route.

### Acceptance Criteria

- API endpoints do not block the event loop during LLM or tool execution.
- The selected sync/async boundary is documented and covered by an integration
  test.
