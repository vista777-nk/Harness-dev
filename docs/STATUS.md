# Harness 当前状态（唯一事实源）

> **权威性**：本文件是仓库“当前能力、验证结果与工程债”的唯一事实源。
> 最近核实：2026-11-29（Qoder）。阶段：**M0.2、T-009、T-004、T-003 已用户验收；T-003 已手动提交 `bb0cd16`；T-005 本机实测通过，待用户验收**。
> 更新规则：任何能力声明必须附命令、日期与证据路径；没有当天运行就写“未验证”。
> 设计输入见 [交接书](../Harness项目搭建交接书.md)，它不是当前状态。

## 1. 当前结论

M0 已具备一条可运行的本机纵切：Windows 本机 Python 后台、回环 HTTP API、
bootstrap 会话、任务登记、状态更新、JSONL 事件日志、SSE 事件流、SQLite 索引、
内容寻址产物、React + TypeScript Web UI（Vite 构建、后台静态托管）、
Windows Credential Manager 凭证存储（本机 UI 录入、轮换、删除）、项目级数据出机
策略与检查审计、DeepSeek / OpenAI 兼容适配器与真实模型调用（DeepSeek 已实测，
OpenAI 未真测），以及 Python CLI 启动器（复用健康后台、清理过期 `runtime.json`、
单实例保护）。**尚未实现 Agent 循环、工具权限、分层记忆、检查点恢复和桌面
`.exe` 启动器。**

仓库已由用户在 GitHub 初始化并推送：`main` 与 `origin/main` 同步。端口范围
`4276–4279` 已由用户确认（2026-11-29）。未来目标是 Windows 桌面应用与 Ubuntu；
当前只有 Windows 11 实机验证，Ubuntu 与桌面打包均未实现。

## 2. 当天验证事实

