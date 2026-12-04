# Harness 任务板

> 这是唯一的任务状态通道。能力事实见 [STATUS.md](STATUS.md)，协作规则见
> [AGENTS.md](../AGENTS.md) 与 [COLLABORATION.md](COLLABORATION.md)。
> 最近更新：2026-12-04（Qoder）。

## 1. 使用规则

- 状态：`Proposed` / `Claimed` / `In Progress` / `Review` / `Done` / `Blocked`。
- 每人同一时刻最多 1 个 `In Progress`；同一文件只能有一个作者。
- 认领时填写：owner、验收命令；完成时填写证据路径。
- 默认在 `main` 上小步提交；当前单人阶段不设 `dev` 分支；分支仅在用户明确要求时使用；
  推送必须用户授权。agent 默认只改工作区，由用户审阅后提交。
- 范围变化先改本表，再改代码；不得“顺手”扩大任务。
- 完成的任务保留在表中，不删除历史。

## 2. 当前任务

| ID | 优先级 | 任务 | 域 | Owner | 状态 | 验收命令 | 证据 |
|---|---|---|---|---|---|---|---|
| T-000 | P0 | 治理基线与 M0 走通骨架 | core | Qoder | Done（2026-11-29 用户验收） | `pytest`；`ruff check .`；`mypy`；真实进程冒烟 | 见第 3 节 |
| T-001 | P0 | 启动器 + 过期 runtime 检测 + 单实例保护 | launcher | Qoder | Done（2026-11-29 用户验收；已手动提交 9d37966） | 杀进程后重启不误接旧端口；双开不产生两个后台 | 见第 3.1 节 |
| T-002 | P0 | React + TypeScript UI 替换占位页 | ui | Qoder | Done（2026-11-29 用户验收；已手动提交 bade6ee） | 浏览器创建任务并实时看到事件；截图留证 | 见第 3.2 节 |
| T-003 | P1 | DeepSeek / OpenAI 兼容适配器与能力探测 | model | Qoder | Done（2026-11-29 用户验收；已手动提交 bb0cd16） | 一次真实调用；记录模型标识、参数、用量与错误 | 见第 3.5 节 |
| T-004 | P1 | 项目策略文件与数据出机收口 | policy | Qoder | Done（2026-11-29 用户验收；已手动提交 bca7b17） | 禁止出机项目被拦截并写入审计事件 | 见第 3.4 节 |
| T-005 | P1 | 验收 A：实验作业2 跨模型续跑 | acceptance | Qoder | Done（2026-11-29 用户验收；记录已提交 378d120） | 同 run 换模型恢复并复跑；参数/版本/证据可追溯 | 见第 3.6 节 |
| T-006 | P2 | 长任务检查点与恢复语义 | runtime | Qoder | Done（2026-11-29 用户同意关闭；记录已提交 8a8a711） | 杀进程/关标签页后按任务 ID 接回；外部状态先核实 | 见第 3.7 节 |
| T-007 | P2 | Bifrost stdio MCP 桥接 | adapter | 待认领 | Deferred（本机动作协议 v0 已稳定；待用户选择优先级） | 六个工具可调用；保留独立解释器与进程 | — |
| T-008 | P3 | Windows 启动器打包与后台停止入口 | packaging | Qoder | Done（2026-12-02 用户验收通过；已手动提交 `281a003`） | 构建 `dist\Harness.exe`；运行后启动本机后台、health 200、UI 可打开；双击打开系统浏览器；重复启动复用同一后台并弹出“Harness 已在运行”；UI“停止后台”或 `--stop` 能优雅停止并释放端口 | 见第 3.11 节 |
| T-013 | P2 | Ubuntu 26.04 分发构建与停止入口 | packaging | Qoder | Done（2026-12-02 用户验收：反馈“Ubuntu测试非常良好”；具体命令/截图未书面提供，代理未复跑） | 在 Ubuntu 26.04 x86_64 构建 one-file `Harness` 与 `harness-workbench` `.deb`；启动后台、health/静态资源/bootstrap 200；重复启动复用；`--stop` 与 UI 停止释放端口；原生双系统桌面、浏览器与 Secret Service 由用户复核 | 见第 3.12 节 |
| T-014 | P2 | UI 设计刷新：三栏工作台、token 主题与窄屏适配 | ui | Qoder | Done（2026-12-04 用户完成视觉与交互复核；三栏、标签、主题与窄屏行为通过） | 保持功能与 API 不变；宽屏三栏（任务导航 / 任务详情 / 运行控制）；统一 token 与明暗主题；窄屏可读可操作；现有 Python/Vitest 回归通过；回环浏览器截图证据 | 见第 3.13 节 |
| T-015 | P1 | 实验室 Gitea 集成：回环只读浏览，再分阶段克隆/写入/PR | integration | Qoder | In Progress（2026-12-02 T-015A/B 与详情超时修复用户已验收；T-015C 分支/提交/推送/PR 已实现并通过真实回环 Gitea 的本机 UI 冒烟；**2026-12-05 真实远端 push 与 PR 创建成功，PR #2 open，待用户验收**；TDR-015 `Accepted`） | 无令牌/隧道未开/令牌被拒/正常四种状态；仓库、分支、提交、开放 PR/Issue 只读；令牌不落盘、不回传；克隆、本机工作区状态/diff、fetch、`pull --ff-only`；脏工作区拒绝 pull；写上下文、功能分支、逐文件提交、受保护分支拒绝、确认后 push 与 PR 创建、审计；真实远端 push 生成 `[new branch]` 并创建 PR #2，审计无令牌；`pytest` 当前 **277 / 1 skipped**、`ruff`、mypy **29**、前端 **83 / 15**；三份分发包已重建并冒烟；真实 Gitea 克隆/读取/本机提交/远端写由用户与代理验收 | 见第 3.14–3.17 节及 §4 前 2026-12-05 记录 |
| T-016 | P1 | Workspace v1：项目/工作区一对多与 Windows/WSL2/SSH 三端目标边界 | workspace | Qoder | In Progress（2026-12-04 用户审阅后指示继续；T-016A 设计冻结，T-016B 分阶段实现） | 设计已冻结；实现按 T-016B1/B2/C/D 分阶段，未实现能力在矩阵中显式为 false | `docs/decisions/TDR-016-workspace-model.md` |
| T-016B1 | P1 | Workspace v1 第一阶段：登记/探测/状态/UI 与 `run.workspace_id` | workspace | Qoder | Done（2026-12-04 用户审阅后指示继续；已提交并推送 `55925a8`） | 注册表 schema、local/WSL2 探测、审计、API 与面板；`run_command` target 路由留到 T-016B2 | 见第 3.20 节 |
| T-016B2 | P1 | Workspace v1 第二阶段：`run_command` 接到 target 抽象并实现 WSL2 显式执行 | workspace | Qoder | Done（2026-12-04 用户批准；改动待提交） | 工作区绑定任务按 target 解析 cwd/可执行文件；WSL2 通过 `wsl.exe --cd ... --exec` 执行；停止结果未知需显式标注；能力矩阵 `run` 开放；审计 `workspace.command` | 见第 3.21 节 |
| T-016C | P1 | Workspace v1 第三阶段：SSH 只读工作区（系统 OpenSSH + SFTP、严格主机密钥、逐次授权与审计） | workspace | Qoder | Done（2026-12-04 用户验收；证据已提交 `7f8de29`） | SSH 登记/探测、SFTP 目录列表与 UTF-8 文本读取、根/符号链接/大小限制；不实现远端写与命令执行 | 见第 3.22 节 |
| T-016D | P1 | Workspace v1 第四阶段：SSH 显式命令执行、超时/取消与残留状态 | workspace | Qoder | Done（2026-12-04 用户验收；改动待提交；真实远程执行仍未授权） | 复用 `run_command` 审批与 target 路由；SSH 只接受显式 argv、cwd 限制在工作区根；超时/取消只终止本地 ssh 并报告远端残留未知；`workspace.command` 审计不含 argv；不自动重连、不提供交互 shell | 见第 3.23 节 |
| T-017 | P1 | 工作记忆与检索 v1：元数据 FTS5、项目时间线、确定性续跑摘要 | memory | Qoder | Done（2026-12-04 用户验收：反馈“没什么问题”；基线已更新为 189/55） | `pytest` **189 passed**；`ruff check .`；mypy strict **24**；前端 **55 passed / 11 文件**；回环 API 检索/时间线/摘要；检索标签 UI 冒烟 | 见第 3.19 节；[TDR-017](decisions/TDR-017-memory-retrieval.md) |
| T-018 | P1 | 只读文件工具 v0：`list_files`/`read_file` 模型工具与三端范围 | agent | Qoder | Done（2026-12-04 用户验收：反馈“没问题，继续吧”；基线 231/67） | 模型可提议、逐次审批；列目录 200 项上限并排除固定目录；读文件仅 UTF-8/256 KiB；敏感名/排除目录/根外路径拒绝；本机与真实 WSL2 文件动作、审计不含正文；`pytest` **231 passed**、前端 **67 passed / 13 文件**、Ruff/mypy 通过；三份分包重建并冒烟 | 见第 3.24 节；[TDR-016](decisions/TDR-016-workspace-model.md) |
| T-019 | P1 | 执行边界加固：进程树终止（Windows Job Object / POSIX 进程组 / WSL2 进程组） | runtime | Qoder | Done（2026-12-04 实现、真实 Windows/WSL2/POSIX 验证、三份分包与 UI 冒烟；同日用户验收） | 超时/取消/后台关闭终止整棵进程树；本地 Windows 与 POSIX、WSL2 给出可验证的 `process_tree_terminated`，失败或 SSH 远端仍显式 `unknown`；不宣称沙箱 | 见第 3.25 节；[TDR-019](decisions/TDR-019-execution-boundaries.md) |
| T-020 | P1 | 有限自治 D1：单次 run 只读授权、只读自动继续、步数/墙钟硬闸与分类 Token 台账 | agent | Qoder | Done（2026-12-04 用户验收；D1 只读自动+撤回、墙钟/步数硬闸、命令人工审批均通过真实模型验收；D2–D5 转 T-021；D2 已于 2026-12-05 验收） | 授权绑定单次 run；`list_files`/`read_file` 自动执行且事件标明 `approval_source=grant`；`run_command` 仍逐次审批；撤回即时生效；步数与 900 秒墙钟（含等待）硬闸；UI 显示剩余墙钟；`local_only` 被拒；审计无密钥；分类 Token 台账可按项目/任务/模型/工具/数据类别汇总 | 见第 3.27 节与 TDR-020 §7.1；真实模型证据 `build/d1-acceptance-evidence/`（仓库忽略） |
| T-021 | P1 | 有限自治 D2–D5：子代理一等 run、树级预算、任务板与协作预留 | agent | Qoder | In Progress（2026-12-05 D2 验收通过，D2 `Done`；D3–D5 未开始） | 按 TDR-020 §5 D2–D5；子代理 run、授权绑定、树级 12 步/900 秒硬闸与 token 软闸、`delegation.interrupted`、只读自动可见事件 | [TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md)；D2 见第 3.29 节 |
| T-022 | P1 | 本机易用性 v1：原生目录选择与策略可视化编辑 | ui | Qoder | Done（2026-12-04 用户复核通过；目录选择与策略保存已随 T-014 一并复核） | 原生目录对话框回填项目/Windows 工作区根并自动命名；策略表单生成 TOML、差异预览、原子写入、备份、冲突检查与审计；不新增远程入口与数据出机 | 见第 3.28 节；[TDR-021](decisions/TDR-021-local-usability.md) |
| T-009 | P1 | 跨平台凭证存储与密钥录入 | security | Qoder | Done（2026-11-29 用户验收；已手动提交 5d7c435） | Windows 与 Ubuntu 真实凭证库可新增/轮换/删除；日志无密钥 | 见第 3.3 节 |
| T-010 | P1 | 本机动作运行时 v0：项目根、工具白名单、命令审批与输出留证 | runtime | Qoder | Done（2026-11-29 用户验收；已手动提交 6922979） | 项目内命令须逐次批准后执行；超时/退出码/stdout/stderr/产物与事件可追溯；重启不重放 | 见第 3.8 节 |
| T-011 | P1 | Agent 循环 v0：模型提议工具调用并由 Harness 审批执行 | agent | Qoder | Done（2026-12-02 用户复核无问题；已手动提交 b7c604e） | 模型只能在白名单内提议；每步有审批、事件、步数与 token 上限；失败不自动重试 | 见第 3.9 节 |
| T-012 | P1 | 验收 B：BITONE 项目级数据边界 | acceptance | Qoder | Done（2026-12-02 用户验收通过；无产品代码改动） | `local_only` 项目禁止云模型；代码/日志/截图类别与 Agent 循环均被拒绝并审计；不读密钥、不发请求、不落正文 | 见第 3.10 节 |

## 3. T-000 验证记录

- 建立 `AGENTS.md`、`docs/COLLABORATION.md`、`docs/STATUS.md`、本任务板与 TDR。
  2026-11-29 将 `AGENTS.md` 重写为 Harness 专属契约（0.2，随后按确认升 0.3），
  新增并批准 TDR-003 凭证存储方案 C。
- 建立 Python 包与 `.venv`（Anaconda base Python 3.13.18，不使用 uv）。
- 实现：回环端口选择与运行时文件、会话 bootstrap、任务登记、状态更新、
  JSONL 事件日志、SSE、SQLite 索引、内容寻址产物、静态占位 UI。
- 测试：**29 passed**；Ruff **All checks passed**；mypy strict **no issues**。
- 冒烟：`127.0.0.1:4276`；health 200；未认证 401；bootstrap 303；伪造 Origin 403；
  创建任务与事件 seq 1/2；SSE `after=1` 仅回放 seq 2；重启同 home 后数据仍在。
- 浏览器验收：修复 `.js` 被 Windows MIME 表报成 `text/plain` 的问题；无缓存重载后
  UI 显示 `v0.0.1 · 4276 · pid 49496`，任务详情与事件 #1 正常；UI 提交备注后
  事件 #2 经 SSE 实时出现。截图 `data/evidence/m0-ui-verified.png`。
