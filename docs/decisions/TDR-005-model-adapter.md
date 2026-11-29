# TDR-005 模型适配器与真实调用边界

- 状态：Accepted（2026-11-29 用户验收；Windows 本机真实调用已通过）
- 日期：2026-11-29
- 范围：DeepSeek / OpenAI 兼容模型的探测与单轮对话；不含 Agent 循环、工具调用、流式输出与内容持久化
- 关联：T-003、TDR-003（凭证）、TDR-004（数据出机策略）、`AGENTS.md` §3 红线 4/5

## 1. 问题

T-009 解决了密钥存哪里，T-004 解决了“什么项目、什么模型、什么数据类别可以出机”。
但两者之间还缺一个真实发送点：如果适配器自行组请求、自行读密钥，或把提示词与回复
写进事件日志，前面的凭证与策略约束都会被绕过。T-003 需要一次真实调用，同时证明：

1. 真实请求必须经过 `CloudEgressGate`；
2. 被拒绝时不能读取密钥，更不能发网络请求；
3. 事件与审计只保留模型标识、参数、用量、错误等元数据；
4. 密钥不进入源码、SQLite、事件、审计、日志或 API 响应。

## 2. 决策

### 2.1 固定供应商注册表

只允许两个供应商，不允许用户填写任意 base URL：

| Provider | Base URL | 模型列表 | 对话 |
|---|---|---|---|
| `deepseek` | `https://api.deepseek.com` | `GET /models` | `POST /chat/completions` |
| `openai` | `https://api.openai.com/v1` | `GET /models` | `POST /chat/completions` |

未知 provider 在读取凭证或发网络前返回 400。固定注册表避免把适配器变成任意 URL
代理，也避免把数据发往未声明的主机。

### 2.2 调用以任务为边界

`POST /api/runs/{run_id}/model/chat` 必须绑定已存在的任务。项目取自任务的
`project` 字段，而不是由前端另填：

- 任务不存在 → 404；
- 任务没有项目 → 422；
- 项目不在策略中、为 `local_only`、模型不在白名单、数据类别不允许 → 403，
  返回与 `POST /api/egress/check` 同形的 `EgressDecision`。

提示词始终按 `prompt` 类别检查：调用方即使漏填 `data_classes`，后端也会把
`prompt` 并入检查集合。真实发送的内容与策略检查的标签必须对应。

### 2.3 检查、密钥、网络的顺序

严格按以下顺序执行，任何一步失败都不得继续：

1. 校验 provider / 请求模型；
2. 读取任务与项目；
3. `CloudEgressGate.check()`；拒绝时写入 `egress.blocked` 审计后返回 403；
4. 允许时写入 `egress.allowed` 审计（审计失败按拒绝处理）；
5. 写入 `model.requested` 事件；
6. 从操作系统凭证库读取密钥；
7. 发送 HTTP 请求；
8. 写入 `model.responded` 或 `model.failed` 事件。

因此在策略拒绝场景下，密钥不会被读取；在凭证缺失场景下，不会发网络请求。

### 2.4 事件与审计只记录元数据

`model.requested` 只记录：
`provider`、`profile`、`model`、`data_classes`、`policy_fingerprint`、
`prompt_chars`、`parameters`（`temperature`、`max_tokens`）。

`model.responded` 只记录：
`provider`、`profile`、`model`、`response_model`、`request_id`、
`finish_reason`、`usage`（prompt / completion / total tokens）、`latency_ms`、
`response_chars`。

`model.failed` 只记录：
`provider`、`profile`、`model`、`stage`、`error_type`、`detail`（上游错误文本，
截断到 300 字符）、`status_code`、`latency_ms`、`policy_fingerprint`。

不记录提示词正文、回复正文、请求头或密钥。`detail` 只来自供应商错误响应，
适配器自身不拼接密钥或请求头。

`POST /api/models/probe` 不读取任务、不发送项目数据，但会读取凭证并访问
`/models`，因此同样写入 `data/audit.jsonl`（`model.probe`，结果 ok/error、
模型数量、延迟、错误类型）。探测成功但审计失败时返回 500，不宣称成功。

### 2.5 同步 HTTP，无自动重试

- `httpx.Client`，单轮非流式；总超时 60 秒，连接超时 10 秒。
- 不自动重试。上游 4xx/5xx、超时、连接失败均转成明确的 502/504，并写
  `model.failed`；是否重试由用户决定，避免在未知计费或限流状态下重复发送。
