# AgentForge

AgentForge is a learning-oriented AI Agent project built for interview preparation and GitHub portfolio archival. It grows from a single-agent tool-calling loop into a production-shaped system with RAG, memory, multi-agent orchestration, runtime controls, observability, and evaluation.

## Goals

- Build a runnable AI Agent from scratch.
- Cover common AI Agent interview topics: Prompt design, Tool Calling, RAG, Memory, context compression, Multi-Agent orchestration, Runtime, Trace, and evaluation.
- Keep every phase documented and reproducible.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Project skeleton, docs, tests, GitHub archive | In progress |
| Phase 1 | Single Agent loop and Tool Registry | Planned |
| Phase 2 | RAG knowledge base | Planned |
| Phase 3 | Memory and context compression | Planned |
| Phase 4 | Multi-Agent orchestration | Planned |
| Phase 5 | Trace, logs, and CLI inspection | In progress |
| Phase 6 | Runtime, security, and Docker | Planned |
| Phase 7 | Evaluation and portfolio packaging | Planned |

## Architecture

```mermaid
flowchart TD
    U["User / CLI / Web UI"] --> API["FastAPI API Layer"]
    API --> C["Coordinator"]
    C --> P["Planner Agent"]
    C --> E["Executor Agent"]
    C --> R["Retriever Agent"]
    C --> V["Reviewer Agent"]
    E --> T["Tool Registry"]
    R --> KB["RAG Pipeline"]
    KB --> D["Document Parser"]
    KB --> VS["Vector Store"]
    C --> M["Memory Manager"]
    C --> TR["Trace & Metrics"]
    TR --> DB["SQLite / PostgreSQL"]
```

## Quick Start

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Tests

Run the unit test suite and code checks locally:

```bash
python -m pytest
python -m ruff check .
```

The GitHub Actions workflow runs the same checks on Python 3.11 and 3.12 for
every push and pull request.

## Repository Layout

```text
docs/       Design notes and interview explanations
examples/   Sample documents, tasks, and evaluation sets
src/        AgentForge source code
tests/      Unit tests
```

## Interview Knowledge Map

| Topic | Where it will live |
|---|---|
| Prompt design | `src/agentforge/prompts/` |
| Tool Calling | `src/agentforge/tools/` |
| RAG | `src/agentforge/rag/` |
| Memory | `src/agentforge/memory/` |
| Multi-Agent | `src/agentforge/agents/` |
| Planning | `src/agentforge/planning/` |
| Runtime and permissions | `src/agentforge/runtime/` |
| Trace and metrics | `src/agentforge/observability/` |
| Evaluation | `src/agentforge/evaluation/` |

## Current Status

The LLM abstraction, tool contracts and registry, FileTool, a simplified
Planner, Executor, Agent Loop, and persistent model/tool traces are
implemented. The Agent Loop feeds tool execution results back to the LLM for a
final answer.
