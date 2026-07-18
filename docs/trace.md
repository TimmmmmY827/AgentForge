---
title: Trace And Logs
tags:
  - agentforge
  - phase5
  - observability
status: active
---

# Trace And Logs

Phase 5 records the events that explain one Agent run. Model and tool events
share the same `run_id`, which makes a run replayable at the metadata level.
`TracedLLM` reads this identifier from a context-local value, keeping
observability metadata out of the provider-neutral `BaseLLM` contract.

## Data Model

- `ModelCallTrace`: model name, message/tool-schema counts, input/output tokens,
  finish reason, duration, status, and error metadata.
- `ToolCallTrace`: tool name, sanitized arguments and metadata, result length,
  duration, status, and error metadata.

Prompt text and full model output are deliberately not retained in Trace. Tool
attributes are truncated by default and can use an application-specific
sanitizer for PII redaction.

## Persistence And CLI

`JsonlTraceRecorder` appends events to a local JSONL file. The provider demo
writes to `storage/traces.jsonl`, which is ignored by Git.
Each event includes `schema_version: 1`; the reader validates the event type,
version, and required fields before returning it.

```powershell
agentforge trace show storage/traces.jsonl --run-id <run_id>
```

The command prints only the matching events as filtered JSON. The `run_id`
comes from the Agent's structured result.

When the `agentforge` script directory is not on `PATH`, use the equivalent:

```powershell
python -m agentforge trace show storage/traces.jsonl --run-id <run_id>
```
