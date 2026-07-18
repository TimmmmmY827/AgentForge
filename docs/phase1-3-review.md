---
title: AgentForge Phase 1–3 代码评审与改进清单
tags:
  - agentforge
  - review
  - backlog
status: active
---

# AgentForge Phase 1–3 代码评审与改进清单

对 Phase 1–3 已完成的 LLM 抽象层、工具系统、可观测性与打包配置做的一次评审。
**有意延后**的架构型优化（如工具 Schema 的 token 成本）见 [[optimization-backlog]]，本清单聚焦"应修"项。

## 优先级

- **P0**：进入 Agent Loop 之前应先解决，避免日后回改。
- **P1**：契约 / 正确性问题，建议尽快修。
- **P2**：收尾型清理，可并入一次提交。

---

## 一、阻塞 Agent Loop 的关键缺口

### CR-01 — `LLMMessage` 无法表达"带 tool_calls 的 assistant 消息"  `{P0}`

- **位置**：`src/agentforge/llms/base.py:23-30`、`src/agentforge/llms/openai_compatible.py:90-97`
- **问题**：`LLMMessage` 只有 `role / content / name / tool_call_id`，缺少 `tool_calls` 字段；`_serialize_message` 也无从序列化它。OpenAI 协议要求回填工具结果时会话里必须包含**原始的 assistant 消息及其 `tool_calls` 数组**。当前消息模型能表达 `role=tool` 的结果消息，却无法表达发起调用的那条 assistant 消息——Agent Loop 一开就会失败。
- **建议**：给 `LLMMessage` 增加 `tool_calls: Sequence[ToolCall] = ()`（仅 assistant 使用）；在 `_serialize_message` 中按 OpenAI 格式输出 `tool_calls`（`id / type=function / function{name, arguments}`，其中 `arguments` 需 `json.dumps`）。

---

## 二、契约 / 正确性

### CR-02 — `max_tokens` 对新模型不再通用  `{P1}`

- **位置**：`src/agentforge/llms/openai_compatible.py:66-67`
- **问题**：直接发送 `max_tokens`。o1 / 部分 gpt-4o 配置已改用 `max_completion_tokens`，旧字段会报错或告警。
- **建议**：按模型族裔或在 adapter 层做字段映射。

### CR-03 — `temperature` 始终发送  `{P1}`

- **位置**：`src/agentforge/llms/openai_compatible.py:61-65`
- **问题**：`temperature` 被无条件放进 request，reasoning 类模型会拒绝该字段。
- **建议**：`None` 时不发送（与 `max_tokens` 采用相同的处理方式）。

### CR-04 — Tool 名称未按 OpenAI 规则校验  `{P1}`

- **位置**：`src/agentforge/tools/base.py:40-41`
- **问题**：`BaseTool.__init__` 只校验非空。OpenAI function name 必须 `^[a-zA-Z0-9_-]{1,64}$`。含空格或超长名字的工具能通过 AgentForge 校验、却被 API 拒绝。
- **建议**：既然 `to_openai_schema` 明确面向 OpenAI，在 `__init__` 中加正则校验。

### CR-05 — JSON Schema 默认允许额外字段  `{P2}`

- **位置**：`src/agentforge/tools/file.py:22-31`（以及 `BaseTool` 整体）
- **问题**：schema 未设 `additionalProperties: false`，Draft202012 默认放行。`{"path": "x", "evil": true}` 能通过校验。对只读工具不算安全问题，但契约偏松。
- **建议**：默认加 `additionalProperties: false`，或在 `BaseTool` 中强制。

---

## 三、可观测性

### CR-06 — "只记长度"原则只落实了一半  `{P1}`

- **位置**：`src/agentforge/observability/trace.py:60-72`
- **问题**：刻意不保存完整工具输出（只记 `result_content_length`），但会**全量记录 `arguments` 与 `result_metadata`**。对 `FileTool` 无碍；可一旦出现 `write_file` / 搜索类工具，参数里可能带大段内容或 PII，就违背了初衷。
- **建议**：给 `arguments` / `metadata` 也加长度上限或脱敏钩子。