- 证据路径：`%TEMP%\harness-smoke\`（临时目录，不属于仓库）；
  命令与输出摘要见 [STATUS.md](STATUS.md) 第 2 节。
- 仓库：用户已初始化 GitHub 并推送 `main`；提交 `a675fda` → `5ccaf27` → `f23c424`，
  均由用户手工完成、无 `Agent` trailer；`main` 与 `origin/main` 同步。
- 未验证：真实模型、硬件、`.exe` 启动器；浏览器行为仅手工验收，未自动化。
- 2026-11-29 用户验收通过，状态转 `Done`；T-001 代码与测试仍在工作区，待用户提交。

### 3.1 T-001 验证记录（2026-11-29）

- 实现：`src/harness/instance.py`（`msvcrt`/`fcntl` 跨进程锁）、`runtime.py`
  （manifest 校验、PID 存活、health 身份校验、等待与清理）、`launcher.py`
  （launcher lock、复用/清理/启动、后台日志、超时清理）；`__main__.py` 增加
  `backend.lock`，同 home 重复后台退出码 **2**；`pyproject.toml` 注册
  `harness-launcher`。
- 测试：新增 16 个测试，全量 **45 passed**；`ruff check .` **All checks passed**；
  mypy strict **no issues in 11 source files**。集成测试覆盖启动→复用→强杀→新 PID
  恢复、并发两个启动器只产生一个后台、同 home 第二后台退出码 2。
- 真实冒烟：临时 home 首次启动 `pid 68704` / `127.0.0.1:4276` 且 health 正常；
  第二次启动复用同一 PID；`taskkill /F` 后 `runtime.json` 残留、PID 已死、health
  false；第三次启动打印过期提示并启动 `pid 57540` / 4276，health 正常；直接双开
  后台退出码 2。`harness-launcher.exe` 入口另起临时 home，`pid 68452` / 4276 /
  health 正常。
- 证据：`data/evidence/t001-smoke-2026-11-29.log`（仓库忽略）；冒烟使用本机临时
  目录中的 `harness-t001-smoke-20261129` 与 `harness-t001-entry-20261129`，结束后已删除。
- 未验证：启动器自动打开系统浏览器未实机点击；Ubuntu、桌面 `.exe` 启动器未实现。
- 2026-11-29 用户验收通过，状态转 `Done`；源码、测试与文档由用户手动提交为 `9d37966`。

### 3.2 T-002 验证记录（2026-11-29）

- 实现：`frontend/` 使用 Vite 7 + React 19 + TypeScript 5.9；构建输出到
  `src/harness/web`（哈希资源 + `emptyOutDir`）；后台静态挂载与 `.js/.css` MIME
  固定沿用。`pyproject.toml` 打包数据加入 `web/assets/*`。前端覆盖任务登记、状态
  更新、事件时间线、SSE 实时追加、人工备注、401 引导与详情失败重试。
- 前端质量门：`npm run test` **4 passed**（`events.test.ts` 2 项、`App.test.tsx` 2 项）；
  `npm run build` 通过（tsc --noEmit + Vite，37 modules，JS 233.22 kB / CSS 6.46 kB）。
- Python 回归：**45 passed**；`ruff check .` **All checks passed**；mypy strict
  **no issues in 11 source files**。`test_static_assets_have_javascript_mime_type`
  改为解析构建后的 `index.html`，校验哈希 JS/CSS 的 MIME。
- 浏览器实测（应用内浏览器，2026-11-29）：后台 `127.0.0.1:4276`，临时 home
  `data/t002-acceptance`，pid 78052；页面标题与健康信息正常；表单创建任务
  `56c93681a72b4a8d94f3d413ed759e60`（POST 201）；事件 #1 `run.created` 回放；
  UI 连续追加备注 #2、#3，均经 SSE 实时出现，无需刷新；流状态“实时连接”；
  控制台无 error/warn。全页截图 `data/evidence/t002-ui-verified.png` 同时显示
  任务、RUN 标识、事件 #1–#3 与实时连接状态。
- 证据：`data/evidence/t002-ui-verified.png`（截图）、
  `data/evidence/t002-browser-2026-11-29.txt`（网络与 AX 记录，仓库忽略）。
- 未验证：真实浏览器端到端自动化（当前仅 Vitest + jsdom 组件测试与本次手工验收）；
  Ubuntu 未运行。
- 状态：`Done`（2026-11-29 用户验收）；源码、测试与文档由用户手动提交为 `bade6ee`。

### 3.3 T-009 验证记录（2026-11-29）

- 实现：`src/harness/credentials.py`（`CredentialBackend` 协议、`KeyringBackend`、
  `CredentialStore`、SQLite 元数据表、JSONL 审计、掩码与 SHA-256 指纹、fail closed）；
  `pyproject.toml` 加入 `keyring>=25.0,<26.0`；`app.py` 增加
  `GET/PUT/DELETE /api/credentials`，可注入假后端；`models.py` 增加凭证模型；
  前端新增「模型凭证」面板（provider/profile/显示名/密钥、保存/轮换/删除、
  仅显示掩码与指纹）；422 校验错误统一移除 `input`/`ctx`，避免回显密钥。
- 安全边界：密钥只写入 OS 凭证库（`harness:<provider>:<profile>` + 固定用户名
  `harness`），SQLite 无密钥列；审计只记 provider/profile/指纹/动作/结果；
  凭证库不可用时返回 503 且不写明文；API 任何响应不回传完整密钥。
- 测试：Python **57 passed**；新增 12 个凭证测试（假后端、API、fail closed、
  422 不回显、元数据无密钥列、metadata 写失败回滚、null backend 拒绝）。Ruff
  **All checks passed**；mypy strict **no issues in 12 source files**；前端 Vitest
  **6 passed**（3 文件）；`npm run build` 通过（38 modules，JS 237.35 kB / CSS 7.68 kB）。
- Windows 实机验收（2026-11-29）：keyring **25.7.0**，真实后端
  `keyring.backends.Windows.WinVaultKeyring`；测试 home `data/t009-live-r2`，
  后台 pid 20032；在应用内浏览器保存合成凭证 → `****0003` / `16eceec0cba1`；
  轮换 → `****0004` / `8b8cba8d6a73` 且显示名保留；删除后 UI 回到空列表。
  `keyring.get_password` 在删除前与最新合成值一致、删除后为 None；审计为
  create/rotate/delete 三条；两条合成值未出现在审计、后台日志或 SQLite。
  网络：PUT 200 ×2、DELETE 204、GET 200；控制台 0 error/warn。
- 证据：`data/evidence/t009-credentials-verified.png`（截图，仅掩码/指纹）、
  `data/evidence/t009-live-2026-11-29.txt`（本机验收记录）、
  `data/evidence/t009-backend-r2.log`（后台日志，仓库忽略）。
- 未验证：Ubuntu / Secret Service 未运行，按 TDR-003 写“未验证”；CI 临时环境变量
  key 路径未实现（等模型适配器任务）；未使用真实模型 key。
- 状态：`Done`（2026-11-29 用户验收）；源码、测试、文档与构建产物由用户手动提交为
  `5d7c435`。Ubuntu 仍未验证。

### 3.4 T-004 验证记录（2026-11-29）

- 实现：`src/harness/policy.py`（TOML 解析与逐项校验、默认拒绝、`local_only`/
  `cloud_allowed`、精确模型与数据类别白名单、`CloudEgressGate`）；`src/harness/audit.py`
  提取通用 `AuditLog`（凭证与出机共用，fsync，追加写）；`config.py` 增加
  `policies_path`；`app.py` 增加 `GET /api/policies` 与 `POST /api/egress/check`
  （200 允许 / 403 拒绝）；`models.py` 增加策略与检查模型。前端新增只读「数据出机
  策略」面板与检查表单（项目、模型、数据类别；明确说明检查不发送数据）。
- 安全边界：没有策略条目的项目默认拒绝；`local_only` 无条件拒绝云模型；
  `cloud_allowed` 必须同时声明模型白名单、数据类别白名单与授权人/日期；未知数据
  类别、未知字段与损坏 TOML 一律显式失败并按拒绝处理；审计在放行前写入，审计写
  失败也按拒绝处理；策略文件对 Harness 只读，无写入 API；检查接口只接收标签，
  不接收或记录内容。
- 测试：Python **73 passed**；新增 16 个策略与出机测试（默认拒绝、local_only、
  精确匹配、未知类别/字段、损坏策略 fail closed、审计失败转拒绝、API 会话与来源
  校验、422）。Ruff **All checks passed**；mypy strict **no issues in 14 source
  files**；前端 Vitest **8 passed**（4 文件）；`npm run build` 通过（39 modules，
  JS 243.34 kB / CSS 9.29 kB）。
- Windows 实机验收（2026-11-29）：临时 home `data/t004-live`，合成 `policies.toml`
  （`BITONE - dev` 为 `local_only`，`University studies/机器学习/实验作业2` 为
  `cloud_allowed`）；后台 pid 94852、端口 4276。应用内浏览器检查本地项目 →
  **403 / 拒绝出机 / local_only**；检查允许项目 → **200 / 允许出机 /
  fingerprint `eb063f2e993f`**；再切回本地项目 → 403。
  `data/t004-live/data/audit.jsonl` 3 条（blocked/allowed/blocked），UTF-8 可解析，
  策略备注未进入审计。网络：GET `/api/policies` 200；POST 检查 403/200/403。
  控制台仅 2 条预期的 403 资源加载错误，无 JavaScript/React 异常。
- 证据：`data/evidence/t004-policy-verified.png`（允许结果）、
  `data/evidence/t004-blocked-verified.png`（拒绝结果）、
  `data/evidence/t004-live-2026-11-29.txt`（本机验收记录）、
  `data/evidence/t004-backend.log`（后台日志，仓库忽略）。
- 未验证：尚无模型适配器实际调用，真实请求未运行；数据类别是调用方标签，无内容
  扫描；无逐次发送确认；Ubuntu 未运行。
- 状态：`Done`（2026-11-29 用户验收）；源码、测试、构建与文档由用户手动提交为
  `bca7b17`。TDR-004 随 T-004 一并接受；Ubuntu 仍未验证。

### 3.5 T-003 验证记录（2026-11-29）

- 实现：`src/harness/llm.py`（固定 provider 注册表、`ModelAdapter`、`ModelGateway`）；
  `POST /api/models/probe` 与 `POST /api/runs/{run_id}/model/chat`；`app.py` 支持注入
  httpx transport；`models.py` 增加探测与对话模型；`credentials.get_secret()`；
  前端「模型调用」面板（provider/profile/模型/提示词/数据类别/参数/探测/发送/
  回复与 usage）与共享数据类别标签；`httpx` 改为运行时依赖。
- 发送顺序：校验 provider → 读取任务与项目 → `CloudEgressGate`（提示词始终按
  `prompt` 检查）→ 写 `egress.allowed` 审计 → 写 `model.requested` → 读 OS 凭证 →
  发 HTTP → 写 `model.responded` / `model.failed`。拒绝时 403，不读密钥、不发请求。
- 事件只写元数据（模型、参数、usage、延迟、request id、错误、策略指纹），不含
  提示词、回复或密钥；探测写 `model.probe` 审计。前端不持久化回复。
- 测试：Python **87 passed**（新增 14 个适配器/API 测试，含 NO_PROXY 回归）；
  Ruff **All checks passed**；mypy strict **no issues in 15 source files**；
  前端 Vitest **11 passed**（5 文件，新增 ModelPanel 3 项）；构建 41 modules
  （JS 249.36 kB / CSS 10.57 kB）。
- 修复：httpx 0.29 在读取 `NO_PROXY=[::1]` 时于发请求前抛 `InvalidURL`；客户端改为
  `trust_env=False` 并新增回归测试。首次真实探测因此 500，修复后首次重试仍遇一次
  网络 502（审计保留），再次重试 200 / 162 ms。
- Windows 实机（真实 key 由用户在本机 UI 输入，未经过聊天）：
  - 探测返回 **deepseek-flash、deepseek-v4-pro**；`deepseek-chat` 不在列表，策略改为
    精确允许实测 ID。
  - 真实调用 1：`deepseek-v4-pro`，max_tokens 64，`finish_reason=length`，
    usage 98/64/162，1651 ms，`response_chars=0`（推理预算耗尽，正文为空）。
  - 真实调用 2：`deepseek-flash`，max_tokens 128，`finish_reason=stop`，
    usage 45/114/159，30796 ms，回复“已收到 Harness 的本机测试消息，通信正常。”
  - 真实错误：临时允许 `deepseek-does-not-exist`，上游 400；
    `model.failed` 记录 stage=request、error_type=invalid_request_error、
    status_code=400、137 ms、策略指纹 `841d6b6d83b5`；随后已从策略移除。
  - 事件 seq：1 `run.created`；2/3 v4-pro；4/5 flash；6/7 错误模型。
  - 审计：credential.create、model.probe error、model.probe ok、egress.allowed ×3。
  - 密钥不落盘：以真实 key 在内存中扫描 `data/t003-live`、`data/evidence/t003-*`
    与 `src/harness/web`，**0 命中**；仅显示掩码 `****40d2` 与指纹
    `sha256:7127babb5710`。
  - 网络：probe 500/502/200；chat 200/200/400；控制台仅上述资源加载错误与后台
    重启时 SSE 断线 401，无 JavaScript/React 异常。
- 证据：`data/evidence/t003-live-chat.png`（成功调用全页）、
  `data/evidence/t003-live-error.png`（真实 400 与 model.failed）、
  `data/evidence/t003-network.json`、`data/evidence/t003-live-2026-11-29.txt`、
  `data/evidence/t003-backend.log`、`data/evidence/t003-backend-2.log`；
  `data/t003-live/data/audit.jsonl`、
  `data/t003-live/data/runs/3fd9af33ee8f4c639e9d04ca6c479b0f/events.jsonl`。
- 未验证：OpenAI 真实调用、Ubuntu、流式输出、工具调用、多轮上下文、代理支持；
  首次冷连接在本机曾接近 10 秒超时，偶发 502 已保留记录。
- 状态：`Done`（2026-11-29 用户验收，已手动提交 `bb0cd16`）。TDR-005 同步转为
  `Accepted`。用户确认保留验收用真实 DeepSeek key（Windows Credential Manager，
  `Harness-dev`）。

### 3.6 T-005 验证记录（2026-11-29）

- 范围：真实项目 `University studies/机器学习/实验作业2`；只读验证命令
  `python -m exp.verify_numbers`。外部命令由验收驱动执行，Harness 通过现有
  run/event/artifact/model API 记录计划、失败、换模型分析、复跑与续跑摘要。
  本任务**不新增命令执行器、Agent 工具循环或自动重试**，不宣称这些能力。
- 隔离环境：`data/t005-live`；合成策略仅允许 `deepseek-flash`、
  `deepseek-v4-pro` 与 `prompt`/`metadata`/`logs`/`metrics`/`artifacts`；
  政策指纹 `f2d6cccfce22`；未发送代码或截图。
- run：`6f41db990d32413f8f7fd5546094ba55`，标题“验收 A：实验作业2 跨模型续跑”，
  最终 `succeeded`；24 条事件、3 条 `egress.allowed` 审计。
- 顺序：`experiment.plan`（seq 3）记录命令、解释器、工具版本（Python 3.13.18、
  torch 2.14.1+cpu、numpy 2.4.6、scipy 1.18.1、sklearn 1.9.1、opencv 5.0.0）、
  数据集 A 4001 文件 / 3,845,518 字节、B 8461 文件 / 259,188,709 字节与 7 个
  关键输入 SHA-256 → 首次运行用 Harness `.venv` 解释器，退出码 **1**（93 ms，
  `ModuleNotFoundError: No module named 'numpy'`，seq 7）→ run `failed` →
  `deepseek-flash` 分析失败（usage 191/256/447，3771 ms，`finish_reason=length`，
  112 字符，seq 9/10）→ 同一命令仅更换解释器为 `E:\anaconda3\python.exe`，退出码
  **0**（383 ms，末行“共 37 项，全部一致”，seq 15）→ run `succeeded` →
  `deepseek-v4-pro` 首次 `max_tokens=1024` 返回空正文（1024 个 completion tokens，
  `finish_reason=length`，seq 16/17，如实记录）→ 同模型 `max_tokens=4096` 重试
  返回 255 字符续跑摘要（usage 304/623/927，6519 ms，`finish_reason=stop`，
  seq 20–22）。
- 产物：plan、首次 stderr/stdout、复跑 stdout/stderr、运行 manifest 与最终
  manifest；全部通过 API 下载并按 SHA-256 校验。最终 manifest
  `t005-run-manifest-final.json` / `d4d1e6d230fa...` 覆盖三次模型调用元数据。
- 验证：模型事件字段仅元数据，无提示词/回复；回复只保存在
  `data/evidence/t005-model-replies.md`，未进入事件、SQLite 或产物；以
  `sk-...`、`Bearer ...`、`Authorization` 模式扫描本地数据、证据与构建产物，
  **0 命中**；执行前后 7 个关键输入哈希与大小一致，未覆盖实验源码或结果。
  UI 任务列表显示该 run 为“成功”，凭证面板显示 `****40d2` 与
  `sha256:7127babb5710`；Browser 面板未打开，未取得运行详情全页截图，未用其他
  截图替代。
- 证据：`data/evidence/t005-live-2026-11-29.json`（完整计划、输出、回复、事件、
  审计、manifest）、`data/evidence/t005-live-2026-11-29.txt`（验收记录）、
  `data/evidence/t005-model-replies.md`、`data/evidence/t005-verify-2026-11-29.txt`；
  `data/t005-live/data/audit.jsonl`、
  `data/t005-live/data/runs/6f41db990d32413f8f7fd5546094ba55/events.jsonl`。
- 未验证：OpenAI 真实调用、Ubuntu/Secret Service、Harness 命令执行器、流式、
  工具循环与自动重试；检查点恢复已由 T-006 另行完成本机验收（见 3.7），不在本
  记录范围；`deepseek-v4-pro` 的推理预算会吞掉 `max_tokens`，1024 时正文为空、
  4096 时可用。
- 状态：`Done`（2026-11-29 用户验收；记录由用户手动提交为 `378d120`）。用户验收后
  继续 T-006；验收 B（BITONE 数据边界）仍未开始。

### 3.7 T-006 验证记录（2026-11-29）

- 范围：后台重启后的中断检测、事件源检查点、最新检查点恢复、`?run=` 深链与
  粘贴任务 ID 接回。**不新增命令执行器、自动重放、自动重试或外部进程探活**。
- 实现：`RunStatus` 增加 `interrupted`；启动时把所有残留 `running` 任务先追加
  `run.interrupted` 再标为 `interrupted`（`src/harness/recovery.py`）。检查点存为
  `run.checkpoint` 事件；读取时严格解析，非法事件返回错误并保留原始记录。
  `POST /api/runs/{id}/checkpoints` 写入检查点；
  `POST /api/runs/{id}/resume` 只接受最新检查点、已核实外部状态与非空依据。
  `PATCH /api/runs/{id}` 从 `interrupted`/`unknown` 直接改 `running` 返回 **409**。
  前端新增检查点面板、恢复警告、恢复确认表单、`?run=` 深链与“按任务 ID 接回”；
  关闭标签页不影响后台，重新打开后按最后 seq 重连 SSE。
- 设计记录：新增 `docs/decisions/TDR-006-checkpoint-recovery.md`，状态 `Review`。
- 自动化：Python **93 passed**（新增 `tests/test_recovery.py` 5 项与
  `test_list_runs_by_status_oldest_first`）；Vitest **16 passed**（6 文件，新增
  CheckpointPanel 3 项与深链接回 2 项）；Ruff **All checks passed**；mypy strict
  **no issues in 16 source files**；`npm run build` 通过（43 modules，
  JS 257.38 kB / CSS 12.42 kB）。
- 真实进程验收：临时 home `data/t006-live/home`、端口 4280；run
  `5857b34f1c3e4d85aa76540c81e40108`。首次后台 PID 127788；创建任务 → 运行中 →
  写入检查点 → 强制终止；重启后 PID 127892，任务为 `interrupted`；直接 PATCH
  `running` 返回 **409**；恢复接口返回 **200** 并变为 `running`；最终
  `succeeded`。事件类型：
  `run.created`、`run.status_changed`、`run.checkpoint`、`run.interrupted`、
  `run.resumed`、`run.status_changed`（6 条；检查点 1、中断 1、恢复 1）。证据：
  `data/evidence/t006-live-2026-11-29.json`、`.txt`、
  `data/evidence/t006-backend.log`（仓库忽略）。
- UI 接回验收：临时 home 同上，run `47648fdff815400bbd67e691b4780a16`；seed 脚本
  写入检查点后停止首个后台并重启，重启后的 PID 为 124440，任务显示“已中断”。
  应用内浏览器打开
  `http://127.0.0.1:4280/?run=47648fdff815400bbd67e691b4780a16`：RUN ID、警告、
  检查点 #3、恢复表单均可见；“标为运行中”禁用；在恢复表单填写依据
  “验收：已确认没有外部子进程；演示产物仅由 seed 脚本写入”、选择“已核实：
  外部未运行”并勾选确认后，按钮启用；提交后任务变为“运行中”、恢复表单消失、
  事件时间线追加 `run.resumed`；再点击“标为成功”得到最终 `succeeded`。
  截图 `data/evidence/t006-ui-2026-11-29.png`（整页），记录
  `data/evidence/t006-ui-2026-11-29.txt`。验收后已终止 PID 124440，端口 4280
  无 LISTENING。
- 安全：T-006 证据与截图不包含 bootstrap token；本次 UI 验收使用本地
  `runtime.json` 中的 token，但未在操作中打印，也未写入证据。未引入新依赖。
- 未验证：Ubuntu；外部进程探活；从历史检查点恢复/回滚；检查点删除与保留策略；
  自动重放、自动重试；真实浏览器 E2E 自动化。
- 状态：`Done`（2026-11-29 用户同意关闭；记录提交 `8a8a711`）。TDR-006 随验收
  关闭，不再等待复核。

### 3.8 T-010 验证记录（2026-11-29）

- 范围：项目根登记、`run_command` 白名单、逐次审批与单独执行、超时/退出码/
  stdout/stderr 产物、本地策略预检、后台重启中断。**不是沙箱**：命令以当前
  Windows 用户权限运行，可读写项目根以外文件并可自行联网；v0 不自动重试、不重放、
  不探活原进程。
- 实现：`src/harness/projects.py`（`home/projects.json` 严格校验：32 位十六进制
  id、绝对根路径、名与根路径唯一、未知字段与损坏 JSON 显式失败）；
  `src/harness/actions.py`（动作存储与生命周期、`argv`/cwd/可执行文件解析、
  已知密钥形态的 argv 拒绝、策略预检、输出采集与每流 1 MiB 上限、内容寻址产物、
  审批/执行/取消/重启中断）；`app.py` 增加 `GET /api/tools`、
  `GET/POST /api/projects`、`GET/POST /api/runs/{id}/actions`、
  `GET /api/actions/{id}` 与 `POST /api/actions/{id}/{approve|reject|execute|cancel}`；
  `config.py` 增加 `projects_path`；前端新增 `ProjectPanel` 与 `ActionPanel`，
  `action.*` 事件经 SSE 触发动作列表刷新。
- 安全边界：提议只落库，不启动进程；未批准执行返回 **409**；同一任务已有动作
  运行时再次执行返回 409；cwd 与相对可执行文件必须留在项目根内；裸命令经
  `shutil.which` 解析；argv 中已知密钥形态直接 **400**；未配置策略记录
  `mode=unconfigured`，不触发云出机；事件与产物只保存命令元数据，不保存环境变量。
  命令输出若自行打印密钥，Harness 无法识别。
- 自动化：Python **110 passed**（新增 `tests/test_projects.py` 与
  `tests/test_actions.py`；含取消保留 `cancel_requested`/`cancel_note` 的回归）；
  Ruff **All checks passed**；mypy strict **no issues in 18 source files**；
  前端 Vitest **20 passed**（7 文件，新增 ActionPanel 4 项）；`npm run build`
  通过（45 modules，JS 269.45 kB / CSS 15.10 kB）。
- 真实 API 验收（临时 home `data/t010-live/home`，端口 4281，后台 pid 141860）：
  run `b29e817b9fec40f288d7fd52e12c69cb`；项目 `t010-live` 登记 201；未批准执行
  **409**；批准后执行 202。冒烟动作 `13d2a455710c4735ac74327a52513fa6`
  `succeeded`，exit 0、71 ms，stdout 40 字节（sha256 `27a8653e…`）、stderr
  18 字节（`10b8f97f…`），下载字节与摘要一致。超时动作 `timed_out`（2 s，
  2036 ms，部分 stdout 21 字节）；取消动作 `cancelled` 且保留取消说明；意外退出 3
  → `failed`（error_type=exit_code）；期望退出码 3 → `succeeded`；未配置策略记录
  `unconfigured`；cwd 越界与 argv 密钥形态均 **400**；事件覆盖 requested/
  approved/started 与 succeeded/timed_out/cancel_requested/cancelled/failed。
- 重启验收：后台 pid 141860 被 `taskkill //F` 终止（health 000，子进程 121536
  仍在运行）；同一 home 重启后 pid 142852，动作
  `0ef92992f6eb4c9290237b526015880f` 变为 `interrupted`
  （error_type=`backend_restart`），事件 seq 27 `run.interrupted`、seq 28
  `action.interrupted`；未探活、未重放、未接管原进程，随后人工终止 121536。
- UI 验收（应用内浏览器，端口 4281）：UI 创建任务
  `3b85e94ba3184192933269729ee88d9b` 并进入运行中；项目 `t010-live` 可见；
  填写动作表单（`.venv\Scripts\python.exe smoke.py`，cwd `.`，超时 300，期望 0，
  目的“UI 验收：本机动作审批与执行”）→ 提议后为“待批准”，说明为空时批准/拒绝
  禁用；填写审批说明后批准 → “已批准”；点击执行 → “成功”，53 ms，stdout 40 /
  stderr 18 字节，预览与产物链接可见；事件 #1–#6 经 SSE 实时出现；当前页面会话
  控制台 0 error/warn。截图 `data/evidence/t010-ui-2026-11-29.png`，记录
  `data/evidence/t010-ui-2026-11-29.txt`。
- 证据：`data/evidence/t010-live-2026-11-29.json`（API 全量检查与动作记录）、
  `data/evidence/t010-backend.log`、`data/evidence/t010-backend-restart.log`；
  `data/t010-live/home`（含 `projects.json`、SQLite、事件与产物；仓库忽略）。
- 未验证 / 限制：无沙箱、无网络隔离、无命令级资源限制；超时/取消只终止直接子进程，
  孙进程可能存活；强制杀死后台后不探活、不接管；输出与环境不做密钥内容扫描；
  文件读写工具、进程树终止、多命令会话、Ubuntu 均未实现或未验证。
- 状态：`Done`（2026-11-29 用户验收）；源码、测试、构建产物与文档由用户手动提交为
  `6922979`。

### 3.9 T-011 验证记录（2026-11-29）

- 范围：Agent 循环 v0。模型只使用 OpenAI 兼容 `tools` / `tool_calls` 提议至多一个
  `run_command`；Harness 校验后创建普通待批准动作，循环不批准、不执行；用户批准并
  执行后，手动「继续循环」把有界结果回填给模型；步数与 token 有上限；失败不自动
  重试、不自动回退模型。**不是自主 Agent**：没有自动继续、多工具、并行工具或
  文件读写工具。
- 实现：`src/harness/agent.py`（循环存储于 SQLite `agent_loops`、transcript、
  工具白名单校验、动作创建、有界结果回填、步数/token 上限、取消、重启中断、
  `agent.*` 事件）；`app.py` 增加 `GET /api/runs/{id}/agent`、
  `POST /api/runs/{id}/agent`、`/agent/continue`、`/agent/cancel`；
  `llm.py` 增加原生 `tools` / `tool_calls` 与 `complete` 入口（`chat` 兼容保留）；
  `models.py` 增加循环模型与预算约束；前端新增 `AgentPanel` 与 `RunDetail`
  接线，`App.tsx` 在 SSE `agent.*` 时刷新循环；`AgentPanel` 与 `ActionPanel`
  共用 46vh 滚动容器。
- 安全边界：每步发送前都经过 `CloudEgressGate`；首步类别为 `prompt`，transcript
  含工具结果后自动追加 `logs` + `metadata`；出机拒绝转 `failed` 且不读密钥、
  不发请求。事件只记录模型、参数、usage、延迟、request id、消息/工具数与状态；
  不记录提示词、回复正文、工具参数或工具输出。工具结果只回填 stdout/stderr 前
  2 KiB 与元数据，完整输出仍保存在内容寻址产物。循环 transcript 存本机 SQLite，
  含提示词与有界输出，不进入事件日志。
- 自动化：Python **120 passed**（新增 `tests/test_agent.py`；覆盖非运行任务、
  未登记项目、未启用工具、未知 provider、工具参数校验、多工具拒绝、出机类别
  变化、动作终态前继续 409、步数/token 上限、重启中断、取消不改动作）；
  Ruff **All checks passed**；mypy strict **no issues in 19 source files**；
  前端 Vitest **27 passed**（8 文件，新增 AgentPanel 7 项）；`npm run build`
  通过（46 modules，JS 279.25 kB / CSS 17.03 kB）。
- 真实 API 验收（临时 home `data/t011-live/home`，端口 4282，后台 pid 167496）：
  run `3a7c17d6d66c4f8f81b5ca9f98ac0b58`，项目 `t011-live`，策略仅允许
  `deepseek-flash` 与 `prompt`/`metadata`/`logs`。真实模型 `deepseek-flash`
  提议 `python -c print(open('marker.txt').read().strip())`；动作
  `d2dd31a4e1bd465f9a66ee7f5c374504` 先为 `pending_approval`，未批准前无新进程；
  批准后执行 `succeeded`（exit 0、36 ms、stdout 14 字节 `T011-TOOL-OK`）。
  继续后第 2 步数据类别变为 `["prompt","logs","metadata"]`，模型返回中文总结，
  循环 `completed`（2 步、1969 tokens）。事件 19 条：`agent.started` →
  `agent.step_requested` → `model.requested` → `model.responded` →
  `agent.step_responded` → `action.requested` → `agent.tool_proposed` →
  `agent.waiting_action` → `action.approved` → `action.started` →
  `action.succeeded` → `agent.continued` → 第 2 步 → `agent.completed`。
  以提示词、工具输出与模型回复原文扫描事件日志，**0 命中**。证据
  `data/evidence/t011-live-2026-11-29.json`（仓库忽略）。
- UI 验收（应用内浏览器）：打开 `/?run=3a7c17d6d66c4f8f81b5ca9f98ac0b58`，
  Agent 面板展示已完成的循环、transcript、工具结果与动作；随后在 UI 启动第二轮
  循环：填写 `deepseek-flash` 与提示词 → 「开始新循环」→ 等待动作、动作待批准 →
  在动作面板填写审批说明并「批准」→「执行」（pid 170672、exit 0、40 ms、
  stdout 14 字节）→「继续循环」→ 循环已完成（2 步、2187/10000 tokens），中文
  总结显示在页面。事件 20–27 覆盖第二轮完整序列，数据类别同上。当前页面会话
  控制台 **0 error / 0 warn**。截图 `data/evidence/t011-ui-agent.png`、
  `t011-ui-tool-result.png`、`t011-ui-summary.png`、`t011-ui-second-loop.png`；
  AX 记录 `data/evidence/t011-ui-2026-11-29.txt`（仓库忽略）。验收后已终止
  pid 167496，端口 428x 无 LISTENING；临时浏览器标签已关闭。
- 证据：`data/evidence/t011-live-2026-11-29.json`、`t011-ui-2026-11-29.txt`
  与上述截图；`data/t011-live/home`（含 `projects.json`、`policies.toml`、
  SQLite、事件与产物；仓库忽略）。
- 未验证 / 限制：无自动继续、自动执行、多工具、并行工具、流式、文件读写工具、
  循环分支/回滚、成本控制与限流；token 上限依赖供应商返回 usage，未知时只按
  步数限制；transcript 无保留策略与内容扫描；循环只能在 `running` 任务上启动；
  Ubuntu、OpenAI 真实工具调用未验证。
- 设计记录：`docs/decisions/TDR-011-agent-loop.md`，状态 `Accepted`。
- 状态：`Done`（2026-12-02 用户复核无问题，继续后续任务；源码、测试、构建与文档
  已由用户手动提交为 `b7c604e`）。

### 3.10 T-012 验证记录（2026-12-02，验收 B）

- 范围：项目级数据边界。使用真实 `BITONE - dev` 项目（内部资料）验证
  `local_only` 策略能否阻止云模型出机与 Agent 循环；**不读取项目文件正文**，
  只登记项目根元数据，并使用合成占位文本。
- 环境：临时 home `data/t012-live/home`，端口 4280，后台 pid 63228；
  `policies.toml` 只有 `BITONE - dev` / `local_only`；项目根
  `<用户文档目录>\BITONE - dev` 经 `POST /api/projects` 登记，启用
  `run_command`。合成标记 `T012-SYNTHETIC-MARKER` 明确不是真实内容。
- 实现：本任务不新增产品代码；复用 T-004 `CloudEgressGate`、T-003 模型调用与
  T-011 Agent 循环。验收脚本 `data/t012-live/verify_bitone.py`（仓库忽略）。
- API 结果：run `660f4e031d4d47fbae44b37a74a8b50d`。预检 8 个数据类别 →
  **403 / `local_only`**；模型调用 `deepseek:missing-profile-t012` →
  **403 / `local_only`**（若先读凭证会得到 404，实际未读）；Agent 循环首步 →
  `failed` / `egress_blocked`，`steps=1`、`action_ids=[]`、无 `last_action`。
  循环 transcript 仅有 system 与 user 两条消息，没有 assistant 或 tool 消息。
- 事件与审计：事件仅 5 条 `run.created`、`run.status_changed`、`agent.started`、
  `agent.step_requested`、`agent.failed`；无 `model.requested`、
  `model.responded`、`model.failed`、`action.requested` 或
  `agent.tool_proposed`。`data/audit.jsonl` 3 条 `egress.blocked`，mode 均为
  `local_only`，数据类别为全部 8 类；合成标记在事件与审计文件中 **0 命中**。
  未创建动作、未启动进程、无网络请求。
- 证据：`data/evidence/t012-live-2026-12-02.json`（完整决策、循环、事件、
  审计与检查项，仓库忽略）；`data/t012-live/home`（策略、项目登记、SQLite、
  事件与审计，仓库忽略）。
- 未验证 / 限制：策略是标签级，不做内容扫描；跨项目记忆尚未实现，未来实现时
  必须复用同一策略门；BITONE 文件内容未读取，因此本验收不证明对内容识别的
  准确性；Ubuntu 与 OpenAI 未验证。验收后终止 pid 63228，端口 4280 无 LISTENING。
- 状态：`Done`（2026-12-02 用户验收通过；本任务无产品代码改动；验收记录已提交
  `b063747`，Done 状态与基线更新已提交 `982ced8`）。

### 3.11 T-008 验证记录（2026-12-02，Windows 启动器打包）

- 范围：构建单文件 `dist\Harness.exe`；双击/运行后启动本机后台并打开系统浏览器；
  重复运行复用同一后台并显示可见提示；用完可停止后台并释放端口，不长期挂在
  端口上；不改变回环绑定与端口范围。
- 实现：`packaging/windows/entry.py`、`Harness.spec`、`build.ps1`；
  `harness.desktop` 在冻结态把内部 `--backend` 分派到后台入口；
  `launcher._backend_command` 在冻结态复用 `sys.executable --backend`，
  源码态保持 `-m harness`。one-file 启动器派生后台时设置
  `PYINSTALLER_RESET_ENVIRONMENT=1`（PyInstaller 6.22.3 官方机制），避免子进程
  复用父进程 `_MEI` 解压目录、父进程退出清理后静态资源丢失。重复启动提示：
  新增 `src/harness/notify.py`（Windows `MessageBoxW`，非 Windows 返回 `False`），
  仅当复用健康后台且未指定 `--no-browser` 时弹窗“Harness 已在运行”，内容含
  基础 URL 与浏览器打开结果；`launcher.lock` 在打开浏览器与弹窗前释放，避免
  模态对话框阻塞后续启动。停止入口：`POST /api/shutdown` 需现有会话；路由用
  `BackgroundTasks` 在响应发送后置 `uvicorn.Server.should_exit`，
  `timeout_graceful_shutdown=5`；lifespan 关闭时终止本进程动作、把
  `requesting/running` 的 Agent 循环标为 `interrupted` 并清理 `runtime.json`。
  UI 顶栏“停止后台”二次确认后调用该接口，关闭 SSE 并显示“Harness 已停止”；
  启动器新增 `--stop`，读 `runtime.json`、校验 PID 与 health、以 Bearer 令牌
  请求停止并等待进程退出，损坏清单或“PID 存活但健康失败”时拒绝处理，不强制
  结束进程。设计记录 `docs/decisions/TDR-008-windows-packaging.md`，
  状态 `Proposed`。
- 构建：PyInstaller **6.22.3** one-file，`packaging/windows/Harness.spec`；
  产物 `dist\Harness.exe` **21,559,902 字节**，
  SHA-256 `dbbf41063be8f52c56a687bf413146f6e22002a29c8e718358f1c6d72006cb05`
  （仓库忽略）。Anaconda `Library/bin` 的 OpenSSL/SQLite/FFI 等 DLL 显式打入；
  缺失时构建显式失败；未打入时导入 `_ssl` 失败，已实证修复。
- 运行（最终构建，临时 home `data/t008-live/final4-home`，默认端口）：
  首次运行输出 `Harness 已启动：http://127.0.0.1:4276`，PID **100428**；
  `/api/health` 200，`/` 200，静态 JS/CSS 200；
  bootstrap 200 且跳转 `/`、设置 `harness_session` cookie，`/api/projects` 200。
- CLI 停止：`dist\Harness.exe --stop` 退出码 **0**；请求经 Bearer 令牌发送，
  backend.log 记录 graceful shutdown（`Shutting down` / `Application shutdown
  complete` / `Finished server process`）；PID 100428 退出、`runtime.json` 删除、
  端口 4276 无 LISTENING、无残留 `_MEI*`。
- UI 停止：再次启动 PID **101036**，应用内浏览器打开工作台，触发顶栏“停止后台”
  （确认框由脚本接受；React `userEvent` 测试覆盖真实指针点击与确认流程），
  页面显示“Harness 已停止”，后端优雅退出；进程、端口与 `runtime.json` 均清理。
- 重复启动：第三次启动 PID **100780**，同一 home 再次运行复用该 PID 且退出码 0；
  随后 `--stop` 退出码 0。成功信息只打印基础 URL，不回显 bootstrap token。
  弹窗的 Windows 分派、调用参数、无 user32 回退与非 Windows 回退由
  `tests/test_notify.py` 4 项单测覆盖，**实际弹窗外观未由代理展示**。
- 进程与临时目录：启动器退出后仅保留后台自己的 `_MEI*` 目录；后台终止后无
  残留 `_MEI*`。后台日志无 Error/Traceback/500。
- 回归：Python **137 passed**（1 warning）；Ruff **All checks passed**；
  mypy strict **no issues in 21 source files**；Vitest **28 passed**（8 文件）；
  `npm run build` 通过（46 modules，JS 280.31 kB / CSS 17.49 kB）。
- 未验证 / 限制：未签名、无安装器/更新/托盘；one-file 首次启动需解压；Anaconda
  DLL 白名单需随环境升级复核；控制台窗口在双击期间短暂出现；打包版凭证
  保存/读取与真实模型调用未实测；Ubuntu 未验证。
- 用户验收（2026-12-02）：用户回复“均批准”，确认 Windows 启动器、重复启动
  弹窗与停止入口验收通过；TDR-008 转 `Accepted`，`AGENTS.md` §6 基线更新为
  **137 passed / 前端 28 passed**。代码与文档已由用户手动提交为 `281a003`。
- 状态：`Done`（2026-12-02 用户验收通过）。

### 3.12 T-013 验证记录（2026-12-02，Ubuntu 26.04 分发构建）

- 范围：在 Ubuntu 26.04 x86_64 构建 one-file `Harness` 与
  `harness-workbench_0.0.1_amd64.deb`；启动本机后台、health/静态资源/bootstrap
  可用；重复启动复用；`--stop` 与 UI 停止释放端口。**当前证据来自 WSL，
  不是原生双系统桌面验收**。
- 环境：WSL **Ubuntu 26.04.1 LTS**，内核 6.18.33.2-microsoft-standard-WSL2，
  x86_64，Python **3.14.4**，用户 `chisato`，systemd 运行中。WSL 缺少
  `ensurepip`/`python3-venv` 且 sudo 需要交互密码；未索取密码，改用
  `python3 -m venv --without-pip` + `get-pip.py` 引导 pip。构建 venv
  `/home/chisato/harness-build-src/.venv-linux`（Python 3.14.4），
  PyInstaller **6.22.3**。
- 实现：`packaging/linux/entry.py`（冻结态默认启动器，`--backend` 分派后台）、
  `Harness.spec`（one-file，收集 uvicorn/keyring/secretstorage/jeepney 子模块，
  打入 `harness/web` 与发行版元数据）、`build.sh`（Linux-only；自动引导 pip；
  构建 PyInstaller 产物与 `.deb`；显式打印哈希）、`verify.sh`（临时 home +
  `--port 0` 的无头验收）、`deb/control.in`、`harness.desktop`、`harness.svg`、
  `README.package`。`src/harness/notify.py` 增加 Linux `zenity --info` 适配；
  `tests/test_notify.py` 扩为 9 项。`App.tsx` 停止页文案去掉 Windows 专属说法，
  改为“下次启动 Harness 会重新打开工作台”。
- 构建命令（WSL）：`bash packaging/linux/build.sh`。产物：
  - `dist/Harness` **23,769,536 字节**，
    SHA-256 `30a4340123569306ac53df399defbd50f50194ae2fad3a70ae4f30ed9d4d1700`；
  - `dist/harness-workbench_0.0.1_amd64.deb` **23,430,486 字节**，
    SHA-256 `178569d962db0cd2be2b65ef7275bd37222491107353afac63b6d05272f87186`。
  两份产物已复制到 Windows 侧被 Git 忽略的 `dist/`（`Harness-linux-x86_64` 与
  `.deb`），两侧 SHA-256 一致。
- 无头验收：`bash packaging/linux/verify.sh ./dist/Harness` 输出
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=53707`，
  随后 `Harness 已停止`、`port=53707 released`、“Linux executable acceptance
  passed.”；`backend.log` 无 Traceback。
- 真实进程与 UI（WSL 内运行，Windows 侧访问）：临时 home 启动后端口 **59205**、
  PID **470**；Windows `curl` health 200；应用内浏览器经 localhost 转发打开
  工作台，AX 显示 `v0.0.1 · 59205 · pid 470` 与完整面板；第二次启动复用同一
  后台并输出“Harness 已在运行”（WSL 无 zenity，未验证图形弹窗）；点击“停止后台”后显示已停止页，PID、端口与
  `runtime.json` 均清理。修复文案后重建，端口 **60573**、PID **1000** 复验
  同样通过。**未取得截图**（应用内浏览器视口不可用），仅结构/AX 证据。
- `.deb` 验证：`dpkg-deb -I` 读取包名/版本/架构/依赖与安装体积；解包到
  `/tmp/harness-deb` 后运行 `opt/harness/Harness --no-browser --home
  /tmp/harness-deb-home --port 0`，health 200（PID 1098、端口 44937），根路径
  200；`--stop` 退出码 0 且删除 `runtime.json`。**未执行 `apt install`**
  （sudo 需密码），因此桌面菜单、`/usr/bin/harness` 符号链接与卸载流程未实测。
- 回归：Python **142 passed**（新增 Linux 通知测试）；Ruff **All checks passed**；
  mypy strict **no issues in 21 source files**；Vitest **28 passed**（8 文件）；
  `npm run build` 通过（46 modules，JS 280.31 kB / CSS 17.49 kB）。
- 未验证 / 限制：WSL 不等于原生 Ubuntu 26.04 桌面；系统浏览器打开、桌面菜单、
  zenity 弹窗、Secret Service 凭证库、真实模型调用、安装/卸载与开机自启均未在
  原生系统验证。`/api/credentials` 在 WSL 中返回空列表，未证明 Secret Service
  可用；按 TDR-003 在原生验证前保持“未验证”。构建未签名；`.deb` 仅 `libc6`
  依赖，zenity/gnome-keyring 为 Recommends。
- 用户验收（2026-12-02）：用户在本机双系统 Ubuntu 26.04 测试后反馈
  “Ubuntu测试非常良好”，T-013 转 `Done`，TDR-013 转 `Accepted`。用户未逐项
  提供安装命令、桌面截图或 Secret Service 结果，代理也未复跑原生命令；因此
  本条只记录用户整体验收，不把 WSL 证据升级为原生逐项证据。
- 状态：`Done`（2026-12-02 用户验收）。

### 3.13 T-014 UI 设计刷新（2026-12-02 实现；2026-12-04 用户视觉与交互复核通过）

- 范围：仅调整 Web UI 的信息架构与视觉系统，不改变任务、事件、凭证、策略、
  动作与 Agent 循环的 API 和语义；不引入 DSH 的 Cordis 插件容器、动态模块表、
  dockkit 或声明合并类型体系。
- 方向：宽屏三栏工作台（任务导航 / 任务详情 / 运行控制）；统一 token、
  明暗主题、焦点态与 reduced-motion；窄屏退化为单列并保留全部操作。

实现结果：

- 页面外壳改为三栏：左栏任务导航与接回，中栏任务详情与事件，右栏运行控制；
  右栏五个标签（新建/项目/凭证/策略/模型）只挂载当前面板。
- 新增语义 token 层与明暗主题；首屏前脚本读取 `harness-theme` 或
  `prefers-color-scheme`，顶栏可手动切换并写入 `localStorage`，不涉及任务数据。
- 检查点与执行区改为可折叠 disclosure；无待处理动作时事件时间线保持首屏可见。
- 窄屏 `≤1120px` 右栏变为抽屉，`≤820px` 退化为单列；顶栏按钮显式开关并带
  `aria-expanded`/`aria-controls`，焦点态与 reduced-motion 已覆盖。
- 构建产物更新为 `assets/index-CMxJmXje.css` 与 `assets/index-DJjTpwVi.js`。

验证（2026-12-02）：

- 前端 `npm run test`：**31 passed**（8 文件；新增主题/标签切换、折叠面板与
  窄屏默认收起测试）。
- 前端 `npm run build`：**47 modules**；JS **284.90 kB**（gzip 87.19）、
  CSS **26.09 kB**（gzip 5.65）、`index.html` 1.02 kB。
- Python `pytest`：**142 passed**，1 warning；`ruff check .`：**All checks passed**；
  `mypy`：**no issues found in 21 source files**。
- 回环 UI 布局实测（临时 home、端口 4276）：
  - 1440×900：三栏 `292 / 744 / 360`，无横向溢出；详情高度 844/844，
    事件列表 442/1428 内部滚动；检查点与执行默认折叠。
  - 1024×900：两栏 `280 / 710`，右栏抽屉默认收起；无横向溢出。
  - 390×844：单列 374px，右栏收起；详情 752/752，事件列表 388/1535；无溢出。
  - 明暗切换后 `data-theme=light`、`localStorage=light`，背景
    `rgb(243,244,242)`、文本 `rgb(27,33,29)`。
- 证据目录（仓库忽略）：`build/ui-smoke-t014/shots/`，含
  `desktop-1440.png`、`tablet-1024.png`、`mobile-390.png`、
  `run-detail-dark-1440.png`、`run-detail-light-1440.png`、
  `run-detail-checkpoint-1440.png`、`run-detail-mobile-390.png`、
  `policy-light-1440.png`。截图由 headless Edge CDP 按精确视口生成；
  应用内浏览器本次返回 `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`（viewport 0x0），
  未取得应用内截图，也未使用 OS 级鼠标/键盘/UIA。
- 状态：`In Progress`，等待用户视觉与交互复核；批准前 TDR-014 保持
  `Proposed`，不写成已验收能力。`AGENTS.md` 基线仍为用户已批准的
  **142 / 28**，T-014 新增 3 项前端测试后当前实际 **142 / 31**；基线更新
  待用户复核时一并批准。

分发包重建（2026-12-02，用户指出 `.exe` 与 `.deb` 仍是旧 UI）：

- 原因：此前只重建了 `src/harness/web`，`dist/Harness.exe` 与 Linux `.deb`
  仍包含旧静态资源；本次按 T-014 源码重新打包，不改动功能代码。
- Windows：`powershell -File packaging/windows/build.ps1` 重建成功。
  `dist/Harness.exe` **21,564,505 字节**，SHA-256
  `5c42461a1a56358829d97cb1e698be4eb25e6e0d636c155486e541b89e1582b1`。
  临时 home `build/package-verify-win-t014`、端口 4278：health 200、根页面 200，
  实际引用 `/assets/index-DJjTpwVi.js` 与 `/assets/index-CMxJmXje.css`，两者
  均 200；未认证 `/api/runs` 401。第二次启动复用同一后台并输出“Harness 已在
  运行”（退出码 0，`--no-browser` 下不弹窗）；`--stop` 输出已停止，
  `runtime.json` 删除、端口释放。未使用 OS 级鼠标/键盘/UIA。
- Ubuntu：在 WSL Ubuntu 26.04.1（x86_64、Python 3.14.4、PyInstaller 6.22.3）
  将当前源码与 Web 资源同步到 `/home/chisato/harness-build-src` 后执行
  `HARNESS_BUILD_VENV=/home/chisato/harness-build-src/.venv-linux bash
  packaging/linux/build.sh`。产物：
  - `dist/Harness` **23,774,712 字节**，SHA-256
    `fef546c129a6573c05d372125776a241e538765b1f988ef762cc513e838a9d68`；
  - `dist/harness-workbench_0.0.1_amd64.deb` **23,435,482 字节**，SHA-256
    `795ce42866cd629b79ddae414fe5747538201e05cf254434f77405686e80b99a`，
    `Version 0.0.1`、`Architecture amd64`、`Installed-Size 23288`。
  `packaging/linux/verify.sh ./dist/Harness` 输出
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=54661`，
  随后停止、端口释放、`Linux executable acceptance passed.`。另以临时 home
  实测根页面引用上述新 JS/CSS 且均 200（端口 53975）。`.deb` 解包后的
  `/opt/harness/Harness` 哈希与 one-file 一致，`verify.sh` 复验通过
  （端口 47457）；`/usr/bin/harness` 符号链接指向 `/opt/harness/Harness`。
  两份产物已复制到 Windows `dist/`（`Harness-linux-x86_64` 与 `.deb`），
  哈希与 WSL 构建一致。
- 限制：Linux 证据仍来自 WSL，不等于原生 Ubuntu 桌面逐项复验；未执行
  `apt install`/卸载，未验证桌面菜单、系统浏览器、zenity 与 Secret Service；
  三个产物均未签名。Windows 本次未重复验证 MessageBox 图形弹窗，T-008 的
  用户验收结论不变。
- 回归不受影响：Python **142 passed**、前端 **31 passed**、Ruff 与 mypy 全绿。
  分发包已与当前 `src/harness/web` 对齐。
- **用户复核（2026-12-04）**：用户完成 T-022 与 T-014 视觉/交互复核并指示继续；
  T-014 标 `Done`，TDR-014 转 `Accepted`。复核未逐项书面说明，代理未复验
  人工点击路径。
- 后续：T-015A 完成后已按同一源码再次重建三份产物，见 3.14；本节的旧哈希只作
  T-014 当时证据，不再代表当前 `dist/`。

### 3.14 T-015A Gitea 只读连接与浏览（2026-12-02，实现完成，待真实令牌/隧道验收）

- 范围：按 TDR-015 先交付只读层；没有克隆、分支、提交、推送、PR 创建或 SSH
  隧道管理代码。Gitea 基址固定 `http://127.0.0.1:13000`，令牌存
  `harness:gitea:lab`，隧道由用户手动建立。
- 实现：`src/harness/gitea.py` 使用 `httpx.Client(trust_env=False,
  follow_redirects=False)`，只在 `Authorization` 头发送令牌；状态接口区分
  未配置、不可达、401/403、正常连接；仓库列表最多 50 个；详情读取仓库、分支、
  最近提交、开放 PR 与 Issue。响应结构缺字段/非 JSON 显式报错，路径参数校验
  拒绝 `..`、斜杠和控制字符。
- API：`GET /api/gitea/status`、`GET /api/gitea/repos`、
  `GET /api/gitea/repos/{owner}/{repo}`，均要求 Harness 会话。
- 前端：`GiteaPanel.tsx` 加入右侧「Gitea」标签；无令牌引导到「凭证」面板；
  隧道未开、令牌被拒、正常连接显示不同状态；仓库详情只读展示，不含写按钮。
- 文档：README 同步六标签、Gitea 只读边界、当前回归数字与分发包待重建说明。
- 测试（2026-12-02）：Python **152 passed**（新增 10 项 Gitea 测试，覆盖无凭证
  不访问网络、版本/用户、不可达、403、404、列表/详情、默认分支提交查询、
  路径注入与畸形响应、令牌不回显）；前端 **36 passed**（新增 Gitea 面板 4 项
  与 App 标签加载 1 项）；`ruff check .` **All checks passed**；mypy strict
  **22 source files**；`npm run build` **48 modules**（JS 291.19 kB / gzip
  88.72；CSS 28.66 kB / gzip 6.03；`index-CdwGci3f.js` /
  `index-5cHBhjYk.css`）。
- 回环冒烟（2026-12-02）：临时 home `build/verify-gitea`、端口 4279；未认证
  `/api/gitea/status` **401**；带会话 **200**，`configured=false`、
  `reachable=false`、`authenticated=false`，detail 含 provider/profile，
  响应不含会话令牌；根页面 **200** 且引用新 JS；`POST /api/shutdown` 后
  `runtime.json` 删除、4279 端口释放。未保存任何 Gitea 令牌，未向真实 Gitea
  发送请求。
- 未验证：真实 `gitea:lab` 令牌、真实 SSH 隧道、实际仓库列表/分支/PR/Issue
  数据、令牌 scope 与桌面/Ubuntu 表现；T-015A 完成前不宣称 Gitea 端到端可用。
- 状态：`In Progress`；TDR-015 保持 `Proposed`。用户验收 T-015A 后再进入
  T-015B；克隆/写入需要新的用户授权与一次性测试分支。
- 分发包重建（2026-12-02，用户指出旧包缺少 Gitea 标签）：Windows
  `dist/Harness.exe` **21,576,931 字节** SHA-256 `42db736a…`；Linux
  one-file `Harness-linux-x86_64` **23,787,992 字节** SHA-256 `dd2e77b7…`；
  `.deb` **23,450,530 字节** SHA-256 `c7dc0c3a…`。Windows 包以临时 home
  `build/package-verify-win-gitea`、端口 4278 复验 health/根页面 200，
  `index-CdwGci3f.js` 与 `index-5cHBhjYk.css` 均 200，JS 含 Gitea UI，
  未认证 `/api/gitea/status` 401，bootstrap 后 200/`configured=false`；
  `--stop` 后 runtime 删除、端口释放。Linux `verify.sh` 输出
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=43707`；
  `.deb` 内 `/opt/harness/Harness` 与 one-file 哈希一致，解包二进制复验
  Gitea UI/API 和停止；两份产物已复制到 Windows `dist/`，哈希一致。
- 流程修正：`python -m harness` 是前台后台进程，只接受 `--home/--port/
  --no-browser`，不支持 `--stop`；停止源码后台用 Ctrl+C 或另开终端执行
  `harness-launcher.exe --stop`。打包版 `Harness.exe` 支持 `--stop`。
  今后涉及 Web UI 或后端能力的分发改动，验收前必须同步重建 Windows
  `.exe` 与 Linux one-file/`.deb`，不能再留旧包。

### 3.15 T-015B 克隆与本机工作区（2026-12-02，实现与真实 Gitea 验证完成，待用户 UI 验收）

- 前置验收：2026-12-02 用户提供真实工作台截图，Gitea 显示“已连接 · v28.4.0”、
  登录名 `@vista777-nk` 与四个仓库（`RZTL/RZTL`、`RZTL/_cargo-index`、
  `vista777-nk/_cargo-index`、`RZTL/pilot-sandbox`）；T-015A 的真实令牌与手动
  隧道验收通过。
- 范围：按 TDR-015 实现克隆、本机工作区摘要/状态/diff、显式 fetch 与
  `pull --ff-only`；没有分支创建、提交、推送、PR 创建、合并或隧道管理代码。
- 后端：新增 `src/harness/gitea_workspace.py`。Gitea 基址固定
  `http://127.0.0.1:13000`，只识别该回环 origin；克隆目标必须是已存在的父目录下
  的不存在绝对路径，拒绝根目录、已登记项目根和重名项目；成功后按现有 projects
  注册表登记并返回摘要。只读状态解析 `git status --porcelain=v2 --branch`，
  返回分支、upstream、ahead/behind、变更列表、diffstat 与最近提交；
  diff 合并且/未暂存并设 64 KiB/200 条/20,000 字符上限。fetch 使用显式 refspec；
  pull 先拒绝脏工作区或 detached HEAD，再 fetch 并只执行 `git merge --ff-only`，
  非快进返回 409，绝不 stash、reset 或覆盖本地改动。
- 令牌隔离：令牌只从 OS 凭证库 `harness:gitea:lab` 读取，只通过子进程环境
  `GIT_CONFIG_COUNT/KEY_0/VALUE_0` 注入 `http.extraHeader`；不进入 argv、URL、
  `.git/config`、响应或日志。Git 子进程禁用 system/global 配置、重定向、代理与
  凭证助手，使用空的 hooks 目录；网络操作前拒绝 `include.*`、`url.*`、代理与
  重定向相关本地配置；stdout/stderr 统一擦除令牌。网络操作串行化。
- API（均要求 Harness 会话）：`GET /api/gitea/workspaces`、
  `POST /api/gitea/repos/{owner}/{repo}/clone`（201）、
  `GET /api/gitea/workspaces/{project_id}`、
  `GET /api/gitea/workspaces/{project_id}/diff`、
  `POST /api/gitea/workspaces/{project_id}/fetch`、
  `POST /api/gitea/workspaces/{project_id}/pull`。
- 前端：按 TDR-015 新增全宽「代码工作区」，激活时替换三栏主区并隐藏右栏开关；
  显示分支/upstream/ahead-behind/变更数/最近提交，提供显式 fetch、带确认的
  `pull --ff-only`、变更列表、diffstat 与按需完整 diff；Gitea 面板新增本机
  工作区列表与克隆表单（项目名可编辑、绝对目标路径、可选 `run_command`
  工具开关），克隆成功后自动打开代码工作区。所有 token 只存在于后端。
- 测试（2026-12-02）：Python **163 passed**（T-015B 新增 11 项，覆盖会话要求、
  列表/状态/diff、克隆令牌只在子进程环境、项目登记、已存在/相对/缺父目录拒绝、
  无令牌不调用 Git、fetch/pull、脏工作区拒绝、不安全本地配置拒绝、非 Gitea
  remote 忽略、内嵌凭据告警与项目 ID 404）；前端 **45 passed / 10 文件**（新增
  代码工作区 5 项、Gitea 面板克隆与本机工作区 2 项、App 全宽工作区与成功提示 2 项）；
  `ruff check .` **All checks passed**；mypy strict **23 source files**；
  `npm run build` **49 modules**（JS 301.48 kB / gzip 91.29；CSS 33.85 kB /
  gzip 6.69；`index-DHIrRztZ.js` / `index-BYOAbhUi.css`）。
- 真实 Gitea 验证（2026-12-02，用户手动隧道开启）：临时 home
  `build/live-t015b/home-20261202-220927`，只写入凭证元数据后从 OS 凭证库读取
  真实 `gitea:lab` 令牌（长度 40，未打印）。克隆 `RZTL/pilot-sandbox` 到
  `build/live-t015b/pilot-sandbox-20261202-220927` 成功，分支 `main`、
  upstream `origin/main`、最近提交 `0d70d79`；随后 fetch 与干净工作区 pull
  成功。18/18 检查通过：令牌不在 `.git/config`、不在任何 Git argv、只出现在
  子进程环境；状态/diff 响应、`harness.db`、`projects.json` 与后续 argv 均无
  令牌；origin URL 为回环地址；写入一个本地文件后状态显示 dirty（1 项），
  pull 返回 **409 / `git_dirty_worktree`**，删除该文件后恢复干净并 pull 成功。
  真实请求确认 Gitea 28.4.0 的 Git HTTP 接受
  `Authorization: token <PAT>`，无需改用 Basic。
  验证脚本 `build/live_t015b.py` 与临时 home 均被 Git 忽略。
- UI 冒烟（2026-12-02，headless Edge CDP，临时 home `build/ui-smoke-t015b/home`）：
  通过 Gitea 标签选择 `RZTL/pilot-sandbox`，填写唯一项目名与绝对目标路径后点击
  克隆；成功后显示绿色 `banner-success` 提示并自动进入全宽代码工作区，分支
  `main`、跟踪 `origin/main`、↑0 ↓0、变更“无”、最近提交 `0d70d79`；右栏开关
  在代码工作区隐藏。1440 视口 `scrollWidth=innerWidth=1406`，390 视口
  `scrollWidth=innerWidth=390`、工作区宽度 390，无横向溢出。截图
  `build/ui-smoke-t015b/shots/code-workspace-1440.png` 与
  `code-workspace-390.png`（仓库忽略）。该冒烟发现克隆成功提示误用红色错误
  横幅，已新增成功样式与 `role=status`，并补 1 项 App 测试。
- 分发包重建（2026-12-02，最终源码）：Windows `dist/Harness.exe`
  **21,601,181 字节** SHA-256
  `c16feb35d8a0858b571cc2211e37b280e16ce11b13617cbb97611b3ea7693133`；
  Linux one-file `dist/Harness-linux-x86_64` **23,813,768 字节** SHA-256
  `d9880816cc80d2a0cc4576ebbffc68578b98e031814782e6361197bf9aca37b2`；
  `.deb` **23,474,908 字节** SHA-256
  `d15789bf990eb17189766193928697b466531669be869506ba8bf0310bdf3ac4`。
  Windows 包以临时 home `build/package-verify-win-t015b-final`、端口 4278 复验
  health 200、根页面 200、`index-DHIrRztZ.js`/`index-BYOAbhUi.css` 200、JS 含
  “代码工作区”、未认证 `/api/gitea/status` 与 `/api/gitea/workspaces` 均 401；
  `--stop` 退出码 0，`runtime.json` 删除、端口释放。Linux one-file `verify.sh`
  输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=35917`；
  另测临时 home 根页面引用新资源且均 200、JS 含“代码工作区”、两个 Gitea 接口
  未认证 401，`--stop` 后 runtime 删除；`.deb` 解包二进制哈希与 one-file 一致，
  运行 health/根页面 200，停止后 runtime 删除、端口释放。两份 Linux 产物已复制
  到 Windows `dist/`，哈希一致。
- 未验证：用户对全宽代码工作区与克隆表单的视觉/交互验收；真实仓库出现远端新
  提交时的实际快进合并（本次 pull 时远端无新提交）；令牌 scope 最小化与轮换；
  原生 Ubuntu 桌面包内 Gitea 操作；提交、推送与 PR 仍属 T-015C，未实现。
- 状态：`In Progress`；TDR-015 仍为 `Proposed`，T-015A 已验收，T-015B 待用户
  UI 验收后进入 T-015C。测试基线当前实际 **164 / 45**，`AGENTS.md` 仍写
  用户已批准的 **142 / 28**，更新需用户批准。
- 2026-12-02 用户验收 T-015B 与详情超时修复通过，批准进入 T-015C；见 3.17。
  本节“待用户 UI 验收”与旧基线数字为当时记录。

### 3.16 T-015B 详情超时误报修复（2026-12-02）

- 用户反馈：Gitea 面板同时显示绿色“已连接 · v28.4.0 / @vista777-nk”和红色
  “无法连接 http://127.0.0.1:13000。请先建立…SSH 本地转发”，但用户手动隧道
  实际可用。
- 复现与根因：真实令牌加手动隧道下，`status` 0.26 秒、仓库列表 0.09 秒均正常；
  失败只发生在 `GET /api/gitea/repos/RZTL/RZTL`。逐端点计时显示 `repo` 0.13 秒、
  `branches` 0.09 秒、`commits` **6.02 秒超时**、`pulls` 0.08 秒、`issues`
  0.07 秒。放宽到 40 秒后，Gitea `/commits` 返回 HTTP 200，耗时 **9.05 秒**、
  **965,782 字节**；加 `limit=5` 或 `sha=main` 仍接近该体积，因 Gitea 默认在
  提交对象中计算 diff 统计、验证与文件明细。原实现把 `httpx.HTTPError`
  （含读超时）统一映射为 `GiteaUnreachableError`，于是 6 秒超时被误报成
  “隧道未建立”。
- 修复：`src/harness/gitea.py` 将连接错误/连接超时仍映射
  `gitea_unreachable`（502），读/写/池超时独立映射新增
  `GiteaTimeoutError`（**504 / `gitea_timeout`**），文案明确“隧道可以连接，
  但服务或仓库数据响应过慢”；超时拆为连接 3 秒、读取 10 秒；提交列表请求显式
  携带 `stat=false&verification=false&files=false`。前端在选择仓库失败时把错误
  前缀为“读取 `<owner/repo>` 详情失败”，避免与绿色连接状态混淆。
- 真实复测（2026-12-02，同一手动隧道与真实 `gitea:lab` 令牌）：`RZTL/RZTL`
  详情 **0.54 秒**，返回 5 commits / 2 branches / 0 pulls / 0 issues；精简
  `/commits` 请求 0.15 秒、11,812 字节（对比 9.05 秒、965,782 字节）。
- UI 冒烟（headless Edge CDP，临时 home `build/gitea-detail-check`、端口 4277）：
  Gitea 标签显示“已连接 · v28.4.0 / @vista777-nk · 张凯宁”，点击 `RZTL/RZTL`
  后详情标题正确、分支与“最近提交”均出现，`inline-error` 为空；1440 视口
  `scrollWidth=innerWidth=1406`，无横向溢出。截图
  `build/ui-smoke-t015c/shots/gitea-rztl-detail-1440.png`（仓库忽略）。
- 分发包重建（2026-12-02，修复后源码）：Windows `dist/Harness.exe`
  **21,598,313 字节** SHA-256
  `8795c91da2345d2c8108bf361ed2e0b1a0aa04bc2dbeeb9795bc0af67ebe9e3b`；
  Linux one-file `dist/Harness-linux-x86_64` **23,982,496 字节** SHA-256
  `d196ed0410f9bf027f35e02cf59cfa88dc9deda7b6fba80f54e2c7b31e745b9a`；
  `.deb` **23,647,896 字节** SHA-256
  `27bd7239cd68b70ebc917f5c3ac6fc42988082cd0771c05c3583c768353ec5a4`。
  Windows 包以临时 home `build/package-verify-win-t015c-1796223033`、端口 4278
  复验 health/根页面 200，`index-4MZv8PH6.js`/`index-BYOAbhUi.css` 均 200，JS
  含“代码工作区”与“详情失败”，未认证 `/api/gitea/status` 401，bootstrap 后
  `configured=false`；`--stop` 退出码 0，`runtime.json` 删除、端口释放。Linux
  修复后的 `packaging/linux/build.sh` 从头重建成功，one-file `verify.sh` 输出
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=50855`；
  另测包内引用新资源、JS 含“代码工作区/详情失败”、未认证 Gitea 401 与
  bootstrap 后 `configured=false`，停止后 runtime 删除；`.deb` 解包二进制哈希
  与 one-file 一致，同一套检查通过。两份 Linux 产物已复制到 Windows `dist/`，
  哈希一致。构建时发现原 `build.sh` 在 WSL `/mnt/f` 下生成 0777 的 `DEBIAN`
  目录而被 `dpkg-deb` 拒绝；已改为在 `${TMPDIR:-/tmp}` 组装包树并用 `trap`
  清理，最终按修正后的脚本完整重建并通过上述验收。
- 测试（2026-12-02）：Python **164 passed**（新增 1 项读超时映射测试，并扩展
  默认分支测试断言 `stat/verification/files=false`）；前端 **45 passed / 10 文件**；
  `ruff check .` **All checks passed**；mypy strict **23 source files**；
  `npm run build` **49 modules**（JS 301.53 kB / gzip 91.31；CSS 33.85 kB /
  gzip 6.69；`index-4MZv8PH6.js` / `index-BYOAbhUi.css`）。
- 未验证：慢速/拥塞隧道下的重复压测；10 秒读取超时为经验阈值；用户尚未对修复
  后的截图做验收；T-015C 写入能力仍未实现。

### 3.17 T-015C 分支、提交、推送与 PR（2026-12-02 实现与本机 UI 冒烟；2026-12-05 真实远端写完成）

- 前置验收：用户 2026-12-02 确认 T-015B 与详情超时修复“验收通过”，批准更新
  文档并继续 T-015C；TDR-015 转 `Accepted`。T-015A/B 的真实令牌与手动隧道
  继续有效当次。
- 后端：扩展 `src/harness/gitea.py`（仓库概要、分支列表/单分支、创建 PR；
  409/422 映射 `gitea_request_rejected`；不实现合并/批准/删除）；扩展
  `src/harness/gitea_workspace.py`：
  - `GET .../write-context` 返回当前/默认/受保护分支、本地/远端分支、身份、
    ahead/behind；
  - `POST .../branches` 仅从显式本地基线创建，要求干净工作区与非 detached
    HEAD，名称经 `git check-ref-format --branch`，已存在则拒绝；
  - `POST .../commit` 再次检查默认/受保护分支与身份，只提交用户勾选且在当前
    变更列表中的路径，拒绝 ignored/unmerged、未知路径与预暂存索引；身份来自
    用户本机 Git 配置并以 `GIT_AUTHOR_*`/`GIT_COMMITTER_*` 注入，不修改全局；
  - `POST .../push` 必须 `confirm=true`，只推送当前分支，`--porcelain
    --no-tags`，不用 force、不推标签；推送前写 `gitea.push` attempt 审计，
    结束记录 ok/failed，审计失败取消远程写；
  - `POST .../pull-requests` 必须 `confirm=true`，head 必须已在远端、base 必须
    存在且不同于 head；标题/描述校验；创建前写 `gitea.pull_request` attempt
    审计；成功后只返回编号、标题与链接，不自动合并、批准或删除分支。
- 前端：`CodeWorkspace` 新增写上下文、创建功能分支、逐文件勾选提交、推送确认、
  PR 表单与成功链接；受保护分支、身份缺失、未推送分支分别禁用对应按钮并显示
  原因；远程写继续使用 `window.confirm`。
- 测试（2026-12-02）：Python **176 passed**（T-015C 新增 12 项，覆盖会话、
  write-context、分支基线/脏工作区、提交保护/身份/预暂存、push 确认与审计、
  拒绝不泄漏令牌、PR 需先推送且只创建 PR）；前端 **51 passed / 10 文件**
  （代码工作区 11 项）；`ruff check .` **All checks passed**；mypy strict
  **23 source files**；`npm run build` **49 modules**（JS 310.05 kB /
  gzip 93.37；CSS 35.82 kB / gzip 6.94；`index-vNhdSs0u.js` /
  `index-kNO_3O6R.css`）。
- UI 冒烟（2026-12-02，headless Edge CDP，临时 home `build/ui-smoke-t015c/home`，
  真实回环 Gitea、真实 `gitea:lab` 令牌与真实 Git 身份）：进入代码工作区后
  `main` 显示默认/受保护分支，提交与推送按钮禁用；从 `main` 创建
  `feature/ui-smoke-1796224633402` 后显示“当前分支可写”；写入未跟踪文件
  `notes-ui-smoke.txt`，勾选并提交成功（`06e75a1`，作者
  `vista777-nk <1687305011@qq.com>`）；无 inline error/warning；推送按钮可用，
  PR 按钮因“尚未推送”禁用；1440 视口 `scrollWidth=innerWidth=1406`，390 视口
  `scrollWidth=innerWidth=390`、工作区 390，无横向溢出；两次确认分别用于创建
  分支与提交。截图 `build/ui-smoke-t015c/shots/code-workspace-write-1440.png`、
  `code-workspace-write-390.png`、`code-workspace-forms-1440.png`（仓库忽略）。
  **未点击 push 或创建 PR**，未向远端写入；临时 backend 已用
  `harness-launcher.exe --stop` 优雅停止并清理 `runtime.json`。
- 真实远端写（2026-12-05，Qoder 应用内浏览器，临时 home
  `build/live-t015c-20261205/home`、打包 exe、端口 4277、真实手动隧道与
  `RZTL/pilot-sandbox`）：克隆、`feature/t015c-live-20261205` 分支与提交
  `42aee23` 完成后，首次 push 被本地错误提示为“无法连接”；隔离
  `git push --dry-run` 复现 Gitea `remote: Forbidden` / HTTP 403，账号级
  `admin/push/pull=true`、仓库非镜像/归档、仅 `main` 受保护，判定为 PAT 缺少
  写作用域。用户更新 `gitea:lab` 令牌后重试成功：远端分支指向
  `42aee2312d0164d4d147bebb9a8eff6b2f2ba232`，随后创建 PR #2（open，base
  `main`，head 同分支，`mergeable=true`）。未合并、未批准、未删除分支；审计
  无令牌。证据见 §4 前 2026-12-05 记录及 `build/t015c-push-success.png`、
  `build/t015c-pr-success.png`、`build/t015c-live-verify.log`。
- 分发包（2026-12-02，文档收口后按当前 T-015C 源码再次重建）：Windows 用
  `powershell.exe -NoProfile -ExecutionPolicy Bypass -File
  "packaging/windows/build.ps1"` 重建；Linux 在 WSL 源目录
  `/home/chisato/harness-build-src` 执行 `bash packaging/linux/build.sh`。
  `dist/Harness.exe` **21,615,591 字节** SHA-256
  `8e3dc366c82c0d98d079823101daff89bb6c02b906ddab78c00a9d01843762bf`；
  `Harness-linux-x86_64` **23,828,152 字节** SHA-256
  `1ff92c66dbf6e7aafc301ea0f748784ee4a9ff92d4fb31370ff7a30e099db8c0`；
  `.deb` **23,488,612 字节** SHA-256
  `1857e95b3664cb6ee22de05853c50a64e3ac90adedb6ab1b2b5495feffeb23f4`。
  Windows 包以临时 home `build/package-verify-win-docs-1796226755`、端口 4278
  显式复验 `/api/health` 200/`status=ok`/端口一致、根页面 200，
  `index-vNhdSs0u.js`/`index-kNO_3O6R.css` 均 200、JS 含
  `write-context`/`pull-requests`、未认证 Gitea 401、bootstrap 后
  `configured=false`，`--stop` 清理 runtime 与端口；日志
  `build/win-package-check-docs-20261202.log`。Linux one-file `verify.sh` 输出
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=40577`；
  另测同一资源与 JS 标记、Gitea 401/`configured=false`（端口 35943），停止后
  runtime 删除；`.deb` 解包二进制哈希与 one-file 一致，解包二进制复验
  `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=44523`
  并停止释放。两份 Linux 产物与 `dist/Harness` 已复制/更新到 Windows `dist/`，
  哈希一致；日志 `build/linux-build-docs-20261202.log`、
  `linux-verify-docs-20261202.log`、`linux-package-check-docs-20261202.log`、
  `linux-deb-check-docs-20261202.log`。
- 未验证：受保护分支的远端拒绝、Gitea PR 字段/审批规则；原生 Ubuntu 包内写
  操作；写入令牌最小权限与轮换流程；T-015C 新包未在原生 Ubuntu 桌面复验。
- 状态：`In Progress`；T-015C 真实远端 push/PR 已完成，待用户验收；TDR-015
  `Accepted`。实现时基线 **176 / 51**，当前全量基线 **277 / 1 skipped**、
  前端 **83 / 15**、mypy **29**。

### 3.18 T-016 Workspace v1 设计（2026-12-02 起草；2026-12-04 T-016A 冻结）

- 范围：只写设计，不实现工作区、远程执行或文件工具；不改运行代码。
- 用户已拍板：项目与工作区一对多；工作区主配置放 Harness 本机目录、仓库文件
  可选且密钥永不入仓；SSH 首版使用系统 OpenSSH + SFTP；远程工作区按数据出机
  逐次授权并审计。
- 设计记录：`docs/decisions/TDR-016-workspace-model.md`，2026-12-04 用户审阅
  后指示继续，状态转 `Accepted`；§2.10 冻结 v1 注册表 schema、错误码、能力
  矩阵与审计字段。
- T-016B 拆分为 B1（登记/探测/状态/UI 与 `run.workspace_id`）、B2（现有
  `run_command` 接入 target 抽象、WSL2 显式执行）；SSH 留到 T-016C/D。
- 未实现/未验证：工作区文件读写、进程/桌面、远程 SSH、远程授权与真实目标
  验收。不得据此宣称三端工作区可用。
- 状态：`In Progress`；T-016A 完成，T-016B1 见 3.20，T-016B2 见 3.21。

### 3.19 T-017 工作记忆与检索 v1（2026-12-04，实现、本机 API/UI 冒烟与用户验收完成）

- 范围拍板：用户 2026-12-04 选择 v1 只索引元数据并预留扩展（`workspace_id`）；
  不做文件内容、向量、云嵌入或模型摘要。无新增 TDR；边界记录在本节与 5.1。
- 后端：新增 `src/harness/memory.py`（派生 FTS5 索引）与 `Memory*` /
  `ResumeSummary*` 模型；`Settings.memory_db_path` 指向 `data/memory.db`。
  - 索引：`memory_docs` 存 run/event/artifact 文档，`memory_fts` 使用
    `tokenize='trigram'` 外部内容表与触发器；启动或计数不一致时自动
    `rebuild`。`memory_cursor` 按 run 增量同步，`memory_meta` 记录同步状态。
  - 隐私：只索引任务标题、白名单事件摘要（run.*、artifact.added、action.*、
    agent.*、model.* 的固定字段）与产物名；提示词、备注、检查点说明、argv、
    stdout/stderr、metadata、错误详情与产物正文不进入索引；未知事件只保留
    类型名。
  - API：`GET /api/memory/status`、`GET /api/memory/search`（≥3 字符 FTS5
    短语 + `bm25`，1–2 字符 LIKE 回退；`project`/`run_id`/`kind`/`limit`
    过滤）、`GET /api/memory/timeline`、`POST /api/memory/rebuild`、
    `GET /api/runs/{run_id}/resume-summary`（固定规则，最近事件/检查点/产物/
    动作/模型调用与下一步建议；`source=deterministic_rules`、
    `model_calls_made=0`，不读密钥、不调用模型）。全部要求 Harness 会话；
    FTS5 不可用时 status 返回 `available=false`，search/rebuild 返回 503。
  - 启动时在 lifespan 尝试一次同步；失败只记 warning，不阻塞启动，错误通过
    status 的 `sync_error` 展示。
- 前端：`MemoryPanel`（右栏「检索」标签）：索引状态、关键词与项目检索、
  结果类别徽章、点击结果打开对应任务、按项目时间线、打开任务与续跑摘要、
  确认后重建；明确提示只索引元数据、不出机。时间线先加载（服务端同步）再读
  status，避免首屏计数落后一次加载。
- 测试（2026-12-04）：Python **189 passed**（T-017 新增 13 项：会话、状态与
  不可用、检索与过滤、两字回退、自由文本不入索引、幂等同步/重建、时间线、
  确定性续跑摘要与 404、空任务摘要）；前端 **55 passed / 11 文件**（新增记忆
  面板 4 项）；`ruff check .` **All checks passed**；mypy strict **24 source
  files**；`npm run build` **50 modules**（JS 317.93 kB / gzip 95.28；CSS
  38.27 kB / gzip 7.25；`index-CisUYsi8.js` / `index-Br1_L76q.css`）。
- 真实回环 API（临时 home `build/ui-smoke-t017/home`、端口 4285）：创建 2 个
  任务（实验作业2 · 基线复跑 / 论文图表整理）、检查点、`action.requested`、
  产物并流转中断；同步后 `docs=10`（任务 2 · 事件 7 · 产物 1），
  `tokenizer=trigram`、`sync_error` 空；“实验作业”命中 3 条（产物/事件/
  任务）、“校验”2 条、“论文”1 条；时间线按更新时间倒序；中断任务续跑摘要
  含“状态为已中断”“没有可用检查点”“本摘要由固定规则生成，未调用模型”。
  记录 `build/ui-smoke-t017/api-check.log`（仓库忽略）。
- UI 冒烟（headless Edge CDP，应用内浏览器本次 viewport 0×0，沿用 T-014/
  T-015C 方式）：检索标签显示“已索引 10 项（任务 2 · 事件 7 · 产物 1）”；
  检索“实验作业”显示结果 3 条；点击产物命中打开对应任务详情；对中断任务
  生成续跑摘要，三段规则建议与“未调用模型”均显示；`window.confirm` 后重建
  索引成功、无 inline error；1440 视口 `scrollWidth=innerWidth=1406`，390 视口
  均为 390，无横向溢出；控制台仅 favicon 404（应用未提供 favicon，属既有
  行为）。截图 `build/ui-smoke-t017/shots/memory-panel-1440.png`、
  `memory-panel-390.png`，日志 `build/ui-smoke-t017/smoke.log`（仓库忽略）。
  后台经 `POST /api/shutdown` 优雅停止（health 000）；因本次为直接
  `python -m harness` 启动，`runtime.json` 按既有语义保留。
- 分发包（2026-12-04，按 T-017 源码重建）：Windows 用
  `packaging/windows/build.ps1`，Linux 在 WSL 源目录
  `/home/chisato/harness-build-src` 执行 `packaging/linux/build.sh`。
  `dist/Harness.exe` **21,640,651 字节** SHA-256
  `ef5868fc95ce62736fc20e1873dd078ecef13af326f5d578d04cb6311da9e582`；
  `Harness-linux-x86_64` **23,855,240 字节** SHA-256
  `9ae3528b14245b6be4ee4e3f52a112995ffc547789f39951f9f2489cf2e5662b`；
  `.deb` **23,515,708 字节** SHA-256
  `e1a023b1246ea4ff7f927e0f2c8b9550bbb20bea592d2f4cbeb85dce26aaa802`。
  Windows 包（端口 4278、临时 home）复验 health/根页面/`index-CisUYsi8.js`/
  `index-Br1_L76q.css` 200、JS 含 `工作记忆与检索`/`memoryQuery`/
  `memory/timeline`/`resume-summary`、未认证 memory 401、bootstrap 后
  `available=true`/trigram、创建任务后检索命中、续跑摘要
  `deterministic_rules`，`--stop` 清理 runtime 与端口；日志
  `build/win-package-check-t017.log`。Linux one-file 通过
  `packaging/linux/verify.sh`（`health=200 root=200 js=200 css=200
  runs=401 bootstrap=303 port=39501`，停止释放）与同一套 memory 检查
  （端口 50877）；日志 `build/linux-verify-t017.log`、
  `linux-package-check-t017.log`。`.deb` 解包后二进制 SHA-256 与 one-file
  一致，并通过同一 memory 检查（端口 47111）；日志
  `build/linux-deb-check-t017.log`。`dist/Harness` 已同步为同一 one-file
  哈希。构建日志 `build/win-build-t017.log`、`linux-build-t017.log`。
- 未验证：内容/向量检索、保留与经验晋升策略、跨 workspace 检索（`workspace_id`
  当前恒为空）、Ubuntu 原生；用户交互细节未逐项书面确认。
- 验收（2026-12-04）：用户反馈“没什么问题，继续吧”，T-017 验收通过，已提交
  并推送为 `f421242`；`AGENTS.md` §6 基线已更新为 **189 passed / 前端
  55 passed（11 文件）**。
  仍不得把元数据检索称为完整“分层记忆”（偏好/项目事实/经验晋升未实现）。
- 状态：`Done`（2026-12-04 用户验收）。

### 3.20 T-016B1 工作区登记与只读探测（2026-12-04 实现，已通过用户审阅）

- 范围：登记、列表、详情、删除、只读探测、状态/能力矩阵、前端「工作区」
  面板与 `run.workspace_id`；不做 `run_command` target 路由、WSL2 执行、
  文件读写、进程、桌面或 SSH。
- 后端：新增 `src/harness/workspaces.py`。
  - 注册表 `home/workspaces.json` version 1，严格 JSON：未知字段拒绝、最多
    50 个、未知 kind / 重复 id / 同项目重名 / 缺失项目拒绝；写入使用临时文件
    + `os.replace` 原子替换。本机根路径 `resolve(strict=True)` 且不能是盘符
    根；WSL2 根必须 POSIX 绝对路径、拒绝 `\`、`..` 和 `/`，且必须指定发行版。
  - 探测：Windows 本机读取系统/架构/Python/Git 与根路径存在性；WSL2 通过
    `wsl.exe -d <distro> --exec /bin/sh -c <固定脚本>` 读取 `uname`、`$SHELL`、
    `/etc/os-release`、`python3`、`git` 与根路径。必须用 `--exec`：使用 `--`
    时 WSL 会走默认 bash 并丢弃位置参数（真实探测时发现并修复）。
  - 审计：`workspace.added/removed/probe`，只含 id/project/kind/name/root/
    reachable/root_exists/error_type/duration/result，无密钥。
  - API：`GET/POST /api/workspaces`、`GET/DELETE /api/workspaces/{id}`、
    `POST /api/workspaces/{id}/probe`，全部要求 Harness 会话；稳定错误码见
    TDR-016 §2.10。新建任务可带 `workspace_id`，项目由工作区继承，不一致
    返回 409 `workspace_project_mismatch`。
  - `runs.workspace_id` 持久化；旧库通过 `PRAGMA table_info` + `ALTER TABLE`
    迁移并建索引；事件、产物与记忆索引文档携带同一标识。
- 前端：右栏增至 8 标签并新增 `WorkspacePanel`：项目选择、名称、类型、
  根路径、WSL 发行版、登记、列表、探测与确认删除；探测结果展示可达性、
  系统/发行版/Shell/Python/Git/根路径与能力文案“运行、读取、写入、进程、
  桌面未开放”。
- 测试（2026-12-04）：Python **200 passed**（新增 `tests/test_workspaces.py`
  11 项：401、CRUD/过滤/删除保留目录、审计、校验矩阵、WSL2 注册、损坏
  注册表、WSL 不可用/成功/失败/超时/根缺失、run 项目继承与记忆
  `workspace_id`、旧表迁移）；前端 **59 passed / 12 文件**（新增工作区面板
  4 项）；`ruff check .` 全绿；mypy strict **25 source files**；`npm run
  build` **51 modules**（JS 324.60 kB / CSS 39.08 kB；`index-B4X3fKfJ.js` /
  `index-ChLpDGT1.css`）。
- 真实探测（临时 home `build/wsl-evidence-20261204`）：WSL2
  Ubuntu 26.04.1 LTS、x86_64、Python 3.14.4、Git 2.53.0、`/bin/bash`、根
  `/home/chisato` 存在；Windows 本机 Windows AMD64、Python 3.13.18、Git
  2.50.1.windows.1。run `50cd6129c4224135ac50b4918bc1a0fe` 绑定工作区
  `e61af61ad863477699a76a8cc1bc18ce` 并继承项目“研究/实验作业2”；证据
  `build/wsl-evidence-20261204/api-evidence.json`。
- UI 冒烟（headless Edge CDP；应用内浏览器本次 viewport 0×0）：8 标签、
  两个工作区、WSL 探测“可达”与完整环境字段、能力文案；1440×960
  `scrollWidth=innerWidth=1440`，无横向溢出。日志
  `build/ui-smoke-t016b1/smoke.log`、截图 `workspace-panel-1440.png`。
- 分发包（按 T-016B1 源码重建）：Windows `dist/Harness.exe` SHA-256
  `4b524c332654eb55e6997b2e8abf3772caecd7cfe8e74638fba219cc2b005f0d`；
  Linux one-file（与 `dist/Harness` 同步）SHA-256
  `8c19af9c200125003c20cac75cfa087eb4c02ae3f7825f33a3b9d662694e6b17`；
  `.deb` SHA-256 `de5c560e5d89fb25f195c2525e47e5c4824f6172dee3db026474ccac64820417`。
  Windows 包（端口 4279、home `package-verify-win-t016b1-1796334459`）
  实测 health、根页面/静态资源、未认证 401、bootstrap、workspaces API、
  本地与真实 WSL 探测、run 绑定与 `--stop` 端口释放；Linux one-file
  （端口 4287）与 `.deb` 解包二进制（端口 4288）通过同一冒烟，`.deb`
  解包哈希与 one-file 一致。日志 `build/win-verify-t016b1.{log,json}`、
  `build/linux-build-t016b1.log`、`linux-package-check-t016b1.log`、
  `linux-deb-info-t016b1.log`、`linux-deb-check-t016b1.log`。
- 未验证/未实现：`run_command` target 路由与 WSL2 执行（T-016B2，后由
  T-016B2 实现，见 3.21）、工作区文件读写、进程/桌面、SSH（T-016C/D）、
  原生 Ubuntu 桌面与安装/卸载；应用内浏览器本次未取得截图。该阶段工作区
  能力矩阵保持 `probe=true`，`run/read/write/process/desktop=false`。
- 验收（2026-12-04）：用户审阅后回复“没问题，继续吧”，T-016B1 验收通过，
  已提交并推送为 `55925a8`。
- 状态：`Done`（2026-12-04 用户验收）。

### 3.21 T-016B2 工作区执行目标与 WSL2 显式执行（2026-12-04 实现，已通过用户审阅）

- 范围：把现有 `run_command` 的提议/执行统一接到工作区 target 抽象；
  `windows_local` 与 `wsl2` 开放运行；空 `workspace_id` 历史任务保持项目根
  行为。不做文件读写、进程树终止、桌面、SSH 或远端授权。
- 后端（`src/harness/actions.py`、`models.py`、`app.py`、`workspaces.py`）：
  - `Action` 新增 `workspace_id`、`workspace_name`、`target_kind`、`target_root`、
    `target_distro`、`pid_scope`、`stop_result`，创建时固定目标快照；执行时
    重新解析并校验，批准后删除/改名/目标字段变化返回 409 `workspace_changed`。
  - `windows_local`：目标根规范化、cwd 限制在根内、可执行文件按目标根解析；
    与旧项目根共用本地路径校验。
  - `wsl2`：`wsl.exe -d <distro> --cd <posix-cwd> --exec <absolute> <args>`，
    不经过 shell；提议时相对 cwd 解析，执行时校验固定绝对 cwd 仍在根内；
    目标内固定 `/bin/sh` 脚本解析可执行文件绝对路径；cwd 不存在/越界
    `workspace_cwd_invalid`，找不到可执行文件 `executable_not_found`，
    `wsl.exe` 缺失/检查超时 `workspace_target_unavailable`。
  - 取消/超时/中断：本地仅终止直接子进程，`stop_result=direct_child_terminated`；
    WSL 仅终止 Windows 侧 `wsl.exe` 桥接，`pid_scope=wsl_bridge`，
    `stop_result=unknown`，错误详情明确 WSL 内进程可能仍在运行。
  - 审计：工作区绑定动作写 `workspace.command`（`phase=preflight/started/
    finished`），含 workspace/project/kind/root/action_id、退出码、耗时、
    错误类型与 `stop_result`；**不含 argv、环境变量或输出正文**。
  - 执行环境：动作环境加入 `HARNESS_WORKSPACE_ID`；WSL 侧把 `HARNESS_*`
    名称加入 `WSLENV`（`/u`），不传值，避免把 Windows 路径当 POSIX 路径。
- 前端：`CreateRunForm` 增加工作区选择，选择后继承并锁定项目；`ActionPanel`
  显示工作区/目标根/发行版、cwd 标签随目标切换、WSL 停止结果未知警告；
  `WorkspacePanel` 与 `App` 传递工作区刷新；`RunDetail` 透传工作区列表。
- 测试（2026-12-04）：Python **205 passed**（新增 local 工作区路由与审计、
  工作区删除后执行 404、WSL 桥接 argv/env/审计/取消、WSL cwd 无效/缺
  `wsl.exe`、WSL 超时）；前端 **62 passed / 13 文件**（新增工作区绑定建任务
  2 项、WSL 目标与停止结果展示）；`ruff check .` 全绿；mypy strict **25
  source files**；`npm run build` **51 modules**（JS 327.71 kB / CSS 39.08 kB；
  `index-D2O55w0q.js` / `index-ChLpDGT1.css`）。
- 真实执行（Windows 本机包与源码，临时 home）：
  - WSL Ubuntu 26.04.1：目标根写入 `after.txt`、stdout `WSL-TARGET-OK`、
    exit 0；`target_kind=wsl2`、`pid_scope=wsl_bridge`。
  - 取消 WSL 睡眠命令：`status=cancelled`、`stop_result=unknown`；采样时
    `pgrep` 未发现残留 PID，但产品仍按未知报告，不用采样结果冒充已清理。
  - Windows 本机工作区：目标根写入 `local.txt`、stdout `WINDOWS-TARGET-OK`；
    旧项目根任务：`workspace_id=""`、stdout `LEGACY-ROOT-OK`，均成功。
  - 审计 6 条 `workspace.command`，`argv_present=false`。摘要
    `build/win-verify-t016b2-source.json` / `-exe.json`，日志
    `build/wsl-evidence-20261204/verify-t016b2-{source,exe}.log`。
- UI 冒烟（应用内浏览器，打包 `Harness.exe`，端口 4286）：工作区选择后项目
  自动继承并禁用；创建任务事件含 `workspace_id`；动作面板显示
  `工作区 UI WSL 目标（WSL2）`、目标根与 `发行版 Ubuntu-26.04`；批准并执行
  真实 WSL 命令成功，stdout `UI-WSL-OK`，退出码 0。截图
  `build/ui-smoke-t016b2/0{1,2,3,4}-*.png`，控制台错误 0，摘要
  `build/ui-smoke-t016b2/ui-smoke.json`。
- Linux 分发包（WSL Ubuntu 26.04 构建与验收）：one-file 端口 4287、`.deb`
  解包二进制端口 4288；两者均 health 200、根页面/静态资源、未认证 401、
  bootstrap 303，本地工作区 `run=true`、真实命令写入与 stdout 成功、取消
  `direct_child_terminated`、旧项目根成功、审计 4 条且不含 argv。摘要
  `build/linux-evidence-t016b2/{onefile,deb}.json`，日志
  `build/linux-verify-t016b2-{onefile,deb}.log`、`build/linux-build-t016b2.log`。
- 分发包（按 T-016B2 源码重建）：Windows `dist/Harness.exe` SHA-256
  `d6d88325c5de1967cf6a414eea051d1a4976611ea8968ad9d698e54fca7079c3`；
  Linux one-file `dist/Harness` SHA-256
  `bada4a08c24b3d8fcb0dab0d1d46d47a31f0afc73d1105e9079c7221d04583ac`；
  `.deb` SHA-256
  `fb7249556bfa9927a807347a2e77b211276cd6e4c48e97370469e0df6832c6fc`。
  Windows 包与 Linux 包均覆盖 health、根页面/静态资源、401、bootstrap、
  真实执行与 `--stop`。
- 未验证/未实现：工作区文件读写、进程树终止、桌面能力、SSH（T-016C/D）；
  WSL 残留进程的可靠清理；原生 Ubuntu 桌面安装/卸载未由代理复跑；
  能力矩阵仍把 `read/write/process/desktop` 标为 false。
- 验收（2026-12-04）：用户回复“批准 T-016B2，继续推进吧”，T-016B2 验收
  通过；实现随 `85bdcc3` 提交，审批与基线文档随 `ffc01c1` 提交。
- 状态：`Done`（2026-12-04 用户批准）。

### 3.22 T-016C SSH 只读工作区（2026-12-04 用户验收；真实目标探测/列表/读取、主机密钥不匹配（模拟）/代理断线失败关闭与 1440/390 UI 冒烟通过）

- 范围（用户 2026-12-04 通过选项确认）：现有实验室主机；仅 ssh-agent/默认
  密钥；探测 + SFTP 只读。不做密码/私钥入库、远端写、命令执行、隧道管理、
  TTY、sudo、端口转发或自动重连；SSH 命令执行留到 T-016D。
- 注册表：`home/workspaces.json` 升级 **version 2**，新增 `ssh{host,port,user,
  known_hosts}`；仍读取 version 1 并在下次写入时升级；非 SSH 类型不得携带
  `ssh`，SSH 类型必须携带，`known_hosts` 必须是已存在的本机文件。
- 后端（`workspaces.py`、`models.py`、`app.py`）：
  - 系统 `ssh`/`sftp`，显式 `-p/-l`、`BatchMode=yes`、
    `PreferredAuthentications=publickey`、`StrictHostKeyChecking=yes`、
    `UserKnownHostsFile=<本机路径>`、`UpdateHostKeys=no`、
    `ClearAllForwardings=yes`、连接超时 8 秒、单次尝试；不传 `-i`，不回退
    密码，不自动重试。
  - 固定只读探测脚本返回 OS/架构/发行版/Shell/Python/Git 与根存在性；
    SFTP `cd <root>` 成功才把 `read` 标为真；未知主机/主机密钥变化、认证
    失败、不可达、SFTP 不可用均为显式错误。登记不自动连接；探测由用户在 UI
    单独触发并审计 `workspace.probe`，文件列表/读取仍需后端 `authorize=true`。
  - `POST /api/workspaces/{id}/files/list` 与 `.../read`：每次请求必须
    `authorize=true`；路径词法限制在根内，再用远端 `readlink -f` 解析符号
    链接并二次校验；目录最多 200 项；文件仅 UTF-8、最多 256 KiB，拒绝二进制
    与未知大小；审计 `workspace.transfer` 含操作/路径/结果/耗时/字节数，
    不含正文、密钥或环境变量。
  - 稳定错误码见 TDR-016 §2.10；SSH 探测在 API 中仍以 200 结果返回失败。
- 前端（`WorkspacePanel`、`types`、`api`）：新增 SSH 登记字段与提示、探测、
  “浏览文件”面板；每次列目录/读文件都用 `window.confirm` 显示目标、根与
  路径后发送授权；SSH 能力矩阵仍为 `probe/read=true`、
  `run/write/process/desktop=false`。
- 测试（实现、提示修复与解析修复后）：Python **215 passed**（新增 SSH 登记
  校验、严格主机密钥 argv、认证/主机密钥/SFTP 失败、认证失败与远端路径权限
  区分、version 1 兼容、列表/读取/授权/越界/符号链接/大小/二进制、引号处理、
  远程 `-rw-******` 掩码权限位解析）；前端 **65 passed / 13 文件**（新增
  SSH 登记、逐次确认列表/读取与失败探测不误报根不存在）；ruff 全绿；
  mypy strict **25 source files**。
- 真实实验室目标（用户逐次授权；`bit118@10.50.84.132:7000`，根
  `/data2/projectDir/vista/project1/d2l-zh`）：Windows OpenSSH 9.5p2 +
  Windows ssh-agent（密钥 `harness-lab-windows`，仅 publickey）完成主机密钥
  校验与认证。临时 home `build/harness-t016c-live-s5hojkxp`、端口 30066：
  - 探测 `reachable/root_exists=true`，Ubuntu 20.04.6 LTS、x86_64、
    `/bin/bash`、Python 3.11.7、Git 2.25.1；能力 `probe/read/git=true`，
    `run/write/process/desktop=false`。
  - 根目录列表 5 项，全部为目录；子目录 `mxnet`/`paddle`/`pytorch`/
    `tensorflow`/`学习笔记` 分别 25/25/26/25/1 项，均 explicit、ok。
  - 用户授权读取 `学习笔记/00-导论讲义.md`：29,068 字节、UTF-8 14,448 字符、
    SHA-256 `f7b92d0f8a2a68ca3abc888b48a4b9939ae5db7bb60fa4e7363c6aa48e87226c`；
    未授权 read 与 `../outside.txt` 越界均返回 400；全部 list/read 审计均
    explicit、无正文，2 条 read 中首次因解析缺陷 failed、修复后 ok。
  - 首次读取暴露远程 `ls -l` 权限位 `-rw-******` 无法被解析；放宽为接受
    `?*` 掩码位并新增回归测试，重建包后读取成功。证据
    `build/live-t016c-{probe-list,children,read}.json`。
  - Git Bash 启动时 PATH 会先命中 MSYS `ssh.exe`，无法访问 Windows
    ssh-agent；本次将 `C:\Windows\System32\OpenSSH` 置前。正常桌面/
    PowerShell 启动使用系统 OpenSSH。
- 本机 fail-closed 证据：真实 Windows OpenSSH 对 `127.0.0.1:1` 探测返回
  `ssh_unreachable`、退出码 255，未回退到其他目标。首次真实连接返回
  `Permission denied (publickey,password)`，据此修复两处误报：
  `permission denied (...)` 映射 `ssh_auth_failed`；探测失败时根路径显示
  “未知”而非“不存在”。
- 分发包复验（2026-12-04，真实主机解析修复后重建）：
  - `dist/Harness.exe` **21,679,719 字节**，SHA-256
    `bf1759cea22b5e47ebfc3b10dc2316e75ad49fe41a16f3f727c5c4831773ad8b`；
    临时 home `build/package-verify-win-t016c-exe-1796341889`，端口 4279。
    验证新资源 `index-Dt-_08wS.js`/`index-Bp7S18zZ.css`、未认证 401、
    bootstrap、SSH 探测 `ssh_unreachable` 且能力全 false、未授权 list 400、
    授权 list/read 502、审计 2 条 `workspace.transfer`（failed/explicit，
    无正文）、WSL 基线探测 `run=true` 与 `--stop`；摘要
    `build/win-verify-t016c-exe.json`。
  - WSL Ubuntu 26.04 重建 one-file 与 `.deb`：`Harness-linux-x86_64`
    **23,904,904 字节**，SHA-256
    `47c4908ffaa5f8c4140ccbfb6075ed1df08437f37f6b238cfcd62543a9ec84e7`；
    `.deb` **23,566,050 字节**，SHA-256
    `e0846bd5540a7fdc371bf8006939786390dcee798716654d200b64f375733e67`。
    T-016C 检查端口 50339 / 46583；标准 `verify.sh` 端口 60399 / 54085，
    均 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303` 并释放
    端口；`dpkg-deb -I` 元数据正常。日志
    `build/linux-build-t016c-parser-fix.log`、
    `build/linux-verify-t016c-parser-onefile.log`、
    `build/linux-verify-t016c-parser-deb.log`、
    `build/linux-verify-t016c-parser-verify-onefile.log`、
    `build/linux-verify-t016c-parser-verify-deb.log`。
- UI 冒烟（2026-12-04，headless Edge CDP）：失败路径 home
  `build/ui-smoke-t016c-r4/home`、端口 4285；填写 SSH 表单登记成功，列表显示
  `SSH 远端` 与 `researcher@127.0.0.1:1`；探测显示“不可达 /
  `ssh_unreachable`”、根路径“未知”、能力全未开放；点击“浏览文件”→“读取目录”
  出现 1 次授权确认，随后显示连接失败且无列表；1440×960 无横向溢出。截图
  `build/ui-smoke-t016c-r4/ssh-panel-1440.png`、日志 `smoke.log`（仓库忽略）。
- 失败路径（2026-12-04，客户端真实执行；不改服务器、不新增授权范围）：
  - 主机密钥不匹配（模拟）：临时 `known_hosts` 写入同类型假 ED25519 主机密钥，打包后台
    探测返回 `ssh_host_key_mismatch`，`reachable/root_exists=false`、能力全 false；
    审计 1 条 `workspace.probe` failed，0 条 transfer，无正文；假私钥已删除。
    证据 `build/live-t016c-hostkey.json`（home
    `build/harness-t016c-hostkey-2d75u4_l`）。
  - 传输中断：本机 TCP 代理 `127.0.0.1:19029` 转发真实实验主机，根列表成功后
    在读取第 7 个连接、服务端累计 17,450 字节时切断；读取返回 502
    `ssh_unreachable`，审计 read failed/explicit/0 字节、无正文，未自动重试。
    证据 `build/live-t016c-disconnect.json`（home
    `build/harness-t016c-disconnect-tc6j9ooj`）。
- 真实成功路径 UI 冒烟（2026-12-04，打包 `dist/Harness.exe` SHA-256
  `bf1759…`，home `build/ui-smoke-t016c-r5/home`、端口 51502）：新建本地项目与
  SSH 工作区 `lab d2l-zh UI`，使用真实 `known_hosts` 与 Windows OpenSSH；
  probe 显示“可达”且读取能力可见；根列表 5 项，进入 `学习笔记` 后列出
  `00-导论讲义.md`；两次 `window.confirm` 均包含目标/根/路径；未出现文件预览，
  未读取正文；1440×960 与 390×844 均无横向溢出（390 时 `scrollWidth=390`），
  控制台 0 error；审计 1 条 probe ok + 2 条 list explicit ok，无 content；
  `--stop` 后 runtime 删除、端口释放。截图
  `build/ui-smoke-t016c-r5/ssh-panel-{1440,390}.png`、结果 `ui-result.json` /
  `ui-summary.json`、日志 `smoke.log`（仓库忽略）。
- 未验证/限制：UI 成功冒烟只列目录、不读文件正文；主机密钥不匹配（模拟）/
  代理断线只做 API 路径，未在 UI 重复；删除确认与创建失败路径仍仅前端测试/
  既有失败路径覆盖；
  Windows ssh-agent 加载在重启后不持久，用户可能需重新 `ssh-add`。2026-12-04
  已由用户验收；真实目标验收后如代码再变，需再次重建三份包。
- 状态：`Done`（2026-12-04 用户验收“接受 T-016C 并更新状态，继续吧”）。证据
  与代码提交 `aa886f9`、`7f8de29`；`AGENTS.md` §6 基线更新为 **215 / 65**
  （13 文件，mypy 25 源文件）。

### 3.23 T-016D SSH 显式命令执行（2026-12-04 实现并通过用户验收；失败关闭与三份分发包复验通过；真实远程执行未授权）

- 范围：复用 T-016C 的 SSH 工作区与 `run_command` 审批/审计，不新增工具。
  动作创建只做本机路径与 SSH 配置校验，**不连接远端**；批准后执行前运行固定
  只读预检（`readlink -f`/`pwd -P`/`command -v`），解析远端 cwd 与可执行文件，
  再校验 cwd 位于工作区根内；预检失败不启动进程，动作标记 `failed`。
- 执行：系统 OpenSSH 单进程，远端命令由 `/bin/sh -c` 接收脚本与位置参数；
  每个远端词做 POSIX 单引号转义，argv 不拼入未转义 shell 文本。继续强制
  `BatchMode=yes`、仅公钥/agent、严格主机密钥、显式 `known_hosts`、单次尝试；
  不提供 TTY、交互 shell、`-i`、密码回退、端口转发或自动重连。
- 停止语义：超时/取消/后端中断只终止本机 ssh 客户端，动作标记
  `stop_result=unknown`，详情明确“远端进程可能仍在运行”；SSH 启动后连接丢失
  同样标为 `unknown`；主机密钥不匹配/认证失败发生在启动前，标为
  `not_started`。exec 的退出码按远端命令退出码解释，ssh 自身 255 映射为
  `ssh_unreachable` 等稳定错误类型。
- 审计：`workspace.command` 记录 action/workspace/project、目标根、阶段
  （`preflight`/`started`）、结果与错误类型，**不记录 argv 或输出内容**。
- 测试：Python **222 passed**（T-016D 新增 7 项：SSH 预检与转义、连接丢失、
  预检失败、取消终止本地客户端）；前端 **66 passed / 13 文件**（新增 SSH 目标
  与远端停止警告）；Ruff 全绿；mypy strict 25 源文件。
- 失败关闭验证（源码与打包 exe，2026-12-04）：不可达 `127.0.0.1:1` 的 SSH
  工作区绑定 run，创建动作 `target_kind=ssh_remote`/`pid_scope=ssh_client`；
  批准后执行返回 **502 `ssh_unreachable`**，动作 `failed`、`pid=null`、
  `stdout_bytes=0`，无 `action.started`，仅 `action.failed`；审计 1 条
  `workspace.command` 为 `phase=preflight/result=failed`，无 argv/content。
  SSH 探测能力全 false，WSL 探测 `run=true` 回归通过。摘要
  `build/win-verify-t016d-source.json`、`build/win-verify-t016d-exe.json`；
  验收脚本 `build/verify_win_t016d.py`。
- UI 冒烟（2026-12-04，打包 exe，headless Edge，home
  `build/ui-smoke-t016d/home`，端口 4279）：动作面板显示 SSH 目标
  “UI SSH fail-closed（SSH 远端）”、无沙箱、无 TTY 与远端残留提示；填写审批
  说明后批准，执行显示“SSH 目标不可达。”；刷新后动作徽标“失败”、错误详情
  可见，未出现“本机 ssh 客户端 pid”；1440×960 与 390×844 无横向溢出，控制台
  0 error；审计仅 1 条 `workspace.command` preflight/failed、无 argv；`--stop`
  后端口释放。结果 `build/ui-smoke-t016d/result.json`、截图
  `ssh-action-failed-{1440,390}.png`、`log.txt`（仓库忽略）。
- 分发包复验（2026-12-04）：`dist/Harness.exe` **21,682,340 字节** SHA-256
  `6222c89094c5789c3f8a45d429fac57069c51b22e306dc44310d3471ec8b664e`；
  `dist/Harness` **24,078,976 字节** SHA-256
  `44453477bc48a786932982aa36e3e742b09cf3f51c4796aa81e320de36c63e41`
  （同步副本 `dist/Harness-linux-x86_64` 同哈希）；
  `.deb` **23,744,058 字节** SHA-256
  `e212460fb3eb4b032a013d468f2a954b99ed43c5ce544f7cadeabdd5a1c2ae68`。
  Windows exe、Linux one-file 与 `.deb` 解包二进制均验证 health、新资源
  `index-BbAAaYh1.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap、SSH 探测/
  文件/动作失败关闭、WSL 探测与 `--stop` 端口释放；`.deb` 解包二进制与
  one-file 同哈希。日志 `build/linux-build-t016d.log`、
  `build/linux-verify-t016d-onefile.log`、`build/linux-verify-t016d-deb.log`、
  `build/linux-deb-info-t016d.txt`。
- 未验证/限制：**真实实验室主机未执行任何远程命令**；成功、超时、取消与
  远端残留需用户逐次授权后另取证据；主机密钥/认证失败在 T-016D 执行路径上的
  UI 展示未复验；无 TTY、交互式登录、SFTP 写入、进程树终止或自动重连。
- 状态：`Done`（2026-12-04 用户验收；真实远程执行仍未授权，需逐次确认）。
  代码与文档尚未提交；`AGENTS.md` §6 基线已按验收同步为 **222 / 66**
  （13 文件，mypy 25 源文件）。

### 3.24 T-018 只读文件工具 v0（2026-12-04 实现并通过用户验收；三份分包与 UI 冒烟通过）

- 范围（用户 2026-12-04 确认）：**模型工具＋三端**——`list_files`/`read_file`
  进入项目工具白名单，模型可提议但沿用待批准动作，由人批准/执行；目标覆盖
  `windows_local`、`wsl2`、`ssh_remote`。拒绝策略采用**按名拒绝＋排除目录**：
  读拒绝 `.env`、`id_rsa`、`*.pem`、`credentials` 等敏感名；列目录和读路径都
  排除 `.git`/`.venv`/`node_modules`/`__pycache__`。
- 执行模型：文件动作同步执行、`pid_scope=file`、不启动进程；`realpath` 根内
  校验与符号链接复核；列目录最多 200 项，读文件仅 UTF-8、最多 256 KiB。
  本机与 WSL2 走现有工作区服务（WSL 使用固定只读 Python 脚本）；SSH 复用
  SFTP 只读通道，仍要求逐次授权。错误类型保持
  `workspace_file_sensitive`/`workspace_path_excluded`/
  `workspace_path_outside_root`/`workspace_path_not_found` 等显式值。
- 留证与出机：结果写入内容寻址产物（`action-<id>-listing.json`/
  `action-<id>-file.txt`），动作面板显示目标、条目数、大小/SHA-256 与正文
  预览；Agent 续跑只回填列目录条目与文件正文前 16 KiB，新增 `logs`/`metadata`
  数据类，`read_file` 另加 `code`，发送前仍经 `CloudEgressGate`。审计
  `workspace.transfer` 仅记录路径、操作、结果与授权来源（`action_approved`），
  不含正文；事件不含 argv/正文。
- 前端：动作面板新增“列目录/读文件”、目标根、条目数与文件预览；Agent 提示与
  默认提示词改为只读文件工具优先。源码重建前截图发现提示仍只提
  `run_command`，已修正后重新构建资源与三份分包。
- 测试：Python **231 passed**（新增文件工具校验、工作区拒绝、Agent 结果回填与
  出机类别等）；前端 **67 passed / 13 文件**；Ruff 全绿；mypy strict 25 源
  文件。构建 51 modules，JS 335,620 字节 / CSS 40,155 字节，
  `index-CB6W_BjY.js`/`index-Bp7S18zZ.css`。
- 真实动作验证（源码与打包 exe，2026-12-04；`build/verify_win_t018.py`）：
  Windows 本机列目录 3 项、读文件 26 字节且预览一致；真实 WSL2 工作区
  `/tmp/harness-t018-<stamp>` 列目录/读文件/SHA 一致；`.env` →
  `workspace_file_sensitive`，`.git/config` 与 `.git` 列目录 →
  `workspace_path_excluded`，`../outside.txt` →
  `workspace_path_outside_root`；审计 6 条、授权均为 `action_approved`、操作
  list/read、结果 ok/failed、`content_present=false`；`--stop` 释放端口。
  摘要 `build/win-verify-t018-source.json`、`build/win-verify-t018-exe.json`。
- Linux 复验（2026-12-04，WSL Ubuntu 26.04）：one-file 与 `.deb` 解包二进制
  均通过 health/静态资源/bootstrap/`--stop` 及 `windows_local` 文件动作与
  敏感/排除/根外拒绝，审计 5 条且不含正文；`.deb` 解包二进制与 one-file
  同哈希。日志 `build/linux-verify-t018-onefile.log`、
  `build/linux-verify-t018-files.log`、`build/linux-verify-t018-deb.log`、
  `build/linux-verify-t018-debsetup.log`、`build/linux-deb-info-t018.txt`。
- UI 冒烟（2026-12-04，打包 exe，headless Edge CDP，home
  `build/ui-smoke-t018/home`，端口 4279）：动作面板显示“列目录：.”与
  “读文件：notes.txt”、`Local files（Windows 本机）`、目标根、“条目 3 个”、
  “文件内容”与正文 `T-018 local note`；`.env` 失败项显示“该文件属于默认
  拒绝的密钥/凭据类别。”；Agent 面板提示包含 `list_files`/`read_file` 与
  “文件正文前”。1440 与 390×844 截图完成，390 视口 `scrollWidth=390`，
  控制台 0 error。结果 `build/ui-smoke-t018/result.json`、截图
  `file-actions-{1440,full,bottom-1440,390}.png`、`log.txt`（仓库忽略）。
- 分发包复验（2026-12-04）：`dist/Harness.exe` **21,700,265 字节** SHA-256
  `8fcffdbc9e0d370cb0ed283f57f6f8ce205054dd3bac96f5a56cd5551b8baac1`；
  `dist/Harness` **24,095,408 字节** SHA-256
  `bcc2c4dae0ee94afc65d328010296cb39a65a9eb6e228528258d01081a7ab284`
  （同步副本 `dist/Harness-linux-x86_64` 同哈希）；
  `.deb` **23,760,830 字节** SHA-256
  `7a8bbc08dc989c7c0478e7678e9beace438bc3d027cd471525ae74e9fca5ff06`。
  构建日志 `build/win-build-t018.log`、`build/linux-build-t018.log`。
- 未验证/限制：**未对真实 SSH 远端执行文件动作**（需用户逐次授权）；未做
  真实模型往返（避免费用与不确定性，出机类别由单测覆盖）；无写入工具、无
  沙箱；进程树终止与桌面能力仍未实现。
- 状态：`Done`（2026-12-04 用户验收：反馈“没问题，继续吧”）。`AGENTS.md` §6
  基线同步为 **231 / 67**（13 文件，mypy 25 源文件）；代码与文档尚未提交。

### 3.25 T-019 执行边界加固：进程树终止（2026-12-04 实现与验证完成，用户验收）

- 范围（用户 2026-12-04 选择“T-019 扩展到 WSL2”）：Windows 本机使用 Job
  Object，POSIX 本机使用进程组，WSL2 使用固定 Python 包装器 + PGID 文件 +
  独立 kill 脚本；确认终止时记录 `process_tree_terminated`，绑定/查找/终止
  失败分别回退 `direct_child_terminated` 或 `unknown`；SSH 远端仍只终止本机
  `ssh` 客户端，保持 `unknown`。明确**不是沙箱**，不提供网络/文件系统隔离。
- 实现：`src/harness/actions.py` 新增 `_ProcessGuard` 与 WSL 包装器/kill 脚本。
  Windows 在 `Popen` 后立即绑定 Job Object（`KILL_ON_JOB_CLOSE`），取消/超时/
  后台关闭调用 `TerminateJobObject`；POSIX 以 `start_new_session=True` 启动，
  向进程组发送 TERM、2 秒后 KILL 并确认组消失；WSL 子进程 `setsid` 并设置
  `PR_SET_PDEATHSIG`，父进程写 `/tmp/harness-action-<id>.pgid`，停止时由第二个
  `wsl.exe` kill 脚本确认进程组消失并删除 PGID 文件，随后释放本机 `wsl.exe`
  桥接，不重启发行版。新增事件元数据 `process_guard`：
  `windows_job`/`posix_group`/`wsl_group`/`ssh_client`/`direct_child`。
- 前端：动作面板按目标说明停止语义，确认终止时显示“已确认终止该动作的进程树；
  这不是沙箱边界。”，`unknown` 仍提示自行核实；源码重建后修正了仍称“只终止
  直接子进程”的旧文案，并同步测试。
- 测试：Python **233 passed / 1 skipped**（跳过项仅适用于 POSIX 环境），Ruff
  全绿，mypy strict 25 源文件无问题；前端 **68 passed / 13 文件**，构建通过。
  回归日志 `build/t019-regression.log`。新增真实 Windows Job 派生/终止测试、
  POSIX 进程组测试、WSL 包装器/取消测试与 Job 绑定失败回退测试。
- 真实 Windows 本机：派生长时间子进程后取消，父/子 PID 均消失，
  `stop_result=process_tree_terminated`；打包 exe 验证
  `local_child_gone=true`，摘要 `build/win-verify-t019.json`、日志
  `build/win-verify-t019-r2.log`。
- 真实 WSL2（Ubuntu 26.04）：普通命令退出码/输出保持；取消、2 秒超时与后台
  关闭三条路径均为 `process_tree_terminated`，`ps`/`pgrep` 确认目标与派生子
  进程消失，PGID 文件删除；摘要 `build/verify-t019-wsl.json`，脚本
  `build/verify_t019_wsl_app.py`。POSIX 直接终止测试在 WSL `.venv-linux`
  通过，父/子均消失，摘要 `build/verify-t019-posix.json`。
- 分发包复验（2026-12-04，均在本机/ WSL 真实运行）：
  `dist/Harness.exe` **21,707,506 字节** SHA-256
  `b09018212bdd121863d73fcf0e411b060b7787b2bac7a6d744b7f40e4618eb8c`
  ——health/根页面/静态资源/未认证 401/bootstrap、本机进程树取消、WSL 正常
  命令与取消、审计（含 `process_tree_terminated`）与端口释放均通过；
  `dist/Harness` **24,101,688 字节** SHA-256
  `8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`；
  `.deb` **23,767,654 字节** SHA-256
  `78c47e7c1e035aea67f53d9634215d9286c4f43f394459e75c0ed1cdd1190629`。
  one-file 与 `.deb` 解包二进制均通过 health/静态资源/401/bootstrap/`--stop`
  与端口释放，摘要分别见 `build/linux-verify-t019-r2.log`、
  `build/linux-deb-verify-t019.log`；构建日志 `build/win-build-t019-r2.log`、
  `build/linux-build-t019-r2.log`。`dist/Harness-linux-x86_64` 已于 2026-12-04
  文档整理时同步为同一 one-file（24,101,688 字节，同哈希），此前为 T-018 副本。
- UI 冒烟（打包 exe，headless Edge CDP，home `build/ui-smoke-t019/home`，
  端口 4279）：确认提示、“不是沙箱边界”、取消状态、停止详情、工作区目标与
  `process_guard` 均可见；9 项检查全 true，390 视口 `scrollWidth=390`，
  控制台 0 error。结果 `build/ui-smoke-t019/result.json`，截图
  `process-tree-{1440,full,390}.png`，日志 `smoke-r2.log`（仓库忽略）。
- 未验证/限制：**不是沙箱**；Job 绑定发生在 `Popen` 返回后，极短命令可能在
  绑定前派生子进程；自行 `setsid` 脱离进程组的后代不保证捕获；WSL 依赖发行版
  内 `/usr/bin/python3`；正常结束后的后代清理可能终止用户有意留下的后台进程；
  SSH 远端进程树仍无法确认，保持 `unknown`。未执行真实 SSH 目标终止验收。
- 状态：实现与验证完成，2026-12-04 用户验收通过，标记 `Done`。代码与文档已提交
  `b1364d3`。

### 3.26 文档整理与规则收口（2026-12-04，纯文档）

- 范围：整理 README/STATUS/WORKBOARD/CHANGELOG/AGENTS/COLLABORATION 的口径与
  索引，不修改代码、前端或打包配置。
- `AGENTS.md` 升 0.5：新增**红线 9**（代码/前端/打包/随包资源变更后必须当天
  重建并复验三份分发包，纯文档豁免但须在回复中说明）；§2 工作区描述从“规划中”
  改为已评审、分阶段实现并列出未实现项；§6 记录 T-019 验收后基线 **233 passed /
  1 skipped** 与 **68 passed / 13 文件**。
- `docs/COLLABORATION.md` 升 0.2：`dev/main` 旧口径收敛为单人 `main` 小步提交，
  审查清单加入分发包检查。
- README 增加 TDR-020 索引，更新 `dist/Harness-linux-x86_64` 同步状态与测试
  回归口径；CHANGELOG 合并重复的 `Unreleased` 标题，补文档整理与副本同步记录；
  STATUS/WORKBOARD 更新提交号、T-019 包状态与已解决的待决策项；TDR-019 实施
  记录补充副本同步注记。
- 分发包：`dist/Harness-linux-x86_64` 从 T-018 副本同步为 T-019 one-file
  （**24,101,688 字节**，SHA-256
  `8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`，与
  `dist/Harness` 一致）。本轮无代码/前端变更，不触发重建；Windows exe、Linux
  one-file 与 `.deb` 仍是 T-019 构建产物。
- 验证：`git diff --check`（无空白错误）；Markdown 链接脚本按文档相对路径
  核对（无缺失）。未运行 pytest；纯文档改动，测试基线不变。

### 3.27 T-020 D1 有限自治与分类 Token 台账（2026-12-04 实现、真实模型验收与用户验收完成）

- 范围（按 TDR-020 §5 D1 与用户 2026-12-04 十三项拍板）：单次 run 只读授权
  绑定 `list_files`/`read_file`，自动批准并执行后自动继续；`run_command` 仍逐次
  批准与执行；步数上限与 900 秒墙钟（含审批等待）为硬闸，token 为软闸；
  供应商未报告 usage 时记 `usage_unknown`，不估算；撤回即时生效；`local_only`
  拒绝发放授权；只读自动执行仍写入可见 `action.*` 事件与审计，授权来源为
  `grant`；分类 Token 台账作为派生只读投影与 D1 同批实现。
- 后端实现：`agent.py` 增加授权签发/结束/撤回/过期与看门狗、启动恢复使活动
  授权失效、墙钟剩余时间、`revoke_grant`、`_auto_execute`；`actions.py` 增加
  `approve_with_grant` 与动作事件的 `approval_source`/`grant_id`；`llm.py`
  在 `model.requested`/`responded`/`failed` 带 `loop_id`/`step` 以支持归属；
  `ledger.py` 从事件日志配对请求与结果，按项目/任务/模型/工具/数据类别聚合，
  缺失 usage 不估算、未决请求显式列入问题；`app.py` 新增
  `POST /api/runs/{run_id}/agent/grant/revoke` 与 `GET /api/usage`，lifespan
  启动看门狗并在关闭时结束。
- 前端实现：Agent 面板新增本轮只读授权开关与墙钟输入、授权状态/倒计时/撤销
  按钮；Token 台账折叠面板显示汇总、未完整性提示、问题与四张分类表；动作面板
  显示“授权自动”徽标；390 视口单列适配。
- 测试：Python **244 passed / 1 skipped**（新增 11 项：授权自动执行与继续、
  命令保持待批准、撤回、墙钟过期、`local_only` 拒绝、无工作区拒绝、未启用工具
  拒绝、重启使授权失效，以及台账聚合/过滤/401/422）；Ruff 全绿；mypy strict
  **26 源文件**无问题；前端 **75 passed / 14 文件**（新增 UsagePanel 3 项、
  Agent 授权 3 项、动作授权徽标 1 项），`npm run build` 通过（52 modules，
  `index-DqhVeCmY.js` / `index-Cf_-rroc.css`）。
- 分发包复验（2026-12-04，按 D1 源码重建）：
  `dist/Harness.exe` **21,730,585 字节** SHA-256
  `687024a563e6ca8bb54cc2b5ebbfec1d6f003516c2549f30548dda6afbdc632a`；
  `dist/Harness` **24,126,408 字节** SHA-256
  `f455dc61518e28789c101bda80b1498a12a5c1be084769c392a0d91b7fc2ab4b`
  （同步副本 `dist/Harness-linux-x86_64` 同哈希）；
  `.deb` **23,791,252 字节** SHA-256
  `7008fbb82c0acbcc097942c7362b57649aa30eb26ac9c0e2cb5fe3609f2fbaf6`。
  Windows exe 以临时 home 验证 health、根页面与新资源、未认证
  `/api/workspaces` `/api/runs` `/api/usage` 401、bootstrap、空台账 200、
  未知 `data_class` 422、`run_limit=500` 200 与 `--stop` 端口释放，摘要
  `build/win-verify-t020.json`、日志 `build/win-verify-t020.log`；Linux
  one-file 与 `.deb` 解包二进制均通过 `verify.sh` 标准冒烟，日志
  `build/linux-verify-t020-onefile.log`、`build/linux-verify-t020-deb.log`；
  构建日志 `build/linux-build-t020.log`。
- 打包 UI 冒烟（headless Edge CDP，打包 exe，临时 home
  `build/ui-smoke-t020/home`，端口 4279）：启动后注入合成循环与
  `model.requested`/`model.responded` 事件（**未调用真实模型**），页面显示
  “只读授权生效中”、`list_files、read_file`、15 分钟倒计时与撤销按钮；
  Token 台账显示“调用 1”、`1,000` token、`read_file` 与 `code` 分类；通过 UI
  填写撤销说明后显示“只读授权已撤销”、结束原因与“已取消”，事件新增
  `agent.grant_revoked`/`agent.cancelled`，审计新增 `agent.grant_revoked`；
  390 视口 `scrollWidth=390`，控制台 0 error。结果
  `build/ui-smoke-t020/result.json`、截图 `grant-revoked-{1440,390}.png`、
  日志 `smoke.log`、脚本 `build/seed_t020_ui.py`（仓库忽略）。
- 真实模型验收（2026-12-04，打包 exe `dist\Harness.exe`，Qoder 应用内浏览器；
  专用项目 `d1-acceptance` 与工作区“D1 本机验收”，真实 DeepSeek `deepseek-chat`，
  项目策略仅允许该模型与 `prompt/metadata/code/logs`；证据在
  `build/d1-acceptance-evidence/`，仓库忽略）：
  - Run A `575ab67a…`：只读 `list_files`/`read_file` 自动批准执行并自动继续
    （事件 `approval_source=grant`/`grant_id`，动作 `9f54332a…`/`8ce9bd09…`），
    `run_command`（`51549bd3…`）保持 `pending_approval`；UI 撤销后待批准命令立即
    取消、循环 `cancelled`，未执行命令；台账 3 次调用 / **4,632 tokens**，已知 3、
    未知 0、失败 0、未决 0。证据 `agent-final.json`、`actions-final.json`、
    `events-final.json`、`usage-final.json`、截图 `runA-revoked-full.png`。
  - Run B `6908401c…`：墙钟 20 秒且等待人工批准时到期，grant `96d3c768…`
    `expired`，动作 `01c87fe6…` 取消，循环 `cancelled` / `error_type=grant_expired`；
    1,205 tokens。证据 `agent-wallclock.json` 等、截图 `runB-wallclock-full.png`。
  - Run C `6727ecbf…`：`max_steps=2`，第 2 步后 `limit_reached` /
    `error_type=limit_steps`，grant `cee65378…` 以 `limit_steps` 结束；只读动作
    `34eb8ac4…` 成功；2,476 tokens。证据 `agent-steps.json` 等、截图
    `runC-step-limit-full.png`。
  - Run D `01a7286c…`：授权生效时模型提议 `run_command`（`38374785…`）仍需人工
    “批准→执行”两步；批准 `approval_source=manual`、`grant_id` 为空，执行成功
    `exit_code=0`、stdout `D1-MANUAL-OK`、`process_guard=windows_job`；继续循环后
    模型给出最终回答，循环 `completed`（2 步 / 2,643 tokens），grant
    `ec6f7169…` 以 `completed` 结束。证据 `runD-*.json`、截图
    `runD-manual-approval-full.png`。
  - 审计 `data/audit.jsonl` 的 grant 记录只有 `agent.grant_issued`/
    `agent.grant_ended`（含 ID、工具、限额与原因），不含 `sk-`、提示词正文、
    命令 stdout 或运行时 token；台账四张分类表与“未完整性”提示均按真实用量显示。
- 未验证/限制：真实模型验收只覆盖本机 Windows 工作区与 `deepseek-chat`，未覆盖
  WSL2/SSH 目标的自治运行、OpenAI 适配器与断网/供应商错误路径；台账的供应商
  真实 usage 与失败事件仅单测覆盖；撤回时正在运行的 `run_command` 按 TDR-020
  §6.2 仍未定义，只取消待批准/已批准与只读动作；D3–D5（并行、树级预算、
  UI 与任务板）未开始，D2 已于 2026-12-05 验收（见 3.29）；桌面与远端进程树仍不在范围。
- 状态：`Done`（2026-12-04 用户验收：D1 标 Done、TDR-020 转 `Accepted`、
  测试基线切 244 / 75；D2–D5 转 T-021；D2 已于 2026-12-05 验收（3.29）、D3–D5 未开始）。

### 3.28 T-022 本机易用性 v1（2026-12-04 实现；用户复核通过）

- 用户决策（2026-12-04）：**A. 先做路径选择；B. 策略保存允许直接写
  `policies.toml`；C. 新开 T-022/TDR-021；可以重建分发包，然后按序推进
  T-020 D2；T-014 视觉复核放到 T-022 完成后一并复核。**
- 范围：T-022A 原生目录选择（项目根与 `windows_local` 工作区根，自动命名）；
  T-022B 策略可视化编辑（表单生成 TOML、差异预览、原子写入、备份、指纹冲突
  检查、审计）。WSL2/SSH 根与远端目录浏览不在范围；策略 UI 不得绕过确认或
  自动放宽 `local_only`。
- 状态：**T-022A/T-022B 均已实现并完成代理侧验证**（2026-12-04）；
  **2026-12-04 用户完成 T-022 与 T-014 视觉/交互复核并指示继续，T-022 标
  `Done`**；复核未逐项书面说明，代理未复验人工点击路径。
- T-022A 实现：认证 `POST /api/system/pick-directory`（`src/harness/picker.py`）：
  后台启动短命子进程显示系统目录对话框，结果经临时 JSON 回传并校验为存在的
  绝对目录；开发态 `python -m harness --pick-directory`，打包态
  `Harness.exe --pick-directory`（`src/harness/desktop.py` 分发）；忙 409、
  超时 504、不可用 501、失败 500、取消返回空路径，一次仅一个对话框；前端
  项目根与 `windows_local` 工作区根“浏览…”并自动填名，WSL2/SSH 不显示；
  所选路径不写事件/审计。Windows 包补齐 `tk86t.dll`/`tcl86t.dll`/`zlib.dll`。
- T-022A 验证（2026-12-04）：Python **258 passed / 1 skipped**（新增 picker 13 +
  desktop 1）、前端 **80 passed / 15 文件**（新增项目面板 4 与工作区 1）、
  mypy **27 源文件**、Ruff 通过。日志 `build/t022a-regression.log`、
  `build/t022a-frontend-test.log`、`build/t022a-frontend-build.log`、
  `build/t022a-ruff.log`、`build/t022a-mypy.log`。
- T-022A 分发包（三份已重建/复验）：`dist/Harness.exe` **24,720,777 字节**
  SHA-256 `1c76c9f080942403cb5779db60d87cb3e0d1ce347872d0c8c42783d9ca5c58de`；
  `dist/Harness` **24,135,832 字节** SHA-256
  `08d7709729e6c8cd874844abd6b868cccb10f3ed71812f7b9098fe608ae5a2f8`
  （`dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,802,334 字节**
  SHA-256 `4dc3ee814fa4f7fb98059e05d69c4f3ceae221aaf337713b0119763d77c5b777`。
  三份包验证 health、新资源 `index-ybol4uqO.js`/`index-CW5LsCU4.css`、
  未认证 401（含 picker）、bootstrap 与 `--stop`；日志
  `build/win-build-t022.log`、`build/win-verify-t022.{log,json}`、
  `build/linux-build-t022.log`、`build/linux-verify-t022-{onefile,deb}.log`。
- T-022A UI 冒烟（打包 exe + headless Edge CDP）：
  `build/ui-smoke-t022/result.json` 显示 `picker_fill=true`、
  `picker_autoname=true`，390 视口无横向溢出、控制台 0 error；截图
  `picker-1440.png`、`picker-390.png`。选择接口被 stub。
- T-022B 实现：认证 `POST /api/policies/preview` 与 `POST /api/policies`
  （`src/harness/policy_edit.py`）：表单生成规范化 TOML 与统一 diff；保存前
  必须预览，表单变更使预览失效；未知字段/重复项/非法日期 422；现有文件存在
  校验问题时拒绝预览/保存 409（不覆盖未知内容）；12 位 SHA-256 指纹乐观并发
  （不一致 409）；旧文件备份 `policies.toml.<UTC>.bak`；临时文件 + `fsync` +
  `os.replace` 原子写入；`policy.updated` 审计（`source=ui`、前后指纹、备份名），
  审计失败回滚；手工编辑仍合法，`CloudEgressGate` 每次读取文件即时生效。
- T-022B 验证（2026-12-04）：Python **270 passed / 1 skipped**（新增 12 项）、
  前端 **83 passed / 15 文件**（策略面板 2→5）、mypy **28 源文件**、Ruff 通过。
  日志 `build/t022b-regression.log`、`build/t022b-frontend-test.log`、
  `build/t022b-frontend-build.log`、`build/t022b-ruff.log`、
  `build/t022b-mypy.log`。
- T-022B 分发包（三份已重建/复验）：`dist/Harness.exe` **24,732,666 字节**
  SHA-256 `3d082e96b574631c937eeacc5fcf40f96ebc6278abe9c7e49ed4ac3e278e245f`；
  `dist/Harness` **24,147,608 字节** SHA-256
  `29504c776e69598248e43c6b97408693ae06396f38b535d732851b97a25e8303`
  （`dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,812,004 字节**
  SHA-256 `85089778c1ddbcf8fe6c7a9348a73396d28b7bb39f945573841237cf25abbf98`。
  三份包验证 health、新资源 `index-CmEeFJ-4.js`/`index-2RN4rOuD.css`、
  未认证 401、bootstrap 与 `--stop`；Linux one-file 与 `.deb` 解包二进制通过
  标准 `verify.sh`（端口 38623 / 38717 均释放），`.deb` 内二进制与 one-file
  同哈希。日志 `build/win-build-t022b.log`、`build/win-verify-t022b.{log,json}`、
  `build/linux-build-t022b.log`、`build/linux-verify-t022b-{onefile,deb}.log`、
  `build/linux-deb-info-t022b.txt`。
- T-022B UI 冒烟（打包 exe + headless Edge CDP）：
  `build/ui-smoke-t022b/result.json` 显示 `policy_preview`/`policy_save`/
  `policy_list` 均 true，保存提示“已保存（首次创建策略文件）”，策略文件含
  `[projects."smoke-policy"]` 与 `mode = "local_only"`，首次创建无备份；
  审计恰 1 条 `policy.updated`（`project=smoke-policy`、`source=ui`、
  `backup=null`）；1440 与 390 截图完成，390 视口 `scrollWidth=390`，
  控制台 0 error；`--stop` 返回 0。截图 `policy-1440.png`、`policy-390.png`。
- **限制**：Windows 打包版只验证了对话框子进程可启动且不提前写错误结果
  （`build/ui-smoke-t022/picker-child.json`，存活 6 秒后由 Harness 终止），
  **未由代理复验人工点击选择或取消**；Linux zenity 分支未在真实桌面验证；
  T-022B 自动冒烟仅覆盖新建 `local_only` 项目，编辑已有项目/备份/409 由单测
  覆盖；**用户已于 2026-12-04 完成视觉复核**，但未逐项留下点击/失败路径证据。
- **验收（2026-12-04）**：用户反馈“复核完了，继续推进”；T-022 与 T-014 标
  `Done`，TDR-014 转 `Accepted`，`AGENTS.md` 基线切 270 / 83 / 28。

### 3.29 T-021 D2 单子代理与委派台账（2026-12-04 实现；2026-12-05 用户验收）

- 范围：TDR-020 §5 D2；**只做台账事件契约 + 单子代理串行**，不做并行、
  树级预算执行、子代理树 UI 或任务板（D3–D5）。
- 实现：
  - 新增 `src/harness/delegation.py`：`DelegationStore`（SQLite `delegations`
    索引）与 `DelegationRuntime`（创建、投影、看门狗、重启恢复）。
  - 委派由**用户显式 API 发起**：`POST /api/runs/{parent_run_id}/delegations`；
    查询 `GET /api/runs/{parent_run_id}/delegations` 与
    `GET /api/delegations/{id}`。D2 不新增模型工具，不改变现有三工具白名单
    （TDR-020 §2.1 第 4 条）。
  - 子代理是一等 run：继承父任务 `project`/`workspace_id`，`metadata` 携带
    `parent_run_id`、`delegation_id`、`delegation_role=subagent`、
    `delegation_member_seq=1`；可通过现有 `GET /api/runs/{child_run_id}`、
    `?run=` 与 `/agent` 按 ID 接回。
  - 串行约束：同一父任务同时最多 1 个活动委派、每个委派恒 1 个成员；深度 1，
    子代理再委派返回 422；父任务须 `running` 且已登记项目。
  - 事件：父任务 JSONL 写 `delegation.started`、`delegation.member_started`、
    `delegation.member_ended`、`delegation.ended`；后台重启对残留活动委派写
    `delegation.member_ended(outcome=interrupted)` 与显式
    `delegation.interrupted(reason=backend_restart)`，子循环置 `interrupted`
    并取消待批准动作，不重放。
  - 台账字段：`id`、父/子 run、名称、阶段（`null` 与空串保持区分）、预算
    （记录 12 步 / 900 秒，**D3 才执行**）、成员 seq/label/child_run/loop/
    grant、outcome、tokens、usage_unknown、duration_ms、failure_position；
    事件 payload 与记忆索引均携带预留协作字段 `task_id`、`owner`、
    `depends_on`、`ready`，v1 恒空。
  - 数据出机：子代理每次模型调用仍走 `CloudEgressGate`；委派授权绑定子 run
    的单次 grant；台账事件与审计不写提示词、模型回复、argv 或密钥。
- 验证（2026-12-04，代理侧）：
  - 新增 `tests/test_delegation.py` 7 项：四事件齐全与子 run 可接回、串行拒绝、
    深度 1 拒绝、启动失败台账、`local_only` 子循环失败落账、后台重启显式
    `delegation.interrupted`、未认证 401；含预留字段恒空与父事件无提示词/
    回复/密钥断言。
  - 全量回归 **277 passed / 1 skipped**（新增 7）；Ruff 全绿；mypy strict
    **29 源文件**；前端未改动（仍 83 / 15）。
  - **限制**：D2 未用真实模型发起委派；子 run 的 `run.status` 仍由用户/
    后续阶段管理，不随委派自动完成；预算只在台账记录，D3 才硬闸；无 UI 入口
    （D4）；重启后父/子 run 按 T-006 语义标 `interrupted`，用户需显式重新
    启动 run 才能继续。
- 证据：`build/t021d2-regression.log`、`build/t021d2-mypy.log`、
  `build/t021d2-ruff.log`。三份分发包 2026-12-04 重建并冒烟：
  `dist/Harness.exe` 24,749,080 字节 SHA-256 `d987fd78…`；`dist/Harness` /
  `dist/Harness-linux-x86_64` 24,167,152 字节 SHA-256 `f63c6ddc…`；`.deb`
  23,833,136 字节 SHA-256 `163d93ec…`。Windows exe 验 health、静态资源、
  未认证 401（含委派 GET/POST）、认证后缺失父任务/委派 404、空台账、
  bootstrap 与 `--stop` 端口释放；Linux one-file 与 `.deb` 解包二进制通过
  `verify.sh`，`.deb` 内二进制与 one-file 同哈希。日志
  `build/win-build-t021d2.log`、`build/win-verify-t021d2.{log,json}`、
  `build/linux-build-t021d2.log`、`build/linux-verify-t021d2-{onefile,deb}.log`。
  未做委派 UI 冒烟与真实模型委派；详细哈希见 STATUS §2。
- 验收（2026-12-05）：用户反馈“T-021 D2验收无误”，D2 标 `Done`，测试
  基线切 **277 passed / 1 skipped、前端 83 / 15、mypy 29 源文件**。

## 4. 已确认与待用户决策

已确认（2026-11-29）：端口保持 `4276–4279`；仓库使用 `main`；TDR-003 方案 C
（OS 凭证库抽象，允许 CI 临时环境变量与多 profile）；GUI 开发纪律采用 B 方案；
T-000/T-001/T-002/T-003/T-004/T-005/T-009 验收通过；T-005 记录由用户提交为
`378d120`；TDR-004 随 T-004 一并接受，TDR-005 随 T-003 一并接受。验收用真实
DeepSeek key 经用户确认保留（Windows Credential Manager，`Harness-dev`）。

T-006 已由用户验收关闭（记录提交 `8a8a711`）。T-010 本机动作运行时 v0 已由用户
验收并提交为 `6922979`；TDR-010 转为 `Accepted`。T-011 Agent 循环 v0 已实现并
完成自动化、真实 API 与应用内浏览器验收，2026-12-02 用户复核无问题，TDR-011
转为 `Accepted`；实现已提交为 `b7c604e`。T-012 验收 B 已于 2026-12-02 通过用户
验收，状态 `Done`；该任务无产品代码改动，验收记录已提交为 `b063747`，
Done 状态与基线更新已提交为 `982ced8`。
`AGENTS.md` §6 测试基线已按用户 2026-12-02 批准更新为 **137 passed**
（前端 28 passed，mypy 21 源文件）；T-013 新增 Linux 通知测试后当前实际
**142 passed**，已随 T-013 用户验收成为新基线。T-015C 完成后基线再次按用户
批准更新为 **176 / 51**（mypy 23 源文件）。
2026-12-02 用户确定后续顺序：先 T-008 Windows 启动器打包，再 Ubuntu 验证，
最后 T-007 Bifrost stdio MCP。T-008 已由用户验收通过（`281a003`）；TDR-008
转 `Accepted`。用户指示进入 **Ubuntu 26.04 分发构建**（本机双系统），T-013
已由用户整体验收（反馈“Ubuntu测试非常良好”），TDR-013 转 `Accepted`。
验收后用户指示调整 UI，并提供了 DSH Web UI 源码参考包；T-014 已实现，
等待用户视觉与交互复核。

2026-12-02 用户拍板 **Workspace v1** 四项边界：项目与工作区为一对多；工作区
主配置放 Harness 本机目录、仓库文件可选且密钥永不入仓；SSH 首版使用系统
OpenSSH + SFTP；远程工作区按数据出机逐次授权并审计。TDR-016
（`docs/decisions/TDR-016-workspace-model.md`）已于 2026-12-04 由用户审阅后
转 `Accepted`；T-016B1 登记/只读探测已验收（3.20，`55925a8`），T-016B2 工作区
执行与 WSL2 显式执行已验收（3.21，待提交）；T-016C SSH 只读在真实实验室
主机完成探测/列表/读取，单测与三份分发包复验完成（3.22），主机密钥不匹配
（临时 known_hosts 模拟）与代理断线失败关闭、真实成功路径 1440/390 UI
冒烟通过，2026-12-04 用户验收，状态 `Done`。T-016D SSH 显式命令执行已实现
并通过本机/三份分发包失败关闭验证，2026-12-04 用户验收，状态 `Done`；
`AGENTS.md` §6 基线同步为 **222 / 66（13 文件，mypy 25）**。真实远程执行
仍未授权，需逐次确认，见 3.23。

2026-12-04 用户验收 T-017 元数据检索 v1（反馈“没什么问题”），状态 `Done`；
`AGENTS.md` §6 基线更新为 **189 / 55（11 文件，mypy 24）**。完整分层记忆
（偏好、项目事实、经验晋升）仍未实现；v2 的内容检索、向量化与保留策略待
用户决策。

2026-12-04 用户确认 T-018 范围为“模型工具＋三端”与“按名拒绝＋排除目录”；
只读 `list_files`/`read_file` v0 已实现并通过三份分包与 UI 冒烟，同日用户
验收（反馈“没问题，继续吧”），状态 `Done`，见 3.24；`AGENTS.md` §6 基线
同步为 **231 / 67（13 文件，mypy 25）**。写入工具仍不在范围内。

2026-12-04 用户选择“T-019 扩展到 WSL2”。Windows Job Object、POSIX 进程组与
WSL2 进程组终止已实现，真实 Windows/WSL2/POSIX、三份分发包与 UI 冒烟通过，
Python **233 passed / 1 skipped**、前端 **68 passed / 13 文件**（mypy 25 源
文件），见 3.25；2026-12-04 用户验收，状态 `Done`。SSH 远端保持
`unknown`，不宣称沙箱。

2026-12-05 用户验收 T-021 D2（反馈“T-021 D2验收无误”），D2 标 `Done`，
基线切 **277 / 83 / 29**。同日拍板当前开发顺序：**T-015C 真实远端 push/PR
（已完成，待用户验收）→ T-016 剩余事项（决断先讨论）→ T-018 写入（决断先讨论）
→ T-021 D3**；以下保留顺序但暂不启动：**T-021 D4 → T-021 D5 → T-017 v2 →
T-007**。

2026-12-05 00:17 T-015C 真实远端写首次尝试（内置浏览器）：克隆、一次性分支
与提交已完成；UI 推送报“无法连接”，远端未产生新分支或 PR。随后核对隧道可用
（未认证 `/api/v1/version` 返回 403，带令牌仓库详情返回 200）；同一令牌查询
仓库返回账号级 `admin/push/pull=true`，仓库非镜像/非归档，分支保护仅 `main`；
隔离环境 `git push --dry-run` 复现同一推送被 Gitea 以
`remote: Forbidden` / `error: 403` 拒绝，因此最可能为 `gitea:lab` PAT 缺少
写作用域，而非隧道不可达。证据：`build/t015c-token-check.log`、
`build/t015c-push-dryrun.log`、`build/live-t015c-20261205/home/data/audit.jsonl`。
另发现 UI 把该 403 误报为“无法连接”，原因是 `_failure` 先匹配
`unable to access`；已记录为待修缺陷，待 T-015C 完成后修复并重建三包。

2026-12-05 00:25 用户更新 `gitea:lab` 令牌后重试：审计记录
`credential.rotate`（指纹 `e242509c1df9`），随后 push 成功并返回
`[new branch]`；远端分支 `feature/t015c-live-20261205` 指向
`42aee2312d0164d4d147bebb9a8eff6b2f2ba232`。UI 显示“已推送分支…”，PR 表单
启用；填写标题“test: T-015C live push and PR acceptance”后创建 **PR #2**
（`open`，base `main`，head 同分支，`mergeable=true`）。未合并、未批准、未删除
分支。审计含 `gitea.push` 与 `gitea.pull_request` 的 attempt/ok，未出现令牌。
证据：`build/t015c-push-success.png`、`build/t015c-pr-success.png`、
`build/t015c-live-verify.log`、`build/live-t015c-20261205/home/data/audit.jsonl`。
T-015C 真实远端写完成，待用户验收。

### 4.1 2026-12-04 用户拍板：DSH 借鉴范围与子代理方向

用户在对照交接书与 DSH 参考包做差距评审后确认以下范围（本节为决策记录，
不是能力声明；下列功能除已实现者外一律**未实现**）：

1. **滚动几何暂不需要**。当前事件时间线无流式、无历史分页、无折叠动画，
   不引入 DSH 的 1130 行像素状态机。将来做对话流时只借最小四件（稳定 key +
   每行独立订阅、`order` + 按 key 读节点、尾部跟随阈值、历史前插 anchor
   补偿）。已写入 [TDR-014](decisions/TDR-014-workbench-ui.md) §2.3。
2. **子代理树 / agent team 后面要引入**。确认为后续方向，尚未实现，不得宣称
   可用。骨架 TDR 已起草（见第 6 条与
   [TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md)，`Accepted`；
   D1 已验收、D2 已于 2026-12-05 验收、D3–D5 未实现），须定义：委派授权粒度（父任务一次性范围授权还是逐次审批）、树级 token 预算
   与停止条件、按工作区的记忆/经验隔离、会话树终止。前置依赖：T-019 进程树终止
   （当前只覆盖单棵树，SSH 远端仍 `unknown`）、分层记忆（当前只有 T-017 元数据
   检索）、分类 Token 台账。委派授权**必须复用 `CloudEgressGate`**：委派授权
   不等于云模型授权，两道门都要过（红线 4）。
3. **不做**：插件市场、定时任务、语音输入、消息点赞/点踩、产品遥测、账户计费。
   已写入 TDR-014 §2.3；与 TDR-016 §2.9 非目标中的“插件市场、云同步”一致。
4. **分类 Token 台账保留为需求**（账户计费不做，但台账要做）。目标是在本机
   按项目/任务/模型/工具与数据类别统计 token 与耗时，把失败、重试与上下文
   压缩后的返工计入，支撑交接书 §4“完成一次通过验证的任务共消耗多少 Token”
   的方案对比；不含余额、价格、云账户或上报。当前只有单次调用 usage 与
   Agent 循环计数，无跨 run 聚合。**尚未实现、尚未立项**，分类维度、存储与
   保留策略待立项 TDR 定义；立项顺序已定为**与 T-020 D1 同批**（见第 6 条）。
5. **采纳工作流台账层作为子代理立项的第一层**（用户 2026-12-04 回复“那还是
   子代理 + phase 台账好，配合 subagent 和 agent team（多 Agent 协作）肯定
   大有前景”）。即：引入子代理时先做持久台账（事件契约 + 中断推断 + 成员
   导航），再做子代理树 UI，最后做 agent team 任务板；**不做用户可编排的
   DAG/条件分支/定时流水线**，固定流程的确定性复跑走脚本产物（交接书 §2
   已定路径）。多 Agent 协作确认为产品方向，仍未实现、未立项。
6. **核心分歧已拍板（2026-12-04，起草 TDR 过程中；含同日追加九条）**，写入
   [TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md) §2.1（该 TDR
   仍为 `Draft`，未批准、无实现）：
   - **授权粒度＝混合**：授权范围内 `list_files`/`read_file` 自动执行，
     `run_command` 与任何写入仍逐次审批（必填说明）。
   - **合并有限自治（T-020）与子代理委派（T-021）为一份 TDR**，统一授权范围、
     预算与停止实现；先在单循环上验证机制，再扩展到子代理，避免两套实现与
     二次迁移。分阶段 D1 有限自治 → D2 台账 + 单子代理 → D3 并行与树级预算 →
     D4 子代理树 UI → D5 agent team 任务板；**D1 前置为 T-019 验收**。
   - **子代理是一等 run**：有自己的 `run_id`、事件日志、产物、检查点与检索
     文档，携带 `parent_run_id` 与 `delegation_id`，可按任务 ID 接回。
   - **v1 沿用现有三工具**（`run_command`/`list_files`/`read_file`），不扩大
     白名单；文件写入工具另立 TDR（默认新修订、不覆盖、diff 预览、逐次确认）。
   - **授权绑定单次 run / 委派，结束即失效**（同日追加拍板）：不做项目级常驻
     授权，跨天续跑必须重新授权，后台重启后残留 grant 作废。
   - **预算硬闸＝步数 + 墙钟时长，token 只作软闸**（同日追加拍板）：停止判定
     不依赖供应商 usage，缺失时显式记 `usage_unknown`、不得按 0 计；**v1 递归
     深度 1（不允许孙代理）、并发 2**，达上限拒绝新启动并留证。
   - **硬闸默认值＝树级累计 12 步、墙钟 900 秒**（同日追加拍板）：12＝2 × 单
     循环默认 6，与并发 2 对齐；步数按所有子代理累计，墙钟自委派开始起算。
     现有单循环 `max_steps` 默认 6（1–12）与单动作 `timeout_seconds` 默认 300
     （1–3600）不变。
   - **墙钟计入排队与等待人工审批时间**（同日追加拍板）：连续计时、不暂停、
     不分段；人离开超过 900 秒委派即被硬闸停止，grant 失效后须重新授权续跑。
     UI 须显示剩余步数与剩余墙钟。
   - **`usage_unknown` 不按字符估算 token**（同日追加拍板）：只显式标记，
     token 累计与分类台账须标明可能不完整，不得当作准确总量。
   - **写显式 `delegation.interrupted`**（同日追加拍板）：后台启动恢复时显式
     留证，DSH 式推断只作台账投影兜底。
   - **预留 agent team 协作字段**（同日追加拍板）：台账与索引预留 `task_id`/
     `owner`/`depends_on`/`ready`，**v1 只预留不启用**（恒空），D5 任务板才写入
     与解释；做法参照 T-017 预留 `workspace_id`。
   - **只读自动执行每次仍写可见事件、撤回即时生效**（同日追加拍板）：沿用
     `action.*` 序列并标明批准来源为 grant，UI 逐条可见；撤回后立即不再启动新
     自动动作，运行中的只读动作按停止语义终止留证，待批准动作作废。
   - **编号与立项顺序确认**（同日追加拍板）：TDR-020 覆盖 T-020 有限自治与
     T-021 子代理台账；**分类 Token 台账与 D1 同批** → D2 台账 + 单子代理 →
     D3 并行与树级预算 → D4 子代理树 UI → D5 agent team 任务板；分层记忆建议
     先行，D1 前置为 T-019 验收。

代理论证（2026-12-04 提出，结论已由用户同日采纳）：DSH 的
`ui-workflow-run` 不是用户可编排的 DAG/流水线编辑器，而是“一次工具调用派生
多个子代理会话”的**持久台账层**——把 `tool-workflow/run-start | agent-start |
agent-end | run-end` 四类事件折叠成一个稳定 key 节点，成员带
`seq/label/childId/status` 并按 `phase` 分组，无 run-end 且所属 Turn 以
interrupted/forked 关闭时推断为“已中断”
（`dsh-web-ui-reference/source/packages/client/ui-workflow-run/src/client/workflow-definition.ts:89`、
`:157`）。因此台账层（`ui-workflow-run`）、导航层（`ui-subagent`）与协作层
（`ui-agent-team`，任务含 owner 与 `ready` 依赖就绪）是同一子系统的三层。
结论建议：若引入子代理，DSH 语义的台账层是红线 3（禁止静默丢弃）与交接书 §4
（失败位置可追溯、中断后核实外部状态）的必要条件，应作为子代理立项的第一层；
而用户可编排的 DAG/条件分支/定时触发不建议做，可复跑实验继续走
`run_command` + 脚本 + 检查点 + 续跑摘要。注意参考包只含 client 半边，host 引擎
`dsh-tool-workflow`/`dsh-workflow`/`dsh-agent-team` 不在副本内，调度与递归实现
**未验证**，需查上游 MIT 仓库。

代理建议（2026-12-04 提出，**预留字段部分已由用户同日采纳**，见第 6 条）：
agent team 任务板的核心不是并行，而是
**分工与依赖**——DSH 任务带 `ownerId/ownerName` 与 `ready`（依赖未就绪即阻塞，
见 `dsh-web-ui-reference/source/packages/client/ui-agent-team/src/client/TeamBoard.tsx:46`、
`:47`）。因此台账层的事件契约在立项时就应预留任务/负责人/依赖字段（参照
T-017 预留 `workspace_id` 的做法），否则做到协作层时要迁移已有台账与索引。
同时并行会放大审批与残留：委派授权必须复用 `CloudEgressGate`，取消必须能
终止整棵会话树（T-019 目前只覆盖单棵进程树，SSH 远端仍 `unknown`）。

待用户决定或授权的还有：

1. 正式名称与许可证。
2. 是否清理交接书与已提交历史中的本机路径（改写历史需单独授权）。
3. ~~是否收敛 `docs/COLLABORATION.md` 的 `dev/main` 旧条款。~~ 已于 2026-12-04
   文档整理中收敛（COLLABORATION 0.2），无需再决策。
4. T-014 的视觉方向与信息架构已由用户复核；T-015A/B 已由用户验收，T-015C
   代码工作区已用于真实 push/PR，待用户验收。
5. ~~T-015C 真实远端 push 与 PR 创建需用户逐次授权。~~ 已于 2026-12-05 使用
   一次性功能分支 `feature/t015c-live-20261205`、提交 `42aee23` 与更新后的
   `gitea:lab` 令牌完成真实 push 与 PR #2（open）；未直推受保护 `main`、
   force push、自动合并或自我批准，未删除分支。
6. T-013 通过的构建产物是否纳入后续发布与是否确定许可证（开源前必须决定）。
7. TDR-020 §6.2 剩余 3 项未决事项：深度/并发/步数/墙钟是否按项目配置（默认
   1/2/12/900 已定）、撤回时正在执行的 `run_command` 是否一并终止与是否必填
   说明、任务列表父子层级呈现。编号（TDR-020 覆盖 T-020/T-021）与立项顺序
   （分类 Token 台账与 D1 同批）已于同日拍板，见第 6 条与 TDR-020 §6.1。

## 5. 下一步建议

- T-018 只读文件工具 v0 已实现并通过用户验收（2026-12-04），状态 `Done`。
  T-019 执行边界加固已按“扩展到 WSL2”实现并通过真实 Windows/WSL2/POSIX、
  三份分包与 UI 冒烟，2026-12-04 用户验收，状态 `Done`（见 3.25）。用户同日
  确认继续推进，T-020 D1（有限自治 + 分类 Token 台账）进入实现；写入工具
  仍须新 TDR（默认新修订、不覆盖、diff 预览、逐次确认）。
- T-016C SSH 只读已于 2026-12-04 由用户验收并转 `Done`；实现 `aa886f9`、
  证据文档 `7f8de29`。T-016D SSH 显式命令执行已实现：复用管理员审批与
  target 路由，仅显式 argv，禁止交互 shell、自动重连与远端写入；本机与三份
  分发包失败关闭、预检审计与停止语义已通过，真实远程成功/超时/取消需用户
  逐次授权后执行并补证据。代码再变需再次重建三份包。
- T-015C 已实现并通过本机 UI 冒烟；2026-12-05 在内置浏览器完成真实远端
  push 与 PR 创建（PR #2 open），待用户验收。代理不代替用户确认远程写。
- T-014 UI 刷新已由用户完成视觉/交互复核；T-015C 代码工作区的真实写路径已
  通过，仍需用户验收。
- 旧顺序“Gitea 完成后立即 T-007”已由 5.1 重新论证取代：T-007 保持 Deferred，
  优先补齐工作记忆/检索、只读文件工具与执行硬化；Bifrost 工程可用时再由用户
  决定是否插入。
- 仍未逐项复验：原生 Ubuntu 的安装/卸载、桌面菜单、zenity、Secret Service
  细节；T-007 stdio MCP、OpenAI 真实调用与工具调用、流式、文件读写工具、
  跨项目记忆。
- T-011 明确不做自动继续或自动执行；未来若需要，必须新立 TDR 定义权限、审计与
  停止条件。

### 5.1 2026-12-02 重新论证（已拍板边界与建议顺序）

依据 `STATUS.md` 当前能力与 T-015C 进展，剩余工作不再简单沿用“T-015C 后立即
T-007”的旧顺序，理由如下：

1. 产品成功标准是“隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本
   和验证结果，并从合适的位置继续”。当前 run、事件、产物、检查点与模型元数据
   已可追溯，但没有跨 run 检索、项目时间线或可复用的续跑摘要；这是最大能力
   缺口，且不依赖 Bifrost 或新模型。
2. 当前项目模型同时承担研究容器、本机路径与执行位置；文件读写、插件/MCP、
   远程执行都会继续把 Windows 本机写死。工作区模型必须先于这些能力扩展，
   否则后续需要迁移 run、记忆与审批记录。
3. 当前模型只能通过 `run_command` 提议命令；文件读取/写入没有一等工具，审批
   粒度与审计不足。应先做只读文件工具，再考虑带“不覆盖、diff 预览、逐次确认”
   的写入工具。
4. 当前没有沙箱；超时/取消只终止直接子进程。在自动继续或增加工具前，至少应补
   进程树终止、资源/输出边界与失败位置记录；完整网络隔离需另立 TDR，不能把
   “有审批”误称为“已隔离”。
5. Bifrost stdio MCP 是特定适配器，依赖外部工程与配置；它不阻塞主线，继续
   Deferred。
6. 正式名称、许可证、签名安装器与更新通道属于发布决策，适合功能稳定后由用户
   单独拍板，不应挤占当前核心能力。

2026-12-02 已拍板：项目与工作区一对多；工作区主配置放 Harness 本机目录、
仓库文件可选且密钥永不入仓；SSH 首版使用系统 OpenSSH + SFTP；远程工作区按
数据出机逐次授权并审计。详见
[TDR-016](decisions/TDR-016-workspace-model.md)。

2026-12-04 用户拍板 T-017 v1 只做元数据检索（本机 FTS5、无向量/云嵌入）并
预留 `workspace_id`；同日实现完成、通过本机 API/UI 冒烟并由用户验收，状态
`Done`，见 3.19；决策补记为
[TDR-017](decisions/TDR-017-memory-retrieval.md)。T-016A 已冻结 TDR-016；
T-016B1（登记/探测/状态/UI 与 `run.workspace_id`）已于 2026-12-04 实现并
完成本地/真实 WSL2/UI/三份分包证据，经用户验收，状态 `Done`（`55925a8`），
见 3.20。T-016B2
（`run_command` target 路由与 WSL2 显式执行）同日实现并完成真实 WSL2/
Windows/UI/三份分包证据，状态 `Review`，见 3.21；文件读写、进程树、桌面
与 SSH 尚未实现，内容检索、向量化与保留策略留待 T-017 v2 再决策。

建议顺序：

| 顺序 | 候选 | 价值 | 主要风险 / 依赖 |
|---|---|---|---|
| P0 | 收口 T-015C 真实 push/PR（2026-12-05 已完成，待用户验收）；确认三份已重建分发包 | 关闭当前未验收循环 | 远端写必须用户逐次确认；一次性功能分支；PR #2 open，不合并/删除 |
| P0.5 | T-016A 评审 TDR-016；冻结工作区 schema、错误码与审计字段（**已完成，2026-12-04 用户审阅后转 `Accepted`**） | 避免记忆/执行返工 | 只设计，不实现；用户评审 |
| P1 | T-017 工作记忆与检索 v1：SQLite FTS5 索引 run 标题/事件摘要/产物名、项目时间线、确定性“续跑摘要”；可选模型摘要必须走出机策略与显式操作（**已完成，2026-12-04 用户验收；仅元数据**） | 直接服务“找到昨天并继续” | 先只索引元数据；内容检索、向量化与保留策略需用户决定；记录预留 `workspace_id` |
| P1.5 | T-016B Workspace v1：B1 登记/探测/状态/UI 已验收（2026-12-04，`55925a8`）；B2 target 路由与 WSL2 显式执行已验收（2026-12-04，待提交）；B3 SSH 只读已完成真实实验室探测/列表/读取与三份分发包复验，2026-12-04 用户验收（3.22）；T-016D SSH 显式执行已实现并通过失败关闭/三份分包复验，2026-12-04 用户验收（真实远程仍未授权，3.23） | 为文件、远程执行、MCP/桌面上统一边界 | 路径映射、进程残留、SSH 主机密钥与数据出机；不宣称沙箱 |
| P2 | T-018 文件工具 v0：只读 `list_files`/`read_file` 已实现并通过用户验收（2026-12-04；三端范围、按名拒绝＋排除目录）；写入工具待用户决策与新 TDR | 比 shell 更细的审批与审计；支撑研究文件操作 | 写入工具风险高；需与 T-019 顺序配合 |
| P3 | T-019 执行边界加固：Windows Job Object / POSIX 进程组 / WSL2 进程组终止已实现，真实三端验证、三份分包与 UI 冒烟完成，2026-12-04 用户验收 `Done`（3.25）；SSH 远端仍 `unknown`，明确标注“非沙箱” | 降低失控进程与残留风险 | 已实现；Job 竞态、`setsid` 逃逸与网络隔离仍不在范围 |
| P4 | T-020 有限自治 + T-021 子代理与工作流台账：混合授权（只读自动、命令/写入逐次审批）、统一预算与停止、台账事件契约、子代理一等 run、子代理树 UI → agent team 任务板（**D1 已实现并由用户 2026-12-04 验收（T-020 Done）；D2（T-021）已实现待验收，D3–D5 未开始**） | 减少重复点击；可分工、可并行、可追溯 | T-019 已验收；分类 Token 台账已随 D1 实现（3.27）、分层记忆建议先行；见 [TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md) 与 §4.1 |
| P5 | T-007 Bifrost stdio MCP 桥接 | 接入既有 Bifrost 能力 | 依赖外部工程；优先级由用户决定 |
| 并行 | 发布准备：名称、许可证、签名安装器、更新通道、原生 Ubuntu 安装/卸载复验 | 可分发 | 需用户决策；不阻塞 P1–P3 |

待用户决定：

1. T-017 v2 是否扩展项目文件内容检索与向量化、如何设定保留与经验晋升策略？
   v1 已按“只检索元数据 + 本机 FTS5”拍板实现（2026-12-04），内容与云嵌入未做。
2. T-018 只读 v0 已按“模型工具＋三端、按名拒绝＋排除目录”实现并验收
   （2026-12-04）。是否继续做写入工具；若允许，审批粒度是“每个文件”还是
   “每个 diff”？
3. T-019 已按“扩展到 WSL2”实现并通过真实 Windows/WSL2/POSIX、三份分包与
   UI 冒烟（2026-12-04），同日用户验收；SSH 远端仍只报告 `unknown`，不是沙箱。
   资源硬限制与网络隔离是否另立 TDR，待用户决定。
4. TDR-016 §5 的未决项（注册表 schema 已于 2026-12-04 冻结）：仓库内可选
   配置的优先级、SSH 私钥/agent 行为、WSL 文件读写实现、远程授权粒度、
   工作区是否可绑定多个项目、是否提供远端 helper。
5. 正式名称、许可证与发布时机；是否在 P1–P3 完成前保持 `0.0.1` 与未签名产物。

### 5.2 能力缺口清单（提醒：勿因当前任务而遗忘）

2026-12-04 对照[交接书](../Harness项目搭建交接书.md)与 DSH 参考包做的差距评审
结论。本节是**提醒清单**，不是任务登记，也不是能力声明；除已注明者外全部
**未实现**。认领新任务前先读这里，避免长期只推进工作区/执行边界，而遗忘产品
成功标准（“隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本和验证
结果，并从合适的位置继续”）所需的能力。

**A. 交接书硬要求、目前完全缺失**

| 缺口 | 交接书依据 | 当前状态 |
|---|---|---|
| 分层记忆：偏好 / 项目事实 / 经验（带适用条件、版本、证据、复验晋升、可编辑撤回） | §3 Hermes 继承 | T-017 只有元数据 FTS5，无偏好/项目事实/经验晋升 |
| “完成一次通过验证的任务共消耗多少 Token”的方案对比 | §4 验收指标 | T-020 D1 已实现派生只读**分类 Token 台账**（按项目/任务/模型/工具/数据类别，缺失 usage 不估算），见 3.27，2026-12-04 真实模型验收运行已核对真实供应商 usage；仅覆盖本机事件日志，无成本/价格换算 |
| 中断后先核实外部状态（探活进程、校验产物、硬件动作不重做） | §4 | 人工声明，不探活、不校验产物哈希 |
| 大型代码工程能力：符号定义/引用、受影响目标定位、跑相关测试、审阅 diff | §3、§4 | 只有只读文件工具 + git diff，无代码索引 |
| 文件写入工具（默认新修订、不覆盖、diff 预览、逐次确认） | 红线 2 的产品化 | 未实现；模型能读不能改，研究工程闭环断开 |
| 插件/技能引用、Node/TS SDK、JS 脚本入口、C/C++ 与 Java 桥 | §2 语言分工、§3 | 全缺；T-007 Bifrost MCP 仍 Deferred（插件市场已确认不做） |
| 多供应商（10 家 + Ollama）与按模型能力档案（工具/结构化输出/视觉）、思考模式切换 | §4 | 2 家注册、1 家真测；无流式、无多轮自由对话、回复不入库；**Ollama 缺失会阻塞 `local_only` 项目的子代理** |
| 工程软件适配器（SW/Multisim/KiCad/MATLAB/CubeMX/CCS）与桌面控制（UIA） | §5 | 未立项，需独立 TDR |
| 长任务实时性能监视（进程 CPU/内存/时长、token 速率、耗时表） | §3 | 无 |
| 剩余 5 个验收样本：RZTL 长任务/回放/错例图、Prometheus 多目标工具链、实验作业1 产物与提交包、BitStellar 检索范围限定、Harness 自身跨语言影响分析 | §6 | 只完成 A（实验作业2）与 B（BITONE） |

**B. DSH 有、值得抄且成本低（不新增授权边界）**

- **轨迹与耗时表**（`ui-trajectory` + experimental `ui-stats`：每轮上下文/耗时/
  缓存/工具成本）→ 直接补 A 表的 Token 统计与性能监视，性价比最高。
- **对话流渲染**（`ui-chat`/`ui-conversation`：order + nodes、每行独立订阅、
  回合导航）+ **流式输出** + **按工具名分发的工具卡片**（`ui-tool`）。
  滚动几何暂不引入，只借最小四件（TDR-014 §2.3）。
- **Markdown / 代码高亮 / DiffBlock**（`ui-primitives`）：前端运行时依赖目前
  只有 react，无任何渲染库。
- **审批与提问接管输入框**（`ui-approval`/`ui-user-questions`）：当前模型无法
  向用户提问，审批也不在对话上下文里。
- **文件树 + 文档/图片预览 + 附件与视觉输入**（`ui-sidebar-files`/
  `documentpreview`/`attachment`）→ RZTL 错例图、实验作业1 报告的刚需。
- **统一设置页**（DSH 11 个 `ui-settings-*`）：模型、权限预设、超时与输出上限、
  外观字号；Harness 这些上限现在写死在代码里。
- **密钥掩码显示**（`ui-secret-mask`）、**@ 引用 / 斜杠命令 / 快捷键 /
  目录选择器**（现在要手打绝对路径）。

**C. 已确认不做**：插件市场、定时任务、语音输入、消息点赞/点踩、产品遥测、
账户计费、用户可编排 DAG/定时流水线、滚动几何（见 §4.1 与 TDR-014 §2.3）。
**已确认后续引入**：有限自治 + 子代理树 / agent team（多 Agent 协作）+ 工作流
台账层，骨架见
[TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md)（`Accepted`，D1 已验收、D2 已于 2026-12-05 验收、D3–D5 未实现）。

交接快照：`docs/HANDOFF-2026-12-02.md` 已标注为历史快照（2026-12-04 后被
STATUS/WORKBOARD 取代）；尚无 2026-12-04 之后的交接快照。
