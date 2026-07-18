# Roadmap

## Phase 0: Project Skeleton

- Initialize Git repository.
- Add Python project configuration.
- Add README and design docs.
- Add tests.
- Push to GitHub.

## Phase 1: Single Agent Loop

- Add LLM adapter.
- Add Tool Registry.
- Add File Tool.
- Add basic Agent Loop.
- Add Trace records.

## Phase 2: RAG Knowledge Base

- Add Markdown, PDF, and CSV parsing.
- Add chunking and embeddings.
- Add vector retrieval.
- Add citation output.

## Phase 3: Memory

- Add short-term memory.
- Add task state memory.
- Add long-term memory.
- Add context compression.

## Phase 4: Multi-Agent (In Progress)

- [x] Add simplified Planner.
- [x] Add Executor.
- [x] Connect planning, execution, and answer synthesis in an Agent Loop.
- [ ] Add Retriever and Reviewer.
- [ ] Add task board.
- [ ] Add retry and human confirmation hooks.

## Phase 5: Trace And Logs (In Progress)

- [x] Design model and tool trace data structures.
- [x] Record model calls, tool calls, duration, and errors.
- [x] Persist sanitized traces as JSONL.
- [x] Add a CLI for viewing traces by run ID.

## Phase 6: Runtime

- Add API routes.
- Add permissions, timeout, retry, and Docker deployment.

## Phase 7: Evaluation

- Add RAG evaluation set.
- Add Agent task evaluation.
- Add cost and latency report.