| 项目 | 结果 | 命令 / 证据 |
|---|---|---|
| 单元与集成测试 | **87 passed**（Python），1 warning（Starlette TestClient 建议 httpx2） | `.\.venv\Scripts\python.exe -m pytest` |
| 前端测试 | Vitest **11 passed**（5 文件：事件合并 2、主流程 2、凭证面板 2、策略面板 2、模型调用面板 3） | `cd frontend; npm run test` |
| 前端构建 | `tsc --noEmit` + Vite 构建通过（41 modules；JS 249.36 kB / CSS 10.57 kB） | `cd frontend; npm run build`；输出 `src/harness/web/index.html` 与 `assets/` |
| Ruff | **All checks passed** | `.\.venv\Scripts\ruff.exe check . --output-format concise` |
| mypy strict | **no issues found in 15 source files** | `.\.venv\Scripts\python.exe -m mypy` |
| 真实进程冒烟 | 后台监听 `127.0.0.1:4276`；`/api/health` 200；未认证 `/api/runs` 401；bootstrap 303；伪造 Origin 403 | 临时 home：`%TEMP%\harness-smoke\runtime.json`（仓库外） |
| 任务与事件 | 创建任务、写入 `note`，事件 seq 1/2；SSE `after=1` 只回放 seq 2 | 临时 home 下 `data/runs/<id>/events.jsonl` |
| 重启恢复 | 强制停止后重启同一 home，任务列表与事件仍在 | 同一临时 home；当次重启 PID 44392，仍为端口 4276 |
| 启动器复用与恢复 | 首次启动 `pid 68704`、`127.0.0.1:4276` 且 health 正常；第二次启动复用同一 PID；强制终止后 `runtime.json` 残留、PID 已死、health 失败；第三次启动打印清理提示并启动新 `pid 57540`，health 正常 | 本机临时目录 `harness-t001-smoke-20261129`（仓库外，已清理）；完整输出 `data/evidence/t001-smoke-2026-11-29.log`（仓库忽略） |
| 单实例保护 | 同一 home 直接启动第二个后台，退出码 **2**，原 PID 57540 与 health 保持正常；两个并发启动器最终只产生一个后台，第二个打印“已在运行” | 同上冒烟；集成测试 `tests/test_launcher_integration.py` |
| 启动器入口 | `.\.venv\Scripts\harness-launcher.exe --home <临时目录> --no-browser` 启动成功；PID 68452、端口 4276、health 正常 | 本机临时目录 `harness-t001-entry-20261129`（仓库外，已清理）；同一证据日志 |
| 静态资源 MIME | 构建后的 `index.html` 引用带哈希的 `/assets/*.js` 与 `/assets/*.css`；后台返回 `text/javascript` / `text/css`，Windows 注册表把 `.js` 猜成 `text/plain` 的问题继续由启动时固定类型规避 | 测试 `test_static_assets_have_javascript_mime_type` 解析构建后的 `index.html` 再校验 MIME |
| 浏览器 UI（T-002） | 通过 | 应用内浏览器打开 `127.0.0.1:4276`：健康信息 `v0.0.1 · 4276 · pid 78052`；表单创建任务 `56c93681a72b4a8d94f3d413ed759e60`（POST 201）；事件 #1 `run.created` 回放；UI 连续追加备注 #2、#3，均经 SSE 实时出现、无需刷新；流状态“实时连接”；控制台 0 error/warn。临时 home `data/t002-acceptance`；截图 `data/evidence/t002-ui-verified.png`（全页，含事件 #1–#3）；AX/网络记录 `data/evidence/t002-browser-2026-11-29.txt`（仓库忽略） |
| OS 凭证库（T-009） | Windows 通过；Ubuntu 未验证 | keyring **25.7.0**，后端 `keyring.backends.Windows.WinVaultKeyring`；本机 UI 保存合成凭证 `t009:live` → `****0003` / `16eceec0cba1`；轮换 → `****0004` / `8b8cba8d6a73` 且显示名保留；删除后 `keyring.get_password` 为 None。审计 create/rotate/delete 三条；合成值未出现在审计、后台日志或 SQLite；metadata 表无密钥列。API 不回传完整密钥，422 校验错误不回显 `input`/`ctx`。测试 home `data/t009-live-r2`（仓库忽略），后台 pid 20032；截图 `data/evidence/t009-credentials-verified.png`，记录 `data/evidence/t009-live-2026-11-29.txt` |
| 数据出机策略（T-004） | Windows 通过；Ubuntu 未验证 | 策略文件 `data/t004-live/policies.toml`（合成值）：`BITONE - dev` 为 `local_only`，实验作业2 为 `cloud_allowed`；应用内浏览器检查本地项目 → **403 / 拒绝出机 / local_only**，允许项目 → **200 / 允许出机 / fingerprint `eb063f2e993f`**，再切回本地项目 → 403。`data/t004-live/data/audit.jsonl` 3 条（blocked/allowed/blocked），UTF-8 可解析，备注未进入审计；后台 pid 94852、端口 4276。截图 `data/evidence/t004-policy-verified.png`、`data/evidence/t004-blocked-verified.png`；记录 `data/evidence/t004-live-2026-11-29.txt` |
| 模型适配与真实调用（T-003） | Windows 通过；OpenAI 真实调用、Ubuntu 未验证 | 真实 key 由用户在本机「模型凭证」面板输入（`Harness-dev`，`****40d2` / `sha256:7127babb5710`，未经过聊天）。探测 **200 / 162 ms** → `deepseek-flash`、`deepseek-v4-pro`；`deepseek-chat` 不在列表，策略改为精确允许实测 ID。真实对话 **200 ×2**：v4-pro（max_tokens 64，`finish_reason=length`，usage 98/64/162，1651 ms，正文为空）与 flash（max_tokens 128，`finish_reason=stop`，usage 45/114/159，30796 ms，回复 25 字符）。真实错误模型返回 **400**，`model.failed` 记录 stage=request、error_type=invalid_request_error、137 ms。审计：credential.create、model.probe error、model.probe ok、egress.allowed ×3。以真实 key 在内存中扫描 live 数据、证据与构建产物 **0 命中**；backend.lock 停止后仅 `0x00`。截图 `data/evidence/t003-live-chat.png`、`data/evidence/t003-live-error.png`；记录 `data/evidence/t003-live-2026-11-29.txt`、`data/evidence/t003-network.json`；审计 `data/t003-live/data/audit.jsonl`、事件 `data/t003-live/data/runs/3fd9af33ee8f4c639e9d04ca6c479b0f/events.jsonl` |
| 跨模型续跑（T-005） | Windows 通过；Harness 无命令执行器 | 真实项目 `实验作业2` 的只读命令 `python -m exp.verify_numbers`：同一 run `6f41db99…` 记录 24 条事件；首次用 Harness `.venv` 解释器真实失败（exit 1，93 ms，`ModuleNotFoundError: numpy`），run `failed`；`deepseek-flash` 分析（usage 191/256/447）；同一命令换 `E:\anaconda3\python.exe` 复跑成功（exit 0，383 ms，37 项全部一致），run `succeeded`；`deepseek-v4-pro` 首次 1024 tokens 空正文（如实记录），4096 重试返回 255 字符续跑摘要（usage 304/623/927）。3 条 `egress.allowed`；7 个关键输入 SHA-256 前后一致；产物经 API 校验；密钥模式扫描 0 命中。证据：`data/evidence/t005-live-2026-11-29.{json,txt}`、`t005-model-replies.md`、`t005-verify-2026-11-29.txt`；`data/t005-live/data/audit.jsonl`、`data/t005-live/data/runs/6f41db990d32413f8f7fd5546094ba55/events.jsonl`（仓库忽略） | 外部命令由验收驱动执行，Harness 未执行命令；OpenAI/Ubuntu 未验证；无自动恢复、重试、流式与工具循环；Browser 面板未打开，未取得运行详情截图 |
| UTF-8 | 中文标题/项目经 API 写入并用字节检查确认 UTF-8 正确 | Git Bash 控制台按 GBK 显示会乱码，属终端显示问题，不是数据问题 |
| 仓库复检 | `main...origin/main` 同步；8 个提交 `a675fda` → `5ccaf27` → `f23c424` → `9d37966` → `bade6ee` → `5d7c435` → `bca7b17` → `bb0cd16`，均由用户手工完成、无 `Agent` trailer；T-003 已作为 `bb0cd16` 提交；本次 T-003 验收文档更新、`AGENTS.md` 基线更新与 T-005 记录仍在工作区，T-005 证据在忽略目录 `data/` | `git status --short --branch`、`git log -8 --oneline`（2026-11-29） |