### CR-07 — `raw` 全量 `model_dump`  `{P2}`

- **位置**：`src/agentforge/llms/openai_compatible.py:87,111-116`
- **问题**：把整个响应（含回显的 messages）塞进每个 `LLMResponse.raw`，内存 / 日志膨胀风险，与 CR-06 精神相悖。
- **建议**：默认不保留，或按需裁剪。

### CR-08 — Trace 缺 session / run 维度  `{P0}`

- **位置**：`src/agentforge/observability/trace.py`
- **问题**：只有 per-call 的 `trace_id`，没有把"一次 agent 运行"串联起来的 `run_id` / `session_id`。Agent Loop 一上来就是多轮多次工具调用，没有上层 id 很难做追踪与评估。
- **建议**：现在就加 `run_id` 字段，免得后面回填。

### CR-09 — Recorder 被钉死在具体类  `{P1}`

- **位置**：`src/agentforge/tools/registry.py:27`
- **问题**：`trace_recorder: InMemoryTraceRecorder | None` 把注册中心和"内存实现"耦合死了；接 logging / OTel / 文件 recorder 时必须改 registry。
- **建议**：抽一个 `TraceRecorder` Protocol（或 ABC），registry 依赖抽象。

---

## 四、打包 / 依赖

### CR-10 — 运行时强依赖里有当前完全没用的包  `{P2}`

- **位置**：`pyproject.toml:11-18`
- **问题**：`fastapi / pydantic / pydantic-settings / uvicorn` 被列为运行时依赖，但 Phase 1–3 代码一个都没用到（纯 dataclass + jsonschema）。核心其实只硬依赖 `jsonschema`。
- **建议**：移入对应 extra，等真正引入时再装。

### CR-11 — `openai` 既是强依赖又被 lazy-import 防御  `{P2}`

- **位置**：`pyproject.toml:11-18` 与 `src/agentforge/llms/openai_compatible.py:37-43`
- **问题**：lazy import + 友好报错是 optional 依赖的正确写法，但它同时又是 `[project].dependencies` 里的强依赖，自相矛盾。
- **建议**：将 `openai`（以及将来的 `fastapi` 等）放进 `[project.optional-dependencies]` 的 extra（如 `openai = [...]`、`server = [...]`），让"工具 + trace + mock"核心能零第三方网络包运行。

---

## 五、同步 / 异步

### CR-12 — 同步栈与已引入的 fastapi / uvicorn 存在前瞻矛盾  `{P2}`

- **位置**：整个 LLM / Tool 栈为同步；`pyproject.toml` 已引入 `fastapi / uvicorn`
- **问题**：将来做 API 层时，同步 `generate` / `execute` 会阻塞 event loop（除非 `run_in_threadpool`）。`openai` SDK 本身有 `AsyncOpenAI`。
- **建议**：在 backlog 记一笔——要么核心提供 async 版本，要么明确 API 层用 threadpool 桥接。当前不必立刻改。

---

## 六、测试覆盖缺口  `{P2}`

- **位置**：`tests/`
- **现状**：23 个单测全过，但以下公开契约未被覆盖：
  - `ToolAlreadyRegisteredError`（重复注册）
  - `BaseTool` 对非法 JSON Schema 的拒绝
  - `to_openai_schema()` 的输出形状
  - `MockLLM` 响应耗尽后的 `RuntimeError`
  - `LLMUsage.total_tokens`
- **建议**：补齐上述用例。其中 `to_openai_schema` 形状应优先补——Agent Loop 会重度依赖它。

---

## 建议的落地顺序

1. **进入 Agent Loop 之前**（性价比最高、避免回改）：
   - CR-01（`LLMMessage` 加 `tool_calls` + 序列化）—— loop 的入场券。
   - CR-08（加 `run_id`）、CR-09（抽 `TraceRecorder` 抽象）—— loop 一跑就产生大量 trace，现在补几乎零成本。
