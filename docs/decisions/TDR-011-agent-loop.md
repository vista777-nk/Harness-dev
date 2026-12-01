# TDR-011 Agent 循环 v0

- 状态：Accepted（2026-12-02 用户复核无问题；实现提交 `b7c604e`，验收记录提交 `b063747`）
- 日期：2026-11-29
- 决策人：用户（产品负责人）；实现：Qoder
- 关联：T-011；依赖 T-003（模型适配）、T-004（数据出机策略）、T-010（本机动作）

## 1. 问题

T-010 已有 `run_command` 的审批与执行，但动作只能由用户手动填写表单发起。
下一步需要让模型在给定项目与工具白名单内**提议**工具调用，Harness 校验并创建
普通待批准动作；用户批准、执行后，再显式把有界结果回填给模型，形成可追溯的
单任务循环。循环必须有步数与 token 上限、不能自动重试、不能绕过数据出机策略，
并且后台重启后不能假装步骤还在进行。

v0 只做**受控的模型提议 + 人工执行**，不做自主执行、并行工具、多工具会话或
自动规划。模型看不到除工具结果与自身消息之外的本机状态。

## 2. 决定

### 2.1 模型协议与工具

- 使用 OpenAI 兼容的 `tools` / `tool_calls` 原生协议；v0 只注册一个函数
  `run_command`，参数与 T-010 的动作表单一致：`command`、`args`、`cwd`、
  `timeout_seconds`、`expected_exit_code`、`purpose`。
- 每步最多接受 **1 个**工具调用；模型返回多个时整个循环 `failed`
  （`too_many_tool_calls`），不挑选、不截断。
- 系统提示明确：模型只能提议，不能执行；没有工具结果就不得声称命令已运行；
  一次只能提议一个调用。
- 模型返回纯文本（无工具调用）即视为最终回答，循环 `completed`。

### 2.2 循环状态与存储

- 循环记录与完整消息 transcript 存放在 SQLite `agent_loops` 表；事件日志只记录
  元数据。`GET /api/runs/{id}/agent` 返回最新循环与最近动作快照。
- 状态：`requesting`（模型请求中）、`waiting_action`（等待用户处理动作）、
  `completed`、`failed`、`limit_reached`、`cancelled`、`interrupted`。
- 同一任务同一时刻只允许一个 `requesting` / `waiting_action` 循环；循环绑定
  启动时的项目 id、项目名、工具白名单与预算快照。
- 循环对象保存 provider、profile、model、temperature、`max_tokens`、
  `max_steps`、`max_total_tokens`、累计 token、`usage_unknown`、动作 id 列表、
  最后一个工具调用 id 与最后助手文本。

### 2.3 启动与预算

- `POST /api/runs/{id}/agent` 要求任务存在、状态为 `running`、任务有项目名、
  项目已登记且显式启用 `run_command`、provider 已知。
- 预算边界：`max_steps` 1–12（默认 6），`max_total_tokens` 1–200000
  （默认 20000），单次 `max_tokens` 1–8192（默认 1024），temperature 可选
  0–2；prompt 1–20000 字符且不允许 NUL。
- 每次模型请求前检查步数与累计 token；达到上限转 `limit_reached`，不发起新请求。
- 助手返回工具调用后，也立即检查上限；超限则不再创建动作。
- usage 缺失时标记 `usage_unknown`，此后只按步数限制，不假装 token 已知。

### 2.4 工具调用校验与动作创建

- 只接受 `run_command`；其他工具名直接 `failed`（`unknown_tool`）。
- 参数必须是 JSON 对象；未知字段、非字符串数组、非法 cwd、超时或退出码越界
  一律 `failed`，原样拒绝，不丢弃字段。
- 校验通过后调用 T-010 的 `ActionRuntime.create`，创建普通
  `pending_approval` 动作；循环本身**不批准、不执行**。
- 创建失败（项目根、cwd、可执行文件、密钥形态等）使循环 `failed`
  （`action_rejected`），不重试。
- 动作创建后写 `agent.tool_proposed` 与 `agent.waiting_action`，循环进入
  `waiting_action`。

### 2.5 继续、取消与失败

- `POST /api/runs/{id}/agent/continue` 只在循环为 `waiting_action` 且最后一个
  动作处于终态时可用；动作尚未结束时返回 **409**，不排队、不等待。
- 回填内容是有界 JSON：动作 id、状态、退出码、期望退出码、超时标志、耗时、
  stdout/stderr 字节数、截断标志、stdout/stderr 前 2 KiB 预览、错误类型与
  取消/失败说明。不包含完整输出、环境变量或密钥。