- `trust_env=False`：不读取 `HTTP_PROXY` / `NO_PROXY` 等环境代理变量。
  原因有二：静默走环境代理会绕过用户对出机路径的认知；实测 httpx 0.29 会把
  `NO_PROXY` 中的 `[::1]` 解析成非法端口并在发请求前抛错。代理支持留作显式
  功能，届时必须进入策略与审计，而不是依赖环境变量。
- 没有流式输出、工具调用、多轮上下文、响应持久化。回复只返回给当前 UI，
  不写入事件、SQLite 或产物。

### 2.6 API 与 UI

- `POST /api/models/probe`：`{provider, profile}` → 模型 ID 列表、base URL、延迟。
- `POST /api/runs/{run_id}/model/chat`：
  `{provider, profile, model, prompt, data_classes, temperature, max_tokens}` →
  回复、`response_model`、`request_id`、`finish_reason`、usage、延迟、策略指纹。
- 两者都受会话与 Host/Origin 校验保护。
- 前端「模型调用」面板：选择已登记任务，展示项目；provider/profile/模型/提示词；
  数据类别复选框（默认 `prompt`）；temperature 与 max_tokens；探测与发送按钮；
  显示凭证掩码/指纹、可用模型、回复、usage、延迟、request id、策略指纹与错误。
- 没有凭证或没有选中任务时，发送按钮禁用；事件区实时出现 `model.*` 记录。

### 2.7 模型标识以探测结果为准

2026-11-29 对 `deepseek` 真实探测返回的模型 ID 为
`deepseek-flash`、`deepseek-v4-pro`；`deepseek-chat` 不在该列表。验收策略已改为
精确允许这两个实测 ID。策略仍要求精确模型名；供应商新增、下线或改名模型时，
需要用户重新探测并更新策略，不做通配符或自动放行。

## 3. 为什么不是别的方案

- **不让前端直连供应商**：密钥会进入浏览器内存/网络；策略无法成为唯一检查点。
- **不允许自定义 base URL**：会把数据出机变成任意主机转发，超出项目策略可控范围。
- **不在事件中记录正文**：事件日志是排障与追溯资产，长期保留；正文可能含内部资料。
  需要正文时由用户显式保存为产物，而不是默认落盘。
- **不做自动重试/回退模型**：失败后自动换模型或重发可能造成额外计费，也可能把
  仅本地约束变成“失败后上云”。失败必须显式呈现。
- **不先读密钥再检查**：拒绝路径不应触碰凭证；密钥读取放在审计允许之后。
- **不做流式输出**：当前 UI 与事件模型按完整响应设计；流式需要新的中断、计费与
  事件语义，另立任务。
- **不读取环境代理**：显式直连比隐性代理更符合“数据出机可解释”；代理需求另行设计。

## 4. 后果与边界

- 策略通过只代表标签允许，不代表内容已脱敏；TDR-004 的“数据类别是调用方标签、
  不是内容扫描”仍然成立。
- 一次真实调用已发生：`deepseek-v4-pro`（max_tokens 64，`finish_reason=length`，
  usage 98/64/162）与 `deepseek-flash`（max_tokens 128，`finish_reason=stop`，
  usage 45/114/159，回复 25 字符）。前者因预算被推理耗尽而正文为空，属于参数选择
  与供应商行为，不是适配器把正文丢弃；UI 如实显示空正文与 `length`。
- 真实错误路径已验证：策略临时允许一个不存在的模型后，供应商返回 HTTP 400，
  `model.failed` 记录 `stage=request`、`error_type=invalid_request_error`、
  `status_code=400`、上游错误文本、137 ms 与策略指纹；随后已从策略移除该模型。
- 首次探测曾因网络/环境问题返回 502，审计保留 `model.probe` error；修复
  `NO_PROXY` 解析问题后重试成功。该 502 是错误记录能力的真实证据，不应从历史中删除。
- OpenAI 仅实现同一兼容协议，未用真实 key 验证；Ubuntu 未验证。
- 不处理供应商限流退避、余额、价格、代理、证书自定义；没有 token 预估与成本上限。
- 事件/审计与策略依赖 OS 用户账户隔离；同一账户下的恶意进程不在防护范围。

## 5. 验收

- 策略拒绝时返回 403，不读取密钥、不发请求，并写 `egress.blocked`。
- 允许时先写 `egress.allowed`，再发请求；成功写 `model.responded`，失败写
  `model.failed`。
- 真实调用记录模型标识、参数、usage、延迟与 request id；错误记录 stage、
  error_type、HTTP 状态与上游文本。
- 事件、审计、后台日志、SQLite、构建产物与截图中均不含真实密钥；只出现掩码
  `****40d2` 与指纹 `sha256:7127babb5710`。
- Windows 实机通过；OpenAI 真实调用、Ubuntu、流式与工具调用未验证。