2. **边写 loop 边修**：CR-02 / CR-03 / CR-04（契约类小尾巴）。
3. **一次"Phase 3 收尾"清理提交**：CR-05、CR-06、CR-07、CR-10、CR-11、CR-12、测试缺口。

---

## 评审回复（2026-07-18）

### CR-01：正确，已修改

已为 `LLMMessage` 增加 `tool_calls` 字段，并在 OpenAI-compatible
adapter 中序列化为 `id / type / function{name, arguments}`。现在 Agent Loop
可将模型发起工具调用的 assistant 消息与其后的 tool 结果一起回填。

### CR-02：正确，已修改

`max_tokens` 仍是 AgentForge 的中立参数名；adapter 默认将其映射为当前
OpenAI 使用的 `max_completion_tokens`。为兼容旧式端点，构造器提供
`max_tokens_parameter="max_tokens"` 的显式切换，避免通过脆弱的模型名猜测。

### CR-03：正确，已修改

`temperature` 改为可选参数，默认 `None`，未设置时不会进入请求。调用方在
模型允许时仍可显式传入数值。

### CR-04：正确，已修改

`BaseTool` 现在在构造时校验工具名必须匹配
`^[a-zA-Z0-9_-]{1,64}$`，在本地尽早阻止会被 OpenAI Function Calling 拒绝的定义。

### CR-05：部分正确，已修改 FileTool

JSON Schema 默认允许额外字段的描述正确。`FileTool` 现已声明
`additionalProperties: false`。但没有在 `BaseTool` 中全局强制：JSON Schema
允许开放对象参数，这也是部分通用工具的合法契约；是否封闭应由每个工具明确决定。

### CR-06：正确，已修改

Trace 的 arguments 与 metadata 现在默认递归裁剪超长字符串和二进制值，不再全量保留；
同时 `InMemoryTraceRecorder` 可注入 `attribute_sanitizer`，供应用按自身 PII
规则脱敏。完整工具输出仍只记录长度。

### CR-07：正确，已修改

`LLMResponse.raw` 默认不再保存。只有构造 `OpenAICompatibleLLM` 时显式传入
`capture_raw=True` 才会保留 SDK 的完整响应，便于受控调试。

### CR-08：正确，已修改

`ToolCallTrace` 已新增可选 `run_id`，`ToolRegistry.execute()` 也接受并透传它。
未来 Agent Loop 会为一次运行创建同一个 run id，从而串联多轮工具调用。

### CR-09：正确，已修改

新增 `TraceRecorder` Protocol；`ToolRegistry` 只依赖该抽象，不再依赖
`InMemoryTraceRecorder`。后续接入文件、日志或 OpenTelemetry recorder 不需要修改注册中心。

### CR-10：正确，已修改

运行时核心依赖现仅保留 `jsonschema`。`fastapi`、`pydantic`、
`pydantic-settings`、`uvicorn` 已移动至 `server` extra，待 API 层实现时再安装。

### CR-11：正确，已修改

`openai` 已移动至可选 `openai` extra，与 lazy import 的设计保持一致。未使用
OpenAI adapter 的工具、Trace 与 MockLLM 无需安装该 SDK。

### CR-12：正确，已记录到 Backlog

此项不需要在同步核心阶段立即重构。已在 [[optimization-backlog]] 增加 O-002：
未来 FastAPI 层必须通过 threadpool 桥接同步调用，或引入明确的异步契约，不能在 async
路由中直接阻塞。

### 测试覆盖缺口：结论需要更新，已补强

这条意见提出时列出的 `ToolAlreadyRegisteredError`、`to_openai_schema()`、
`MockLLM` 响应耗尽和 `LLMUsage.total_tokens` 已经有单测覆盖，因此“未覆盖”的结论不再成立。
本次新增了非法 JSON Schema、非法工具名、FileTool 额外参数、assistant 工具调用消息回填、
OpenAI 参数发送策略、raw 默认关闭、run id 与 Trace 脱敏钩子的测试。