## 3. 环境事实（本机）

| 项目 | 值 |
|---|---|
| OS | Windows 11 10.0.26100，x64 |
| Shell | Git Bash |
| 系统 Python | 3.14.7 |
| Anaconda | 26.10.0，base Python 3.13.18 |
| 项目环境 | `.venv`，由 Anaconda base 创建，Python 3.13.18 |
| Node / npm | 20.20.2 / 10.8.2 |
| Git | 2.50.1.windows.1 |
| GitHub | `origin` 指向 `Harness-dev`；工作分支 `main` |
| OS 凭证库 | Windows Credential Manager（keyring 25.7.0，`WinVaultKeyring`）；Ubuntu Secret Service 未验证 |
| uv / Ollama | 均未安装（用户暂不使用 uv；Ollama 尚未安装） |
| 磁盘 | 开发盘剩余约 638 GB |
| TCP 动态端口 | **1024–59999**（启动端口 1024，端口数 58977） |
| 排除端口段 | 10323–10922、25876–25975、50000–50059 |

## 4. 能力矩阵

| 范围 | 状态 | 已验证内容 | 边界 / 未验证 |
|---|---|---|---|
| 回环后台 | ✅ | 绑定 127.0.0.1；4276 优先，占用时回退；运行时文件 | 强制杀进程会留下过期 `runtime.json`；启动器已验 PID/健康并清理，直接启动后台不清理 |
| 会话安全 | ✅ 基础 | 启动令牌、HttpOnly/SameSite=Strict cookie、bootstrap、Host/Origin 校验 | 无 CSRF token 轮换；无 TLS（回环 HTTP） |
| 任务登记 | ✅ | 创建、列出、读取、状态流转 | 无取消/恢复语义；无检查点 |
| 事件日志 | ✅ | 每任务 JSONL、fsync、行号即 seq、损坏行显式报错 | 单进程写入；无跨进程锁；无日志轮转 |
| SSE | ✅ 基础 | `after` 回放、断线自动重连 | 未处理 `Last-Event-ID`；客户端按 seq 去重 |
| 产物 | ✅ 基础 | SHA-256 内容寻址、去重、base64 上传、下载 | 无大文件流式上传；无保留策略 |
| Web UI | ✅ 基础 | React 19 + TypeScript 5.9 + Vite 7；任务列表、创建、状态更新、事件时间线、人工备注、SSE 实时追加、模型凭证、数据出机策略展示与检查、模型探测与真实调用面板（回复/usage/延迟/request id/错误）、401 引导与失败重试；应用内浏览器实测并截图 | 真实浏览器 E2E 未自动化；Ubuntu 未验证 |
| 前端工程 | ✅ 基础 | `frontend/` 源码 + `src/harness/web` 构建产物；Vitest 11 项；tsc strict；资源带内容哈希 | `npm run dev` 未配置 API 代理；Node 升级需重新验证依赖约束 |
| 凭证存储 | ✅ Windows 基础 | OS 凭证库（`harness:<provider>:<profile>`）、本机 UI 保存/轮换/删除、掩码与指纹、审计不含密钥、fail closed | Ubuntu/Secret Service 未验证；CI 临时环境变量 key 路径未实现；无凭证使用历史/轮换记录 |
| 模型适配 | ✅ Windows 基础 | 固定 provider 注册表（`deepseek`、`openai`）；任务级 `POST /api/runs/{run_id}/model/chat`；发送前强制 `CloudEgressGate`（提示词恒按 `prompt` 检查）；拒绝时不读密钥不发请求；事件只记录模型、参数、usage、延迟、request id 与错误；探测写 `model.probe` 审计；Windows 真实 DeepSeek 调用与 400 错误路径已验证 | OpenAI 真实调用未验证；Ubuntu 未验证；无流式、工具、多轮上下文、响应持久化、重试、代理与成本控制 |
| Agent 循环 / 工具 | ❌ | — | 无上下文组装、工具调度、权限与审计 |
| 数据出机策略 | ✅ Windows 基础 | 本机 `policies.toml`；未配置默认拒绝；`local_only` 禁止云模型；`cloud_allowed` 精确模型与数据类别白名单；发送前 `CloudEgressGate`；允许/拒绝写入 `audit.jsonl`；审计失败按拒绝处理；只读 UI 与检查表单；T-003 真实调用已强制经过同一检查，拒绝时 403 且不读密钥 | 数据类别由调用方声明，无内容扫描；策略文件依赖 OS 用户账户；无逐次发送确认；Ubuntu 未验证 |
| 跨模型续跑验收 | ✅ 本机验收（T-005） | 同一 run 内记录外部实验命令的计划、失败、换模型分析、同命令修复复跑与续跑摘要；输入哈希、工具版本、事件、审计、产物可追溯 | 命令由验收驱动执行，Harness 不执行命令；无自动恢复/重试；仅本次实验项目；OpenAI/Ubuntu 未验证 |
| 分层记忆 | ❌ | — | 无偏好、项目事实、运行记录、经验晋升 |
| Python CLI 启动器 | ✅ 基础 | 复用健康后台；PID + `/api/health` + `started_at` 校验；清理过期/损坏 `runtime.json`；`launcher.lock` + `backend.lock` 单实例保护；后台日志落盘 | 自动打开系统浏览器未单独手工验收；无托盘/停止入口；Ubuntu 未验证 |
| 桌面打包 | ❌ | — | 无 `.exe`、无托盘、无更新；T-008 待做 |
| Bifrost 桥接 | ❌ | — | 未接 stdio MCP |
| Windows 桌面 / Ubuntu | ❌ | — | 仅为设计约束；无桌面打包、无 Ubuntu 实机运行 |