- 回填后写 `agent.continued`，再发下一步模型请求。
- `POST /api/runs/{id}/agent/cancel` 只取消处于 `waiting_action` 的循环；
  必填说明，**不改动**已提议动作的状态；事件写 `agent.cancelled`。
- 模型、凭证、出机或内部错误转 `failed` 并记录 `error_type` / `error_detail`；
  不自动重试，不自动回退到其他模型。

### 2.6 数据出机

- 每步发送前都调用 `CloudEgressGate`：第一条消息只有 prompt 与系统提示，
  数据类别为启动时声明的类别加 `prompt`；一旦 transcript 含有工具结果，
  自动追加 `logs` 与 `metadata`。
- 出机拒绝时循环 `failed`（`egress_blocked`），不读密钥、不发请求。
- 事件只记录模型、参数、usage、延迟、request id、消息数、工具数与类别；
  不记录提示词、回复正文、工具参数或工具输出。
- 项目策略仍由用户维护；`local_only` 项目无法启动真实循环。

### 2.7 重启与中断

- 后台启动时把残留的 `requesting` 循环标为 `interrupted`
  （`error_type=backend_restart`）并写 `agent.interrupted`；不重放该步、
  不补发请求。
- `waiting_action` 循环保留；若动作在重启时被标为 `interrupted`，
  用户可继续循环并把该终态回填给模型。
- 事件顺序与 seq 保留；transcript 不写入事件日志。

### 2.8 界面

- 「AGENT 循环」面板展示状态、步数/上限、tokens/上限、provider/profile/model、
  项目、启动时间与 transcript（跳过 system）；工具结果显示动作 id、状态、
  退出码、字节数、说明与有界 stdout/stderr。
- 启动表单包含 provider、profile、模型、提示词、最大步数、总 token 上限与
  单次 max_tokens；默认 `deepseek` / `default` / `deepseek-chat`。
- 提议后提示去「本机动作」面板批准/执行；「继续循环」在动作终态前禁用；
  取消必须填写说明。
- AgentPanel 与 ActionPanel 共用一个最大 46vh 的滚动容器，避免挤掉事件时间线。

## 3. 备选方案

1. 模型直接执行命令、事后再审计：无法人工逐次审批，违反 T-010 与项目红线，拒绝。
2. 循环内部自动批准并执行：把“审批”变成橡皮章，拒绝。
3. 自动连续循环直到模型停止：无法保证每步可解释与可中断，v0 拒绝；改为
   用户显式「继续循环」。
4. 每步允许多个工具调用并行：审批界面与失败归因复杂，v0 每步仅 1 个，拒绝。
5. 把 transcript 写入事件日志：会把提示词与工具输出落盘到事件源，与最小化
   记录原则冲突，拒绝；transcript 只存 SQLite。

## 4. 后果

- 获得一条真实可验收的模型工具循环：模型提议 → Harness 校验 → 待批准动作 →
  人工批准/执行 → 有界结果回填 → 最终回答。
- 仍未实现：自动执行、自动继续、多工具/并行工具、文件读写工具、流式、
  循环分支/回滚、跨任务共享上下文、工具结果内容扫描、成本预算与限流。
- 循环 transcript 会保存在本机 SQLite，包含提示词、模型文本与有界工具输出；
  它不进入事件日志，但仍是本机敏感数据，需要后续保留策略。
- 同一任务只能有一个活动循环；长循环需要用户逐次点击继续。
- Ubuntu 未验证。

## 5. 验收

1. 非 `running` 任务、未登记项目、未启用 `run_command`、未知 provider 均被拒绝。
2. 真实模型只提议白名单工具；提议创建 `pending_approval` 动作，未批准前没有
   新进程；批准与执行分离。
3. 动作终态前继续返回 409；终态后继续可回填有界结果并得到最终回答。
4. 每步出机类别正确：首步仅 `prompt`，含工具结果后为
   `prompt` + `logs` + `metadata`；拒绝时 403 且不发请求。
5. 事件不含提示词、回复、工具参数或工具输出；动作产物可单独核对。
6. 步数/token 上限生效；多工具调用、非法参数与未知工具显式失败且不重试。
7. 后台重启把 `requesting` 循环标为 `interrupted`，不重放。
8. 自动化、`ruff`、`mypy`、前端测试与构建通过；真实 API 与应用内浏览器证据
   写入 `WORKBOARD.md`。