## 5. 已知工程债

1. **过期运行时文件**：强制终止仍会留下 `runtime.json`；Python 启动器已校验 PID、
   端口与 `/api/health` 的 `started_at` 并清理，直接运行 `python -m harness` 不会。
   桌面 `.exe` 启动器需复用同一逻辑。
2. **SSE 重连语义**：服务端未读取 `Last-Event-ID`；当前依赖 URL 的 `after` 与客户端去重。
3. **事件日志单进程假设**：seq 缓存在进程内；将来多进程或外部写入需要改造。
4. **前端测试与验收证据**：已用 Vitest + jsdom 覆盖事件合并与主流程，并用应用内
   浏览器完成手工验收与截图；真实浏览器交互仍未纳入自动化。`npm run dev` 未配置
   API 代理，只适用于构建后由后台托管。
5. **测试覆盖缺口**：SSE、bootstrap cookie 的浏览器行为、端口回退的真实占用竞争
   仍未自动化；强制终止恢复与并发启动已由集成测试覆盖；启动器自动打开系统浏览器
   只有单元测试，未做实机点击验收。
6. **依赖提示**：Starlette 1.10 对 `httpx` 的 TestClient 给出 httpx2 迁移警告；测试通过。
7. **Windows MIME 注册表**：`.js` 可能被系统猜成 `text/plain`；应用启动时已显式固定
   `.js/.mjs/.css/.json/.svg` 的媒体类型，并由测试守护。
8. **本机路径与历史**：README/STATUS/WORKBOARD 中的我方本机路径已改为占位符；
   交接书与已提交历史仍含本机路径。开源前需用户决定是否改写历史。
9. **凭证存储范围**：T-009 已在 Windows Credential Manager 上完成新增、轮换、删除
   与密钥不落盘验证；Ubuntu Secret Service 与 CI 临时环境变量 key 路径未验证/未实现。
   同一 OS 用户下的其他进程仍可读取该用户凭证，产品只保证不主动泄漏。
10. **跨平台未验证**：核心虽按跨平台约束编写，但 Ubuntu 与 Windows 桌面打包均未运行。
11. **桌面控制未立项**：GUI 开发纪律已确认采用 B 方案；产品运行期的桌面控制仍未设计，
    需独立 TDR 定义权限、审计与停止手段。
12. **控制台编码**：Git Bash 以 GBK 显示中文；API 与文件为 UTF-8。不得据此误判数据损坏。
13. **启动器超时路径**：Windows venv 的 `python.exe` 会以子进程启动真实解释器；
    启动器超时后会先终止 redirector，再按 `runtime.json` 的 PID 清理后台。该失败
    路径未构造独立回归测试，正常启动、复用与过期恢复均有测试。
14. **数据出机策略范围**：T-004 已实现文件解析、默认拒绝、项目白名单、审计与只读
    UI；T-003 已让真实模型调用强制经过同一检查（拒绝时不读密钥、不发请求）。
    数据类别仍是调用方标签而非内容扫描；策略文件与审计依赖 OS 用户账户隔离；
    无逐次发送确认；Ubuntu 路径未运行。
15. **策略拒绝的浏览器控制台**：策略检查或模型调用返回 4xx 时，浏览器会记录资源
    加载错误。这是预期网络日志，不是 JavaScript 异常；T-004/T-003 验收记录已注明。
16. **模型适配范围**：只验证了 DeepSeek；OpenAI 使用同一兼容协议但未用真实 key
    调用。无流式输出、工具调用、多轮上下文、响应持久化、自动重试、余额/价格/
    限流控制。回复只返回当前 UI，不进入事件、SQLite 或产物；刷新后不再显示。
17. **直连与代理**：适配器固定 `trust_env=False`，不读取环境代理。实测 httpx 0.29
    会把 `NO_PROXY` 的 `[::1]` 解析成非法端口并在发请求前抛错；已改直连并新增
    回归测试。若将来需要代理，必须显式配置并进入策略与审计，不能静默继承环境。
18. **模型标识与冷连接**：2026-11-29 DeepSeek `/models` 只返回 `deepseek-flash`、
    `deepseek-v4-pro`，`deepseek-chat` 不在列表；策略必须使用实测 ID，供应商改名
    后需重新探测。首次冷连接在本机曾接近 10 秒连接超时并出现一次 502，重试成功；
    未实现自动重试/退避，失败需用户重试。
19. **推理模型空正文**：`deepseek-v4-pro` + `max_tokens=64` 返回
    `finish_reason=length`、`response_chars=0`；UI 如实显示空正文与 length。
    调用方需为推理预算留足 `max_tokens`，这不是适配器丢弃正文。T-005 再次复现：
    1024 tokens 时正文为空，4096 时成功。
20. **验收驱动而非产品执行**：T-005 的外部实验命令由验收驱动在本机执行，Harness
    只记录计划、失败、模型分析、复跑结果与产物；尚无命令执行器、工具权限、
    自动恢复/重试与运行详情截图。后续由 T-006 与 Agent 工具任务处理。

## 6. 下一步优先级

1. M0.1（已完成，2026-11-29 用户验收）：Python CLI 启动器 + 过期 runtime 检测 +
   单实例保护。
2. M0.2（已完成，2026-11-29 用户验收）：React + TypeScript UI 替换占位页；
   验收：浏览器创建任务并实时看到事件，截图留证。
3. M1 前置：T-009 凭证存储与 T-004 项目策略/数据出机收口均已完成并用户验收
   （Windows；Ubuntu 未验）。T-004 验收证据：`local_only` 项目被拦截并写入审计。
4. M1：T-003 DeepSeek / OpenAI 兼容适配器已由用户验收（2026-11-29）并手动提交为
   `bb0cd16`，TDR-005 同步 `Accepted`。真实 DeepSeek 调用两次成功、一次真实
   400 错误已记录；验收策略使用供应商实测模型 ID（`deepseek-flash`、
   `deepseek-v4-pro`）。证据见第 2 节与 `WORKBOARD.md` 3.5 节。
5. M2：T-005 验收 A（实验作业2 跨模型续跑）已完成本机实测，状态 `Review`，
   等待用户验收；验收 B（BITONE 数据边界）待开始。验收后建议 T-006
   （长任务检查点与恢复语义）。

## 7. 已确认与待用户决策

已确认（2026-11-29）：端口保持 `4276–4279`；仓库使用 `main`；TDR-003 凭证方案 C
（OS 凭证库抽象，允许 CI 临时环境变量与多 profile）；GUI 开发纪律采用 B 方案；
T-000、T-001、T-002、T-003、T-004、T-009 验收通过；TDR-004 随 T-004 一并接受，
TDR-005 随 T-003 一并接受；`AGENTS.md` §6 基线已更新为 87 passed（前端 11 passed）。
验收用真实 DeepSeek key 经用户确认保留在 Windows Credential Manager（显示名
`Harness-dev`）。

待用户复核：T-005 验收 A（同一 run 真实失败、换模型分析、修复复跑与续跑摘要；
证据见第 2 节与 `WORKBOARD.md` 3.6 节）。运行详情全页截图因 Browser 面板未打开
而未取得，已在证据记录中注明，不用其他截图替代。

待用户决策或授权：

1. 正式名称与许可证（开源前必须确定）。
2. 是否清理交接书与已提交历史中的本机路径（改写历史需单独授权）。
3. 是否把 `docs/COLLABORATION.md` 的 `dev/main` 旧分支条款一并收敛到当前单人 `main` 模式。
