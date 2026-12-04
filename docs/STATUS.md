# Harness 当前状态（唯一事实源）

> **权威性**：本文件是仓库“当前能力、验证结果与工程债”的唯一事实源。
> 最近核实：2026-12-05（Qoder）。阶段：**M0.2 与 T-003/004/005/006/008/009/010/011/012/013 已用户验收；T-014 UI 刷新已由用户完成视觉与交互复核（2026-12-04）；T-015A 只读连接与浏览、T-015B 克隆与本机工作区、详情超时修复已由用户验收；T-015C 分支/提交/推送/PR 已实现并通过本机 UI 冒烟，三份分发包已按 T-015C 重建并冒烟；**2026-12-05 已完成真实远端 push 与 PR 创建（PR #2 open），待用户验收**；T-017 工作记忆与检索 v1（仅元数据）已实现、通过本机 API/UI 冒烟并经用户验收，三份分发包已按 T-017 重建；TDR-016 已评审，T-016B1 工作区登记/只读探测/API/UI 与 `run.workspace_id` 已实现；T-016B2 工作区执行目标（`run_command` 路由、Windows 本机与 WSL2 显式执行、`workspace.command` 审计）已实现，真实 Windows/WSL2 执行与取消、三份分发包复验通过，2026-12-04 已由用户批准（改动待提交）；T-016C SSH 只读工作区（系统 OpenSSH + SFTP、严格主机密钥、远端符号链接二次校验、逐次授权与审计）已实现，并在用户授权的真实实验室主机完成探测、目录列表与 UTF-8 文件读取（含审计、未授权与越界拒绝），单测与三份分发包复验通过；以临时 `known_hosts` 模拟的主机密钥不匹配与本机代理切断连接均失败关闭，以及真实成功路径的 1440/390 UI 冒烟（只列目录、不读正文）均已通过，2026-12-04 已由用户验收；T-016D SSH 显式命令执行已实现，源码与三份分发包失败关闭验证通过，2026-12-04 已由用户验收，真实远程执行仍待逐次授权；Windows/WSL2 文件写入、SSH 真实远程成功路径与桌面能力尚未验证/未实现；T-019 已把 Windows 本机、POSIX 与 WSL2 的进程树终止实现并通过当天真实验证，SSH 远端仍只报告 `unknown`，且不是沙箱，三份分发包与 UI 冒烟完成，2026-12-04 已由用户验收；TDR-020 的 D1（有限自治 + 分类 Token 台账）已实现：单次 run 只读授权、只读自动执行与继续、墙钟/步数硬闸、撤回与台账 API/UI 均完成，三份分发包与打包 UI 冒烟通过；**2026-12-04 已完成真实模型 D1 验收运行**（打包 exe + Qoder 应用内浏览器、真实 `deepseek-chat`，4 个 run 覆盖只读自动与撤回、墙钟过期、步数硬闸与命令人工审批，证据 `build/d1-acceptance-evidence/`；2026-12-04 用户验收，T-020 标 `Done`）；T-022 本机易用性 v1 已立项（TDR-021）；T-022A 原生目录选择与 T-022B 策略可视化编辑均已实现，单测、三份分发包复验（含 Linux one-file 与 `.deb`）与 headless Edge 打包 UI 冒烟通过；**2026-12-04 用户完成 T-022 与 T-014 视觉/交互复核并指示继续，T-022/T-014 标 `Done`、TDR-014 转 `Accepted`；代理未复验人工点击路径**；T-021 D2（委派台账 + 串行单子代理）已由用户 **2026-12-05 验收**（反馈“T-021 D2验收无误”），D2 `Done`、基线切 277 / 83 / 29；D3–D5 未开始；当前开发顺序 T-015C 真实写（已完成，待用户验收）→ T-016 剩余 → T-018 → D3，之后 D4 → D5 → T-017 v2 → T-007；T-016–T-022 为建议顺序；T-007 待定**。
> 更新规则：任何能力声明必须附命令、日期与证据路径；没有当天运行就写“未验证”。
> 设计输入见 [交接书](../Harness项目搭建交接书.md)，它不是当前状态。

## 1. 当前结论

M0 已具备一条可运行的本机纵切：Windows 本机 Python 后台、回环 HTTP API、
bootstrap 会话、任务登记、状态更新、JSONL 事件日志、SSE 事件流、SQLite 索引、
内容寻址产物、React + TypeScript Web UI（Vite 构建、后台静态托管）、
Windows Credential Manager 凭证存储（本机 UI 录入、轮换、删除）、项目级数据出机
策略与检查审计、DeepSeek / OpenAI 兼容适配器与真实模型调用（DeepSeek 已实测，
OpenAI 未真测）、Python CLI 启动器（复用健康后台、清理过期 `runtime.json`、
单实例保护），以及长任务检查点与显式恢复（T-006 已由用户验收关闭）。T-010 新增
**本机动作运行时 v0**：项目根登记、`run_command` 工具白名单、逐次审批与单独执行、
超时/退出码/stdout/stderr 产物、本地策略预检与后台重启中断；真实 API、强杀重启与
应用内浏览器验收通过，并已由用户验收（提交 `6922979`）。T-011 新增 **Agent 循环
v0**：模型只能按 OpenAI 兼容 `tools` 提议至多一个 `run_command`，Harness 校验后
创建普通待批准动作；用户批准并执行后，手动继续把有界结果回填给模型；步数与 token
有上限，失败不自动重试；每步发送前都经过数据出机策略。真实 DeepSeek 工具循环、
两轮 UI 驱动循环与真实动作执行均已验收，2026-12-02 用户复核无问题，T-011 与
TDR-011 转为 `Accepted`。T-012 接着完成**验收 B：BITONE 项目级数据边界**：
真实 `BITONE - dev` 项目根只作为元数据登记，策略为 `local_only`；预检、真实
模型调用（不存在的 profile）与 Agent 循环首步全部被 **403 / egress_blocked**
拒绝，未读取密钥、未发网络请求、未创建动作；3 条 `egress.blocked` 审计不含
正文。**2026-12-02 用户验收通过。** T-008 新增 **Windows 单文件启动器**：
PyInstaller one-file 构建 `dist\Harness.exe`，冻结态通过内部 `--backend`
复用同一可执行文件启动后台，静态 Web 资产随包分发；后台使用独立的
PyInstaller 解压目录，避免启动器退出清理 `_MEI*` 时丢失资源。默认端口
`127.0.0.1:4276`，health、根页面、静态资源、bootstrap 会话、重复启动复用与
过期 runtime 恢复均已由代理实测；重复启动复用健康后台时，Windows 启动器通过
`MessageBoxW` 弹窗显示“Harness 已在运行”与基础 URL，弹窗实现在
`src/harness/notify.py` 隔离，非 Windows 保持控制台输出，`--no-browser` 不弹窗。
弹窗调用由单元测试覆盖。后台可通过工作台顶栏“停止后台”（二次确认）或启动器
`--stop` 优雅退出：请求需会话令牌，响应发送后置 uvicorn `should_exit`，
lifespan 终止本进程动作、清理 `runtime.json` 并释放端口；代理已在打包版实测
UI 停止与 `--stop`。**2026-12-02 用户验收通过（`281a003`），TDR-008 转
`Accepted`。** T-013 已完成 Ubuntu 26.04 分发构建的代理侧工作：在 WSL
Ubuntu 26.04.1（x86_64、Python 3.14.4）用 PyInstaller 6.22.3 构建 one-file
`Harness` 与 `harness-workbench_0.0.1_amd64.deb`，无头验收覆盖 health、根页面、
静态资源、未认证 401、bootstrap 303、`--stop` 与端口释放；WSL 内启动后 Windows
侧 health 200、应用内浏览器 AX 显示完整工作台，重复启动复用同一后台，UI
“停止后台”优雅退出并清理 PID/端口/`runtime.json`；`.deb` 解包后的二进制同样
通过 health 与 `--stop`。**2026-12-02 用户在本机双系统 Ubuntu 26.04 测试后
反馈“Ubuntu测试非常良好”，T-013 整体验收通过，TDR-013 转 `Accepted`。**
用户未逐项提供安装命令、桌面截图或 Secret Service 结果，代理也未复跑原生命令；
因此 WSL 证据仍只作构建/冒烟证据，不升级为原生逐项证据。**尚未实现自动继续、
自动执行、多工具/并行工具、文件写入工具、流式、沙箱/网络隔离；进程树终止已由
T-019 覆盖 Windows 本机、POSIX 与 WSL2（SSH 远端仍未知，不是沙箱）；
真正的分层记忆（偏好、项目事实、经验晋升）仍未实现，T-017 只提供元数据检索；
安装器、代码签名与自动更新未验证。** T-014 已完成 Web UI 候选
实现：三栏工作台（任务导航 / 任务详情 / 运行控制）、右栏标签、统一 token 与
明暗主题、窄屏抽屉/单列；功能 API 不变。Windows `dist/Harness.exe` 与 Linux
one-file/`.deb` 已按同一 UI 源码重建并冒烟。测试与构建通过，回环布局截图已留证；
**2026-12-04 用户完成视觉与交互复核，T-014 标 `Done`，TDR-014 转
`Accepted`**。
T-015A **Gitea 只读集成已由用户实机验收**（2026-12-02 截图：`已连接 ·
v28.4.0`、`@vista777-nk`、四个仓库）：固定访问 `http://127.0.0.1:13000`，
SSH 本地转发由用户手动建立；令牌存操作系统凭证库 `harness:gitea:lab`，API
只在 Authorization 头使用，不落盘、不回传；后端提供连接状态、仓库列表、分支、
最近提交、开放 PR 与 Issue 的只读接口，前端右侧「Gitea」标签。T-015B 新增
**克隆与本机工作区候选**：用户显式选择绝对目标路径克隆并登记为项目；本机
工作区摘要、变更列表、diffstat、按需 diff、显式 fetch 与 `pull --ff-only`；
脏工作区、detached HEAD 与非快进 pull 一律 409，不自动 stash/reset。令牌只从
OS 凭证库读取，只通过 Git 子进程环境注入 `http.extraHeader`，不进入 argv、URL、
`.git/config`、响应或日志；Git 子进程禁用 system/global 配置、代理、重定向、
凭证助手与 hooks。前端新增全宽「代码工作区」，Gitea 面板新增本机工作区与克隆
表单。真实 Gitea 18/18 检查通过：克隆 `RZTL/pilot-sandbox` 成功，fetch 与干净
pull 成功，本地脏文件使 pull 返回 409，令牌未出现在受检位置；确认 Gitea 28.4.0
的 Git HTTP 接受 `Authorization: token <PAT>`。T-015B 与详情超时修复已于
2026-12-02 由用户验收；TDR-015 转 `Accepted`。T-015C 新增**分支、提交、推送与
PR 候选**：写操作上下文（默认/受保护分支、身份、远端状态）、从显式本地基线创建
功能分支、逐文件勾选提交（使用用户本机 Git 身份，不改全局配置）、单独确认的
push 与 PR 创建；默认分支与受保护分支在提交/推送前由 Gitea API 复核并拒绝；
push 只推当前分支、不用 force、不推标签；每次 push/PR 先写 `gitea.push` /
`gitea.pull_request` attempt 审计，结束记录 ok/failed，审计失败则取消远程写；
PR 创建后只显示编号与链接，不自动合并、批准或删除分支。前端代码工作区新增
分支、提交、推送与 PR 表单，所有远程写继续二次确认。实现时测试为 Python **176**、
前端 **51**；本机 UI 冒烟用真实回环 Gitea 创建功能分支并提交成功，当次未点击
push 或 PR。**2026-12-05 真实远端写已完成**：用户更新 `gitea:lab` 令牌后，通过
内置浏览器将 `feature/t015c-live-20261205`（提交 `42aee23`）推送到真实
`RZTL/pilot-sandbox`，并创建 PR #2（open，base `main`，`mergeable=true`）；
未合并、批准或删除分支，审计无令牌。首次尝试因 PAT 缺少写作用域被 Gitea 403
拒绝，UI 误报“无法连接”的匹配顺序缺陷待修；详见 `WORKBOARD.md`。
T-017 新增**工作记忆与检索 v1（仅元数据，2026-12-04 用户验收；决策见
[TDR-017](decisions/TDR-017-memory-retrieval.md)）**：用户 2026-12-04
拍板只索引元数据并预留 `workspace_id`。派生 SQLite FTS5（trigram）索引任务
标题、白名单事件摘要与产物名；提示词、备注、argv、stdout/stderr、metadata
与产物正文不进入索引。同步按 `memory_cursor` 增量执行，索引可删除重建；
FTS5 不可用时显式返回 `available=false` / 503，不阻塞后台启动。API 提供
索引状态、检索（1–2 字符 LIKE 回退）、项目时间线、重建与确定性续跑摘要
（`deterministic_rules`、0 模型调用、不出机）。前端右栏新增「检索」标签。
Python **189**、前端 **55** 测试通过；真实回环 API 与 headless Edge UI 冒烟
通过；三份分发包已按 T-017 重建并复验。**2026-12-04 用户验收通过（反馈“没
什么问题”），任务状态 `Done`，`AGENTS.md` §6 基线更新为 189/55；完整分层
记忆（偏好、项目事实、经验晋升）仍未实现，不得宣称。**
T-016B1 新增**工作区 v1 第一阶段（登记与只读探测，TDR-016 已评审）**：
用户 2026-12-04 审阅 TDR 后指示继续。后端新增严格 `workspaces.json`
注册表（version 1、未知字段拒绝、最多 50 个、原子写入），支持
`windows_local` 与 `wsl2` 两类工作区；根路径按目标原生表示校验，WSL2
必须指定发行版。探测通过固定 `/bin/sh -c` 脚本读取系统、架构、发行版、
Shell、Python、Git 与根路径存在性，并记录审计
`workspace.added/removed/probe`（不含密钥）。新增工作区 CRUD 与探测 API；
新建任务可携带 `workspace_id`，项目由工作区继承（不一致 409），
`runs.workspace_id` 持久化并进入事件、产物与检索索引（旧库自动迁移）。
前端右栏增至八标签并新增「工作区」面板。真实 WSL2 探测确认 Ubuntu
26.04.1 LTS、x86_64、Python 3.14.4、Git 2.53.0、根路径存在；Windows
本机探测通过。三份分发包已按 T-016B1 重建并复验。T-016B2 新增**工作区
执行目标**：`run_command` 按动作 `workspace_id` 路由到 `windows_local` 或
`wsl2` target，空 `workspace_id` 保持项目根旧行为；WSL2 通过显式
`wsl.exe -d <发行版> --cd <POSIX 目录> --exec <绝对可执行文件>` 执行，
不经过 shell；T-016B2 当时取消/超时只终止直接子进程、WSL 报告
`stop_result=unknown`，该停止语义已由 T-019 扩展为进程树终止；预检与结束写入
不含 argv 的 `workspace.command` 审计。真实 Windows 本机、真实 WSL2 成功/取消、旧路径回归与三份分发包
复验通过；Python **205 passed**、前端 **62 passed / 13 文件**。2026-12-04
用户批准 T-016B2（改动待提交）。T-016C 新增**SSH 只读工作区**：用户确认使用
现有实验室主机、仅 ssh-agent/默认密钥、范围限定探测 + SFTP 只读。注册表升级
version 2 并兼容读取 version 1，新增 `ssh{host,port,user,known_hosts}`；系统
OpenSSH 强制 `BatchMode=yes`、`PreferredAuthentications=publickey`、
`StrictHostKeyChecking=yes`、显式 `UserKnownHostsFile`、`UpdateHostKeys=no`、
单次尝试，不传 `-i`、不回退密码、不自动重试。探测只用固定只读脚本；SFTP
`cd <root>` 成功才把 `read` 标为真。目录列表与文件读取每次必须
`authorize=true`，路径先按词法限制在根内，再用远端 `readlink -f` 解析符号
链接后二次校验；目录最多 200 项，文件仅 UTF-8、最多 256 KiB；审计
`workspace.transfer` 不含正文/密钥。前端新增 SSH 登记、探测与逐次确认的文件
浏览。SSH 首版只接受 ssh-agent/默认密钥，不提供密码输入或密码回退；认证失败
不再误报“根路径不存在”或“远端路径权限不足”。真实实验室主机
`bit118@10.50.84.132:7000`（根 `/data2/projectDir/vista/project1/d2l-zh`）已完成
主机密钥校验、agent 认证、探测、根/子目录列表与 29,068 字节 UTF-8 文件读取；
远程 `ls -l` 的掩码权限位 `-rw-******` 暴露解析缺陷，已修正并新增回归测试。
Python **215 passed**、前端 **65 passed / 13 文件**；Windows exe、Linux one-file
与 `.deb` 解包二进制均复验 health/静态资源/401/bootstrap、SSH 失败关闭与
`--stop`。随后在不改动服务器的前提下完成两条失败路径（客户端真实执行）：临时替换
`known_hosts` 使探测返回 `ssh_host_key_mismatch`（无传输、无正文、假私钥已
删除）；本机 TCP 代理在读取 16 KiB 后切断连接，读取返回 502
`ssh_unreachable`，审计 failed/explicit/0 字节且无正文，未自动重试。真实成功
路径已用打包版在 headless Edge 完成：探测可达、根目录 5 项、`学习笔记` 1 项、
两次授权确认、无文件预览、1440×960 与 390×844 均无横向溢出、无控制台错误；
审计 1 条 probe ok + 2 条 list explicit ok，无正文。2026-12-04 用户验收
T-016C，状态 `Done`，`AGENTS.md` §6 基线同步为 **215 / 65**；T-016D SSH
显式命令执行已实现（T-016C 验收后继续）：仅接受显式 argv，复用
`run_command` 审批；创建动作不连接远端，批准后执行前用固定只读预检解析
远端 cwd/可执行文件并再次校验根内，随后启动单个系统 OpenSSH 进程；远端
每个词 POSIX 单引号转义，无 TTY/交互 shell、无 `-i`、无密码回退、不自动
重连；超时/取消/执行中断只终止本机 ssh 客户端并把 `stop_result` 标为
`unknown`，主机密钥/认证失败标为 `not_started`；`workspace.command` 审计
只记录阶段、结果与错误类型，不含 argv。失败关闭（不可达目标）已在本机源码
与三份分发包验证：执行返回 502 `ssh_unreachable`，无进程启动、无
`action.started` 事件、审计 `preflight/failed` 且无 argv。Python **222
passed**、前端 **66 passed / 13 文件**。2026-12-04 用户验收 T-016D，状态
`Done`，`AGENTS.md` §6 基线同步为 **222 / 66**；真实实验室主机的成功/取消
执行仍未运行，需用户逐次授权。T-018 新增**只读文件工具 v0**（用户 2026-12-04
确认“模型工具＋三端”“按名拒绝＋排除目录”）：`list_files`/`read_file` 进入项目
工具白名单，模型只提议，沿用逐次审批；目标覆盖 `windows_local`、`wsl2` 与
`ssh_remote`。列目录上限 200 项并排除 `.git`/`.venv`/`node_modules`/
`__pycache__`；读文件仅 UTF-8、上限 256 KiB；`realpath` 根内校验与符号链接
复核；按名拒绝 `.env`、`id_rsa`、`*.pem`、`credentials` 等。文件动作同步执行、
`pid_scope=file`，结果存为产物；Agent 续跑只回填有界预览（文件正文前 16 KiB）
并新增 `logs`/`metadata`（`read_file` 另加 `code`），仍先过 `CloudEgressGate`。
源码与打包 exe 已复验 Windows 本机与真实 WSL2 列目录/读文件、敏感/排除/根外
拒绝、审计无正文；Linux one-file 与 `.deb` 解包二进制复验本机文件动作；
三份分包与 headless Edge UI 冒烟通过。Python **231 passed**、前端 **67
passed / 13 文件**。T-018 已由用户验收（2026-12-04，反馈“没问题，继续吧”），
状态 `Done`；真实 SSH 文件动作与
真实模型往返未执行。T-019 新增**执行边界加固**（用户 2026-12-04 选择“扩展到
WSL2”）：Windows 本机在 `Popen` 后绑定 Job Object，取消/超时/后台关闭用
`TerminateJobObject` 终止整棵进程树；POSIX 用独立会话/进程组 TERM→KILL 并
确认组消失；WSL2 经固定 Python 包装器 `setsid`、PGID 文件与独立 kill 脚本
确认进程组消失后删除文件，再释放本机 `wsl.exe` 桥接。确认成功记录
`process_tree_terminated`，Job 绑定失败回退 `direct_child_terminated`，WSL
查找/终止失败与 SSH 远端保持 `unknown`；事件新增 `process_guard`。真实 Windows
本机、真实 WSL2 取消/超时/后台关闭、POSIX 进程组与三份分包均通过，Python
**233 passed / 1 skipped**、前端 **68 passed / 13 文件**；UI 冒烟确认提示与
“不是沙箱边界”。T-019 已于 2026-12-04 由用户验收，状态 `Done`。**文件写入、
SSH 真实远程执行成功路径与桌面能力仍未验证/未实现；进程树终止不是沙箱，
SSH 远端仍可能残留；不得宣称三端工作区完整可用。**
2026-12-02 已按 T-015B 源码重建 Windows `dist\Harness.exe` 与 Linux
one-file/`.deb`；新包包含全宽代码工作区，Windows 包已复验 health、静态资源、
未认证 Gitea 接口与 `--stop`，Linux 包已复验 one-file/.deb 哈希一致及
Gitea UI/API。随后修复用户截图中的矛盾提示：`RZTL/RZTL` 详情因提交列表默认
携带 diff/验证/文件明细而超过 6 秒，被误报为“隧道未连接”。现在提交请求改为
精简字段，读超时独立返回 `gitea_timeout`，真实详情约 0.5 秒；Python **164**、
前端 **45** 测试通过，三份分发包再次重建。

T-022 本机易用性 v1 已完成代理侧实现与验证（TDR-021 已 `Accepted`；用户
2026-12-04 拍板“先做路径选择、策略保存允许直接写 `policies.toml`”）。
T-022A 原生目录选择：认证接口 `POST /api/system/pick-directory` 由本机后台启动
短命子进程显示系统目录对话框（Windows 用 tkinter；开发态
`python -m harness --pick-directory`，打包态 `Harness.exe --pick-directory`），
结果经临时 JSON 回传，父进程校验为存在的绝对目录后删除临时文件；一次只允许
一个对话框，忙 409、超时 504、不可用 501、失败 500 均显式返回；项目根与
`windows_local` 工作区根新增“浏览…”按钮并可自动填名，WSL2/SSH 保持手工输入；
所选路径不写事件或审计。T-022B 策略可视化编辑：策略面板可新建或编辑项目策略
（模式、允许模型、数据类别、授权人/日期、备注），生成规范化 TOML 与统一差异
预览；保存前必须预览且表单变更会使预览失效；现有文件存在校验问题时拒绝
覆盖；旧文件按 UTC 时间戳备份，临时文件 + `fsync` + `os.replace` 原子写入；
12 位 SHA-256 指纹做乐观并发（不一致 409）；写 `policy.updated` 审计，审计
失败回滚；手工编辑仍合法，`CloudEgressGate` 每次读取文件即时生效。Windows
包已验证对话框子进程可启动且不提前写错误结果，但**真实人工点击选择/取消
尚未验证**。Python **270 passed / 1 skipped**、前端 **83 passed / 15 文件**、
mypy **28 源文件**；三份分发包已重建并通过 health、根页面/静态资源、未认证
401、bootstrap 与 `--stop` 冒烟；打包 UI 冒烟通过（T-022A stub 选择接口；
T-022B 预览→保存→列表刷新，1440/390 截图）。**2026-12-04 用户完成
T-022/T-014 复核，二者标 `Done`。** T-021 D2 委派台账与串行单子代理已实现，
当前回归 **277 passed / 1 skipped**、mypy 29 源文件，三份分发包已重建并通过
冒烟（Windows exe 另验委派路由未认证 401 与缺失父任务 404）；**2026-12-05
用户验收 D2**，基线切 277 / 83 / 29。

仓库已由用户在 GitHub 初始化并推送：`main` 与 `origin/main` 同步。端口范围
`4276–4279` 已由用户确认（2026-11-29）。未来目标是 Windows 桌面应用与 Ubuntu；
Windows 11 原生与 Ubuntu 26.04 原生均由用户完成整体验收；WSL 26.04.1 仅作
构建/冒烟环境。

## 2. 当天验证事实

| 项目 | 结果 | 命令 / 证据 |
|---|---|---|
| 单元与集成测试 | **277 passed**（Python，T-021 D2 新增 7 项委派测试），**1 skipped**（仅 POSIX 直接进程组测试在 Windows 跳过），1 warning（Starlette TestClient 建议 httpx2） | `.\.venv\Scripts\python.exe -m pytest`；日志 `build/t021d2-regression.log` |
| 前端测试 | Vitest **83 passed / 15 文件**（事件合并 2、主流程 11、Gitea 面板 6、代码工作区 11、检查点面板 3、凭证面板 2、策略面板 5、模型调用面板 3、动作面板 9、Agent 面板 10、记忆面板 4、工作区面板 8、新建任务表单 2、Token 台账面板 3、项目面板 4） | `cd frontend; npm run test`；日志 `build/t022b-frontend-test.log` |
| 前端构建 | `tsc --noEmit` + Vite 构建通过（52 modules；JS 348.93 kB / gzip 104.17 kB，CSS 42.59 kB / gzip 7.96 kB；`index-CmEeFJ-4.js` / `index-2RN4rOuD.css`） | `cd frontend; npm run build`；日志 `build/t022b-frontend-build.log`；输出 `src/harness/web/index.html` 与 `assets/` |
| Ruff | **All checks passed** | `.\.venv\Scripts\ruff.exe check . --output-format concise`；日志 `build/t021d2-ruff.log` |
| mypy strict | **no issues found in 29 source files** | `.\.venv\Scripts\python.exe -m mypy`；日志 `build/t021d2-mypy.log` |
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
| 检查点与中断恢复（T-006） | Windows 通过；Ubuntu、外部进程探活未验证 | 临时 home `data/t006-live/home`、端口 4280；run `5857b34f1c3e4d85aa76540c81e40108`；首次后台 PID 127788，重启后 PID 127892。重启后状态 `interrupted`；直接 PATCH `running` 返回 **409**；从最新检查点恢复返回 **200** 并变为 `running`；最终 `succeeded`。事件 6 条：`run.created`、`run.status_changed`、`run.checkpoint`、`run.interrupted`、`run.resumed`、`run.status_changed`；检查点 1、中断 1、恢复 1。证据 `data/evidence/t006-live-2026-11-29.{json,txt}`、`data/evidence/t006-backend.log`（仓库忽略） |
| UI 接回与恢复（T-006） | Windows 通过；应用内浏览器；Ubuntu 未验证 | run `47648fdff815400bbd67e691b4780a16`；seed 脚本写入检查点后停止首个后台并重启，重启后的 PID 为 124440，任务显示“已中断”；页面打开 `/?run=47648fdff815400bbd67e691b4780a16` 显示“已中断”、检查点 #3 与恢复表单，直接“标为运行中”禁用；填写核实依据、选择“已核实：外部未运行”并勾选确认后恢复为“运行中”，恢复表单消失并追加 `run.resumed`；再标为“成功”。事件 seq 1–6。整页截图 `data/evidence/t006-ui-2026-11-29.png`，记录 `data/evidence/t006-ui-2026-11-29.txt`；验收后已终止 PID 124440，端口 4280 无 LISTENING |
| 本机动作 API（T-010） | Windows 通过；Ubuntu、沙箱隔离未验证 | 临时 home `data/t010-live/home`、端口 4281，后台 pid 141860。项目 `t010-live` 登记 201；未批准执行 **409**；批准后执行 202。冒烟动作 `13d2a455…`：`succeeded`、exit 0、71 ms、stdout 40 字节（sha256 `27a8653e…`）/stderr 18 字节（`10b8f97f…`），下载字节与摘要一致。超时 `timed_out`（2 s，2036 ms，部分 stdout 21 字节）；取消 `cancelled` 且保留取消说明；意外退出 3 → `failed`（error_type=exit_code）；期望退出码 3 → `succeeded`；未配置策略 `unconfigured`；cwd 越界与 argv 密钥形态均 **400**；事件覆盖完整生命周期。证据 `data/evidence/t010-live-2026-11-29.json`、`data/evidence/t010-backend.log`（仓库忽略） |
| 动作重启中断（T-010） | Windows 通过；不探活、不接管 | 后台 pid 141860 被 `taskkill //F` 终止（health 000，子进程 121536 仍存活）；同一 home 重启后 pid 142852，动作 `0ef92992…` 变为 `interrupted`（error_type=`backend_restart`），事件 seq 27 `run.interrupted`、28 `action.interrupted`；未重放、未接管，随后人工终止 121536。证据 `data/evidence/t010-backend-restart.log` |
| 动作 UI（T-010） | Windows 通过；应用内浏览器；Ubuntu 未验证 | run `3b85e94ba3184192933269729ee88d9b`：UI 创建任务并运行；项目面板显示 `t010-live`；动作表单提议 `.venv\Scripts\python.exe smoke.py`（cwd `.`、超时 300、期望 0），说明为空时批准/拒绝禁用；填写审批说明后批准 → 已批准 → 执行 → **成功**（53 ms，stdout 40 / stderr 18 字节，预览与产物链接）；事件 #1–#6 经 SSE 实时出现；当前页面会话控制台 0 error/warn。截图 `data/evidence/t010-ui-2026-11-29.png`，记录 `data/evidence/t010-ui-2026-11-29.txt`（仓库忽略） |
| Agent 循环 API（T-011） | Windows 通过；真实 DeepSeek 工具调用；Ubuntu、OpenAI 工具调用未验证 | 临时 home `data/t011-live/home`、端口 4282，后台 pid 167496；run `3a7c17d6d66c4f8f81b5ca9f98ac0b58`，项目 `t011-live`。`deepseek-flash` 提议 `python -c print(open('marker.txt').read().strip())`，动作 `d2dd31a4…` 先为 `pending_approval`，未批准前无新进程；批准后执行 **succeeded**（exit 0、36 ms、stdout 14 字节 `T011-TOOL-OK`）；继续后第 2 步类别 `["prompt","logs","metadata"]`，模型返回中文总结，循环 **completed**（2 步、1969 tokens）。19 条事件覆盖 started/step/request/action/continued/completed；提示词、工具输出与回复原文在事件日志中 **0 命中**。证据 `data/evidence/t011-live-2026-11-29.json`（仓库忽略） |
| Agent 循环 UI（T-011） | Windows 通过；应用内浏览器；Ubuntu 未验证 | 同一 run 打开 `/?run=3a7c17d6…`：Agent 面板显示已完成循环、transcript、工具结果与动作。UI 再启动第二轮循环：填 `deepseek-flash` 与提示词 → 开始新循环 → 等待动作/待批准 → 填审批说明并批准 → 执行（pid 170672、exit 0、40 ms、stdout 14 字节）→ 继续 → **已完成**（2 步、2187/10000 tokens），中文总结显示；事件 20–27 覆盖完整序列；控制台 **0 error / 0 warn**。截图 `data/evidence/t011-ui-agent.png`、`t011-ui-tool-result.png`、`t011-ui-summary.png`、`t011-ui-second-loop.png`；AX 记录 `data/evidence/t011-ui-2026-11-29.txt`（仓库忽略）。验收后已终止 pid 167496，端口 428x 无 LISTENING |
| BITONE 数据边界（T-012 验收 B） | Windows 通过；无真实内容读取；Ubuntu、跨项目记忆未验证 | 临时 home `data/t012-live/home`、端口 4280，后台 pid 63228；真实项目根 `<用户文档目录>\BITONE - dev` 仅登记为元数据，策略 `local_only`。run `660f4e031d4d47fbae44b37a74a8b50d`；预检 8 个数据类别 → **403 / local_only**；模型调用使用不存在的 profile `missing-profile-t012` → **403 / local_only**（证明先过策略、未读凭证）；Agent 循环首步 → `failed` / `egress_blocked`，`steps=1`、`action_ids=[]`。事件仅 5 条（`run.created`、`run.status_changed`、`agent.started`、`agent.step_requested`、`agent.failed`），无 `model.requested`、`action.requested` 或工具提议；`audit.jsonl` 3 条 `egress.blocked`，类别齐全，合成标记在事件与审计中 **0 命中**。未读取 BITONE 文件正文，未发送任何网络请求。证据 `data/evidence/t012-live-2026-12-02.json`（仓库忽略） |
| Windows 单文件启动器（T-008） | ✅ Windows 本机验收通过（2026-12-02 用户验收，`281a003`）；Ubuntu 未验证 | PyInstaller **6.22.3** one-file 构建 `dist\Harness.exe`（21,559,902 字节，SHA-256 `dbbf4106…`）；临时 home `data/t008-live/final4-home`，默认端口 **4276**。首次运行 PID 100428：`/api/health` 200、`/` 200、静态 JS/CSS 200；bootstrap 200 设置 `harness_session`。`Harness.exe --stop` 退出码 0，进程退出、`runtime.json` 删除、端口无 LISTENING。再次启动 PID 101036，应用内浏览器加载页面并触发顶栏“停止后台”，页面显示“Harness 已停止”，backend.log 记录完整 graceful shutdown，进程/端口/运行时文件均清理。第三次启动 PID 100780，再次运行复用同一 PID，`--stop` 退出码 0。重复启动提示为 Windows `MessageBoxW`（标题“Harness 已在运行”，含基础 URL），实现在 `notify.py`；T-008 时 4 项单测，T-013 扩为 9 项，实际弹窗已由用户验收。证据 `data/t008-live/final4-home`（仓库忽略）；详见 `WORKBOARD.md` 3.11 与 `docs/decisions/TDR-008-windows-packaging.md` | 未签名、无安装器/更新/托盘；one-file 首次启动需解压；Anaconda `Library/bin` DLL 白名单需随环境升级复核；控制台窗口短暂出现；打包版凭证保存/读取与真实模型调用未实测；弹窗与停止入口已由用户验收；Ubuntu 未验证 |
| Ubuntu 构建（T-013） | WSL Ubuntu 26.04.1 构建通过；原生未验证 | WSL 26.04.1 LTS（内核 6.18.33.2-microsoft-standard-WSL2，x86_64，Python 3.14.4）用 PyInstaller **6.22.3** 构建：`dist/Harness` **23,769,536 字节** SHA-256 `30a43401…`；`harness-workbench_0.0.1_amd64.deb` **23,430,486 字节** SHA-256 `178569d9…`。产物已复制到 Windows `dist/`（`Harness-linux-x86_64` 与 `.deb`），两侧哈希一致。`packaging/linux/verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=53707`，停止后端口释放、backend.log 无 Traceback。证据见 `WORKBOARD.md` 3.12 |
| 分发包重建（T-014） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 按 T-014 UI 源码重建：`dist/Harness.exe` **21,564,505 字节** SHA-256 `5c42461a…`；`Harness-linux-x86_64` **23,774,712 字节** SHA-256 `fef546c1…`；`harness-workbench_0.0.1_amd64.deb` **23,435,482 字节** SHA-256 `795ce428…`。Windows 包实测 health/根页面 200，引用新 `index-DJjTpwVi.js` 与 `index-CMxJmXje.css`，未认证 API 401，重复启动复用，`--stop` 清理运行时与端口。Linux one-file `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=54661`，停止后端口释放；另测根页面引用新资源且均 200；`.deb` 解包二进制哈希一致并复验通过。两份 Linux 产物已复制到 Windows `dist/`，哈希一致。详见 `WORKBOARD.md` 3.13 | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名；Windows MessageBox 图形弹窗本次未重复验证 |
| Gitea UI 冒烟（T-015B） | Windows 通过；headless Edge CDP；真实克隆 | 临时 home `build/ui-smoke-t015b/home`：Gitea 标签选择 `RZTL/pilot-sandbox`，填写唯一项目名与绝对目标路径后克隆；显示绿色 `banner-success` 并自动进入全宽代码工作区，分支 `main`、跟踪 `origin/main`、↑0 ↓0、变更“无”、最近提交 `0d70d79`，右栏开关隐藏。1440 视口 `scrollWidth=innerWidth=1406`，390 视口 `scrollWidth=innerWidth=390`、工作区 390，无横向溢出。截图 `build/ui-smoke-t015b/shots/code-workspace-1440.png`、`code-workspace-390.png`（仓库忽略）。冒烟发现成功提示误用红色横幅，已改为成功样式与 `role=status`，并补 1 项 App 测试 | 用户视觉验收仍未完成；未测试真实脏工作区在 UI 中的pull 拒绝与完整 diff 按钮 |
| Gitea 克隆与工作区（T-015B，真实） | Windows 通过；真实 `RZTL/pilot-sandbox` 与手动隧道 | 临时 home `build/live-t015b/home-20261202-220927`，只写入凭证元数据后从 OS 凭证库读取真实 `gitea:lab` 令牌（长度 40，未打印）。克隆到 `build/live-t015b/pilot-sandbox-20261202-220927` 成功：分支 `main`、upstream `origin/main`、最近提交 `0d70d79`；fetch 与干净工作区 pull 成功。本地新增文件后状态 `dirty`（1 项），pull 返回 **409 / `git_dirty_worktree`**；删除后恢复干净并 pull 成功。18/18 检查通过：令牌不在 `.git/config`、任何 Git argv、状态/diff 响应、`harness.db`、`projects.json` 或后续 argv，只出现在子进程环境；origin 为回环 URL。真实请求确认 Gitea 28.4.0 Git HTTP 接受 `Authorization: token <PAT>`。脚本 `build/live_t015b.py` 与临时目录均被 Git 忽略。详见 `WORKBOARD.md` 3.15 | 未验证真实远端新提交导致的快进合并（本次 pull 时远端无新提交）；用户尚未做 UI 验收；令牌 scope 最小化与轮换未验证；分支/提交/推送/PR 未实现 |
| Gitea 详情超时修复（T-015B 补充） | Windows 通过；真实隧道与 `RZTL/RZTL` | 用户截图显示绿色“已连接”同时出现红色“无法连接…请先建立 SSH 转发”。复现定位：`status` 0.26 秒、仓库列表 0.09 秒正常；`RZTL/RZTL` 详情在 `commits` 请求处超过 6 秒。Gitea `/commits` 默认携带 diff 统计/验证/文件明细，响应约 965,782 字节、耗时约 9.05 秒。修复为请求 `stat=false&verification=false&files=false` 并将超时拆分为连接 3 秒/读取 10 秒；读超时返回 **504 / `gitea_timeout`**，不再误报隧道未建立。真实服务复测详情 **0.54 秒、5 commits / 2 branches**；headless Edge UI 冒烟显示“已连接 · v28.4.0”、`RZTL/RZTL` 详情与分支/提交，`inline-error` 为空，1440 视口无横向溢出（`build/ui-smoke-t015c/shots/gitea-rztl-detail-1440.png`） | 未在慢速/拥塞隧道下重复压测；超时阈值 10 秒为当前经验值；用户尚未对该修复截图验收 |
| Gitea 写操作（T-015C 本机冒烟） | Windows 通过；真实回环 Gitea 读 + 本机提交；当次未执行远端 push/PR（后由 2026-12-05 补验） | 临时 home `build/ui-smoke-t015c/home`，复用真实 `harness:gitea:lab` 令牌与手动隧道；初始 `main` 被识别为默认/受保护分支，提交与推送按钮禁用；从 `main` 创建 `feature/ui-smoke-1796224633402` 后显示可写；写入未跟踪文件 `notes-ui-smoke.txt` 并提交成功（`06e75a1`，作者 `vista777-nk <1687305011@qq.com>`），无 inline error/warning；推送按钮可用，PR 按钮因“尚未推送”禁用；1440/390 视口无横向溢出；两次 `window.confirm` 分别用于创建分支与提交。截图 `build/ui-smoke-t015c/shots/code-workspace-write-1440.png`、`code-workspace-write-390.png`、`code-workspace-forms-1440.png`（仓库忽略） | 未点击 push 或创建 PR，未向远端写入；受保护分支的远端拒绝、PR 字段/审批规则与原生 Ubuntu 包内写操作未验证 |
| Gitea 真实远端写（T-015C，2026-12-05） | Windows 通过；真实 `RZTL/pilot-sandbox`、打包 exe、手动 SSH 隧道与 Qoder 应用内浏览器 | 临时 home `build/live-t015c-20261205/home`（仅凭证元数据），端口 4277。克隆后创建 `feature/t015c-live-20261205` 与提交 `42aee23`；首次推送被 Gitea 403 拒绝，隔离 dry-run 复现 `remote: Forbidden`；账号级 `admin/push/pull=true`、仓库非镜像/归档、仅 `main` 受保护，判定为 PAT 缺写作用域。用户更新 `gitea:lab`（审计 `credential.rotate` 指纹 `e242509c1df9`）后重试成功：推送返回 `[new branch]`，远端分支 `42aee2312d0164d4d147bebb9a8eff6b2f2ba232`；UI 随后创建 PR #2（open，base `main`，head 同分支，`mergeable=true`）。审计 `gitea.push`/`gitea.pull_request` attempt+ok 且无令牌；未合并、批准或删除。截图 `build/t015c-push-success.png`、`build/t015c-pr-success.png`；验证 `build/t015c-live-verify.log`；审计 `build/live-t015c-20261205/home/data/audit.jsonl`。详见 WORKBOARD §3.17 与 §4 前记录 | 待用户验收；受保护分支远端拒绝、PR 审批规则、原生 Ubuntu 写操作未验证；UI 403→“无法连接”误报待修 |
| 分发包重建（T-015A） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 2026-12-02 按 T-015A 源码重建：`dist/Harness.exe` **21,576,931 字节** SHA-256 `42db736a…`；`Harness-linux-x86_64` **23,787,992 字节** SHA-256 `dd2e77b7…`；`.deb` **23,450,530 字节** SHA-256 `c7dc0c3a…`。Windows 包：health 200、根页面 200、`index-CdwGci3f.js`/`index-5cHBhjYk.css` 均 200，JS 含 Gitea UI，未认证 `/api/gitea/status` 401，bootstrap 后 200/`configured=false`；`--stop` 清理 runtime 与 4278 端口。Linux one-file `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=43707`；`.deb` 内二进制哈希与 one-file 一致，解包二进制复验 Gitea UI、未认证 401、bootstrap 后 `configured=false`，停止后端口释放。两份 Linux 产物已复制到 Windows `dist/`，哈希一致。详见 `WORKBOARD.md` 3.14 | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名；当次尚未验收真实 Gitea 令牌/隧道（后由 T-015B 实机验证） |
| 分发包重建（T-015B + 超时修复） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 2026-12-02 按 T-015B 最终源码与详情超时修复重建：`dist/Harness.exe` **21,598,313 字节** SHA-256 `8795c91da2345d2c8108bf361ed2e0b1a0aa04bc2dbeeb9795bc0af67ebe9e3b`；`Harness-linux-x86_64` **23,982,496 字节** SHA-256 `d196ed0410f9bf027f35e02cf59cfa88dc9deda7b6fba80f54e2c7b31e745b9a`；`.deb` **23,647,896 字节** SHA-256 `27bd7239cd68b70ebc917f5c3ac6fc42988082cd0771c05c3583c768353ec5a4`。Windows 包以临时 home `build/package-verify-win-t015c-1796223033`、端口 4278 复验 health/根页面 200，`index-4MZv8PH6.js`/`index-BYOAbhUi.css` 均 200，JS 含“代码工作区”与“详情失败”，未认证 `/api/gitea/status` 401，bootstrap 后 `configured=false`；`--stop` 退出码 0，runtime 删除、端口释放。Linux 用修正后的 `build.sh` 完整重建，one-file `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=50855`；另测包内引用新资源、JS 含“代码工作区/详情失败”、未认证 Gitea 401 与 bootstrap 后 `configured=false`，停止后 runtime 删除；`.deb` 解包二进制哈希与 one-file 一致，同一套检查通过。两份 Linux 产物已复制到 Windows `dist/`，哈希一致。详见 `WORKBOARD.md` 3.16 | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名 |
| 分发包重建（T-015C，2026-12-02 文档收口后） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 2026-12-02 文档收口后按当前 T-015C 源码再次重建：`dist/Harness.exe` **21,615,591 字节** SHA-256 `8e3dc366c82c0d98d079823101daff89bb6c02b906ddab78c00a9d01843762bf`；`Harness-linux-x86_64` **23,828,152 字节** SHA-256 `1ff92c66dbf6e7aafc301ea0f748784ee4a9ff92d4fb31370ff7a30e099db8c0`；`.deb` **23,488,612 字节** SHA-256 `1857e95b3664cb6ee22de05853c50a64e3ac90adedb6ab1b2b5495feffeb23f4`。Windows 包以临时 home `build/package-verify-win-docs-1796226755`、端口 4278 复验 `/api/health` 200/`status=ok`/端口一致、根页面 200，`index-vNhdSs0u.js`/`index-kNO_3O6R.css` 均 200，JS 含 `write-context` 与 `pull-requests`，未认证 `/api/gitea/status` 401，bootstrap 后 `configured=false`；`--stop` 退出码 0，runtime 删除、端口释放；日志 `build/win-package-check-docs-20261202.log`。Linux 在 WSL 完整重建：one-file `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=40577`，停止后端口释放；另测根页面引用同一对资源、JS 含 `write-context`/`pull-requests`、未认证 Gitea 401、bootstrap 后 200/`configured=false`（端口 35943），停止后 runtime 删除；`.deb` 解包二进制 SHA-256 与 one-file 一致，解包二进制复验 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=44523` 并停止释放。两份 Linux 产物与 `dist/Harness` 均已复制/更新到 Windows `dist/`，哈希一致。证据日志 `build/linux-build-docs-20261202.log`、`linux-verify-docs-20261202.log`、`linux-package-check-docs-20261202.log`、`linux-deb-check-docs-20261202.log`。详见 `WORKBOARD.md` 3.17 | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名；当次未执行真实远端 push/PR（后由 2026-12-05 真实写补验） |
| Ubuntu 运行与停止（T-013） | 用户原生整体验收通过；WSL/代理证据如下 | 2026-12-02 用户在本机双系统 Ubuntu 26.04 测试后反馈“Ubuntu测试非常良好”，整体验收通过；未逐项提供安装命令、桌面截图或 Secret Service 结果。代理 WSL 证据：WSL 内启动端口 **59205**、PID **470**：Windows `curl` health 200；应用内浏览器经 localhost 转发显示完整工作台（`v0.0.1 · 59205 · pid 470`）；第二次启动复用同一 PID 并提示已在运行；UI “停止后台”后显示已停止页，PID/端口/`runtime.json` 清理。修复文案后重建，端口 **60573**、PID **1000** 复验同样通过；未取得截图（视口不可用），仅有 AX/结构证据。`.deb` 解包到 `/tmp/harness-deb` 后运行，health 200（PID 1098、端口 44937）、根页面 200，`--stop` 退出码 0 并删除 runtime。**WSL 内未执行 `apt install`**（sudo 需交互密码），桌面菜单、符号链接与卸载未实测 |
| 工作记忆与检索 API（T-017） | Windows 通过；真实回环 API；Ubuntu 未验证 | 临时 home `build/ui-smoke-t017/home`、端口 4285。创建 2 个任务（实验作业2 · 基线复跑 / 论文图表整理）、检查点、`action.requested`、产物并流转中断；同步后 `docs=10`（任务 2 · 事件 7 · 产物 1）、`tokenizer=trigram`、`sync_error` 空；检索“实验作业”3 条（产物/事件/任务）、“校验”2 条、“论文”1 条；时间线按更新时间倒序；中断任务续跑摘要 `source=deterministic_rules`、`model_calls_made=0`、3 条规则建议。记录 `build/ui-smoke-t017/api-check.log`（仓库忽略） | 只验证元数据索引；提示词/备注/argv/输出/metadata/产物正文未入索引由测试守护，但未做内容扫描；T-017 验证时 `workspace_id` 恒为空，T-016B1 起可绑定工作区；无保留/晋升策略；Ubuntu 未验证 |
| 工作记忆与检索 UI（T-017） | Windows 通过；headless Edge CDP | 应用内浏览器本次 viewport 0×0，未取得应用内截图；headless Edge CDP 打开同一回环页面：检索标签显示“已索引 10 项（任务 2 · 事件 7 · 产物 1）”；检索“实验作业”返回 3 条；点击产物命中打开对应任务详情；中断任务续跑摘要显示规则建议与“未调用模型”；`window.confirm` 后重建成功且无 inline error；1440 视口 `scrollWidth=innerWidth=1406`，390 视口均为 390；控制台仅 favicon 404。截图 `build/ui-smoke-t017/shots/memory-panel-1440.png`、`memory-panel-390.png`，日志 `build/ui-smoke-t017/smoke.log`（仓库忽略）；后台经 `POST /api/shutdown` 停止。用户已验收（2026-12-04） | 未测试 FTS5 真实不可用路径的 UI 展示（仅单测）；应用内浏览器未取得截图；Ubuntu 未验证 |
| T-017 用户验收 | ✅ 2026-12-04 | 用户反馈“没什么问题”，验收 T-017 元数据检索 v1；`AGENTS.md` §6 基线同步为 **189 / 55**（11 文件，mypy 24） | 只验收元数据能力；完整分层记忆、内容/向量检索与保留策略未实现 |
| 分发包重建（T-017） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 按 T-017 源码重建：`dist/Harness.exe` **21,640,651 字节** SHA-256 `ef5868fc95ce62736fc20e1873dd078ecef13af326f5d578d04cb6311da9e582`；`Harness-linux-x86_64` **23,855,240 字节** SHA-256 `9ae3528b14245b6be4ee4e3f52a112995ffc547789f39951f9f2489cf2e5662b`；`.deb` **23,515,708 字节** SHA-256 `e1a023b1246ea4ff7f927e0f2c8b9550bbb20bea592d2f4cbeb85dce26aaa802`。Windows 包（端口 4278）：health/根页面/新资源 200，JS 含 `工作记忆与检索`/`memoryQuery`/`memory/timeline`/`resume-summary`，未认证 memory 401，bootstrap 后 `available=true`/trigram，创建任务后检索命中与续跑摘要规则，`--stop` 清理 runtime 与端口；日志 `build/win-package-check-t017.log`。Linux one-file `verify.sh` `health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port=39501` 并停止释放；另一轮 memory 检查通过（端口 50877）。`.deb` 解包二进制哈希与 one-file 一致并通过同一检查（端口 47111）；`dist/Harness` 同步为同一哈希。日志 `build/linux-verify-t017.log`、`linux-package-check-t017.log`、`linux-deb-check-t017.log` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名 |
| 工作区登记与探测（T-016B1） | Windows 通过；真实 Windows 本机与 WSL2；Ubuntu 原生未验证 | 临时 home `build/wsl-evidence-20261204`：登记 `windows_local` 与 `wsl2`（发行版 Ubuntu-26.04、根 `/home/chisato`）后分别探测。WSL2 返回 `reachable=true`、`root_exists=true`、`Linux x86_64`、`Ubuntu 26.04.1 LTS`、`/bin/bash`、Python 3.14.4、Git 2.53.0；Windows 本机返回 `Windows AMD64`、Python 3.13.18、Git 2.50.1.windows.1。创建任务携带 `workspace_id`，项目由工作区继承为“研究/实验作业2”，run `50cd6129…` 绑定 workspace `e61af61a…`；审计含 added/probe。证据 `build/wsl-evidence-20261204/api-evidence.json` | 只读探测；该任务当时 `run/read/write/process/desktop` 全为 false；T-016B2 后 `run=true`（见下行）；SSH 未实现；WSL 探测依赖 `wsl.exe --exec`，其他发行版未逐一验证 |
| 工作区 UI（T-016B1） | Windows 通过；headless Edge CDP | 临时 home `build/ui-smoke-t016b1/home`、端口 4285：右栏 8 标签（新建/项目/工作区/凭证/策略/模型/Gitea/检索）；工作区面板列出 WSL2 与 Windows 两项及所属项目；点击 WSL 探测显示“可达”、系统/发行版/Shell/Python/Git/根路径与能力文案“运行、读取、写入、进程、桌面未开放”；1440×960 `scrollWidth=innerWidth=1440`，无横向溢出。日志 `build/ui-smoke-t016b1/smoke.log`、截图 `workspace-panel-1440.png`（仓库忽略）；应用内浏览器本次 viewport 0×0，沿用 headless Edge 证据方式 | 未做 390 视口复验；删除确认与创建失败路径仅由前端测试覆盖；未在原生 Ubuntu 桌面验证 |
| 分发包重建（T-016B1） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 按 T-016B1 源码重建：`dist/Harness.exe` SHA-256 `4b524c332654eb55e6997b2e8abf3772caecd7cfe8e74638fba219cc2b005f0d`；`Harness-linux-x86_64`（与 `dist/Harness` 同步）SHA-256 `8c19af9c200125003c20cac75cfa087eb4c02ae3f7825f33a3b9d662694e6b17`；`.deb` SHA-256 `de5c560e5d89fb25f195c2525e47e5c4824f6172dee3db026474ccac64820417`。Windows 包（端口 4279，home `package-verify-win-t016b1-1796334459`）覆盖 health、根页面/静态资源、未认证 401、bootstrap、workspaces API、本地与真实 WSL 探测、run 绑定与 `--stop` 端口释放，日志 `build/win-verify-t016b1.log` / `win-verify-t016b1.json`。Linux one-file（端口 4287）与 `.deb` 解包二进制（端口 4288）通过同一冒烟；`dpkg-deb -I` 元数据正常，解包二进制哈希与 one-file 一致。日志 `build/linux-build-t016b1.log`、`linux-package-check-t016b1.log`、`linux-deb-info-t016b1.log`、`linux-deb-check-t016b1.log` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名 |
| 工作区执行（T-016B2） | Windows 通过；真实 Windows 本机与 WSL2 | 临时 home 与 WSL 根 `/home/chisato/harness-t016b2-*`：`windows_local` 工作区执行 Python 写入 `local.txt`；`wsl2`（Ubuntu-26.04）执行 `/usr/bin/python3 -c` 写入 `after.txt`；WSL 长睡眠动作取消后 `status=cancelled`、`stop_result=unknown`，事后 `pgrep` 未发现残留 PID；空 `workspace_id` 的旧任务仍在项目根写入 `legacy.txt`；探测能力 `run=true`、`read/write/process/desktop=false`；审计 6 条 `workspace.command` 均无 argv。源码与打包 exe 两轮一致，摘要 `build/win-verify-t016b2-source.json`、`build/win-verify-t016b2-exe.json`，日志 `build/wsl-evidence-20261204/verify-t016b2-source.log`、`verify-t016b2-exe.log` | 只验证成功、取消与旧路径；真实失败预检（`workspace_changed`/`cwd_invalid`/`executable_not_found`）仅由单测覆盖；WSL 下无法保证终止孙进程，故报告未知；SSH、文件读写、进程树与桌面未实现 |
| 工作区 UI（T-016B2） | Windows 通过；打包 exe + 应用内浏览器 | 新建任务选择工作区后项目自动继承并锁定，任务详情显示 `workspace_id`；动作面板显示 WSL 目标根 `/home/chisato/...` 与发行版 Ubuntu-26.04；真实 WSL 动作返回 `UI-WSL-OK`、退出码 0；4 张截图、0 控制台错误，后台经 `--stop` 停止并删除 WSL 临时根。证据 `build/ui-smoke-t016b2/ui-smoke.json`、`01-workspace-bound.png`…`04-wsl-succeeded.png` | 仅覆盖成功路径；失败提示与窄屏未在 UI 复验（单测覆盖部分）；Ubuntu 桌面未验证 |
| 分发包重建（T-016B2） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | 按 T-016B2 源码重建：`dist/Harness.exe` **21,665,669 字节** SHA-256 `d6d88325c5de1967cf6a414eea051d1a4976611ea8968ad9d698e54fca7079c3`；`Harness-linux-x86_64`（与 `dist/Harness` 同步）**24,058,408 字节** SHA-256 `bada4a08c24b3d8fcb0dab0d1d46d47a31f0afc73d1105e9079c7221d04583ac`；`.deb` **23,725,758 字节** SHA-256 `fb7249556bfa9927a807347a2e77b211276cd6e4c48e97370469e0df6832c6fc`。Windows 包覆盖 health、根页面/静态资源（含 `/api/workspaces` 与“工作区”文案）、未认证 401、bootstrap、`run=true` 探测、WSL 成功/取消（`stop_result=unknown`）、旧路径回归与 `--stop`，摘要 `build/win-verify-t016b2-exe.json`。Linux one-file 与 `.deb` 解包二进制覆盖 health/静态资源/401/bootstrap、本机执行写入 `linux-target.txt`、取消 `direct_child_terminated`、旧路径回归、审计无 argv 与端口释放，摘要 `build/linux-evidence-t016b2/onefile.json`、`deb.json`；日志 `build/linux-build-t016b2.log`、`linux-verify-t016b2-{onefile,deb}.log`、`linux-deb-info-t016b2.txt` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名 |
| UTF-8 | 中文标题/项目经 API 写入并用字节检查确认 UTF-8 正确 | Git Bash 控制台按 GBK 显示会乱码，属终端显示问题，不是数据问题 |
| SSH 只读与失败关闭（T-016C） | Windows 本机失败关闭、主机密钥不匹配（模拟）与代理断线通过；真实实验室主机探测/列表/读取通过；2026-12-04 用户验收 | 打包 exe 对 `127.0.0.1:1` 返回 `ssh_unreachable`、能力全 false；未授权 list 400、授权后 502；审计 failed/explicit、无 content（home `build/package-verify-win-t016c-exe-1796341889`，端口 4279）。真实主机 `bit118@10.50.84.132:7000`（根 `/data2/projectDir/vista/project1/d2l-zh`，临时 home `build/harness-t016c-live-s5hojkxp`，端口 30066）：Windows OpenSSH + ssh-agent 探测 `reachable/root_exists=true`，Ubuntu 20.04.6 LTS、Python 3.11.7、Git 2.25.1，能力 `probe/read/git=true`、`run/write/process/desktop=false`；根列表 5 个目录，子目录 25/25/26/25/1 项；授权读取 `学习笔记/00-导论讲义.md` 29,068 字节、UTF-8 14,448 字符、SHA-256 `f7b92d0f8a2a68ca3abc888b48a4b9939ae5db7bb60fa4e7363c6aa48e87226c`；未授权 read 与 `../outside.txt` 越界均为 400；全部 list/read 审计均 explicit、无 content，2 次 read 中首次 failed、修复后成功。首次读取因远程 `-rw-******` 掩码权限位解析失败，修正后回归通过。失败路径（客户端真实执行；不改服务器）：临时假 `known_hosts` 使探测返回 `ssh_host_key_mismatch`（`build/live-t016c-hostkey.json`，无传输/无正文，假私钥已删除）；本机 TCP 代理读取 16 KiB 后切断，读取返回 502 `ssh_unreachable`，审计 failed/explicit/0 字节/无正文、未自动重试（`build/live-t016c-disconnect.json`）。证据另见 `build/live-t016c-{probe-list,children,read}.json`、`build/win-verify-t016c-exe.json`；Linux one-file/`.deb` 通过同一失败关闭检查，日志 `build/linux-verify-t016c-parser-*.log` | 真实成功路径已在 UI 冒烟（仅列目录，见下行）；Git Bash 启动时 PATH 可能先命中 MSYS ssh 而无法使用 Windows ssh-agent，本次将 Windows OpenSSH 置前；主机密钥不匹配/代理断线由 API 证据覆盖，未在 UI 重复；Ubuntu 原生未复验 |
| 工作区 UI（T-016C） | Windows 通过；失败路径与真实成功路径（仅列目录）均通过；2026-12-04 用户验收 | 失败路径（源码后台 + headless Edge，home `build/ui-smoke-t016c-r4/home`、端口 4285）：SSH 表单（`127.0.0.1:1`、显式 known_hosts）登记成功；探测渲染“不可达 / `ssh_unreachable`”，根路径显示“未知”而非“不存在”，能力全未开放；点击“浏览文件”→“读取目录”出现 1 次授权确认，随后显示连接失败；1440×960 无横向溢出；截图 `build/ui-smoke-t016c-r4/ssh-panel-1440.png`。成功路径（打包 `dist/Harness.exe` SHA-256 `bf1759…`，临时 home `build/ui-smoke-t016c-r5/home`、端口 51502）：探测“可达”且读取能力可见；根目录 5 项（`mxnet`/`paddle`/`pytorch`/`tensorflow`/`学习笔记`），进入 `学习笔记` 后 1 项 `00-导论讲义.md`；两次 `window.confirm` 均显示目标/根/路径；未出现文件预览，未读取正文；1440×960 与 390×844 均 `scrollWidth=innerWidth`（390），控制台 0 error；审计 1 条 probe ok + 2 条 list explicit ok，无 content；`--stop` 后 runtime 删除、端口释放。截图 `build/ui-smoke-t016c-r5/ssh-panel-{1440,390}.png`，结果 `ui-result.json`、`ui-summary.json`、`smoke.log`（仓库忽略） | UI 只列目录，未读取文件正文；主机密钥不匹配（模拟）/代理断线由 API 证据覆盖、未在 UI 重复；删除确认仅由前端测试与既有失败路径覆盖；原生 Ubuntu 未复验 |
| 分发包重建（T-016C 解析修复） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **21,679,719 字节** SHA-256 `bf1759cea22b5e47ebfc3b10dc2316e75ad49fe41a16f3f727c5c4831773ad8b`；`Harness-linux-x86_64`（与 `dist/Harness` 同步）**23,904,904 字节** SHA-256 `47c4908ffaa5f8c4140ccbfb6075ed1df08437f37f6b238cfcd62543a9ec84e7`；`.deb` **23,566,050 字节** SHA-256 `e0846bd5540a7fdc371bf8006939786390dcee798716654d200b64f375733e67`。Windows 包验证新资源 `index-Dt-_08wS.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap、SSH 失败关闭、WSL 探测与 `--stop`；Linux one-file 标准 `verify.sh` 端口 60399、T-016C 检查端口 50339，`.deb` 标准 54085、T-016C 46583，均通过；`.deb` 解包二进制哈希与 one-file 一致。Windows 摘要 `build/win-verify-t016c-exe.json`，日志 `build/win-build-t016c-fix.log`、`build/linux-build-t016c-parser-fix.log`、`build/linux-verify-t016c-parser-*.log` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名 |
| SSH 显式命令执行（T-016D） | Windows 本机失败关闭、审计与 UI 冒烟通过；真实远程执行未运行（需用户逐次授权） | 源码与打包 exe 均验证：SSH 工作区绑定 run 后创建 `run_command` 动作，创建阶段不连接远端；批准并执行时远端预检失败，返回 **502 `ssh_unreachable`**，动作 `failed`、`pid=null`、`stdout_bytes=0`，无 `action.started` 事件，仅有 `action.failed`；审计 `workspace.command` 1 条 `phase=preflight / result=failed / error_type=ssh_unreachable`，不含 argv/content。SSH 探测对关闭端口能力全 false。WSL 探测 `run=true` 回归通过。打包 exe UI 冒烟（headless Edge，home `build/ui-smoke-t016d/home`，端口 4279）：动作面板显示 SSH 目标“UI SSH fail-closed（SSH 远端）”、无沙箱、无 TTY 与远端残留提示；填写说明后批准，执行返回错误提示“SSH 目标不可达。”，刷新后徽标“失败”、错误详情可见、未出现“本机 ssh 客户端 pid”；1440×960 与 390×844 无横向溢出，控制台 0 error。摘要 `build/win-verify-t016d-{source,exe}.json`、`build/ui-smoke-t016d/result.json`；Python **222 passed**、前端 **66 passed / 13 文件**、Ruff/mypy 通过。真实实验室主机的成功、超时与取消路径尚未执行 | 真实 SSH 目标未授权、未执行任何远程命令；远端残留进程、断线后的 UI 展示与主机密钥/认证失败的 T-016D 执行路径尚未在真实目标复验；不提供交互 shell/TTY、文件写入、进程树或自动重连 |
| 分发包重建（T-016D） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **21,682,340 字节** SHA-256 `6222c89094c5789c3f8a45d429fac57069c51b22e306dc44310d3471ec8b664e`；`dist/Harness` **24,078,976 字节** SHA-256 `44453477bc48a786932982aa36e3e742b09cf3f51c4796aa81e320de36c63e41`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`dist/harness-workbench_0.0.1_amd64.deb` **23,744,058 字节** SHA-256 `e212460fb3eb4b032a013d468f2a954b99ed43c5ce544f7cadeabdd5a1c2ae68`。三份包均验证 health、根页面新资源 `index-BbAAaYh1.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap、SSH 探测/文件失败关闭、SSH 动作预检失败关闭（无进程、无 `action.started`、审计无 argv）、WSL 探测与 `--stop` 端口释放；`.deb` 解包二进制与 one-file 同哈希并通过同一检查。摘要 `build/win-verify-t016d-{source,exe}.json`；日志 `build/linux-build-t016d.log`、`linux-verify-t016d-onefile.log`、`linux-verify-t016d-deb.log`、`linux-deb-info-t016d.txt` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名；未执行真实远程命令 |
| 只读文件工具（T-018） | Windows 通过；源码与打包 exe；真实 Windows 本机与 WSL2；2026-12-04 用户验收 | 项目工具白名单加入 `list_files`/`read_file`，模型只提议、逐次审批，文件动作同步执行且 `pid_scope=file`。本机列目录 3 项、读文件 26 字节且预览一致；真实 WSL2 根 `/tmp/harness-t018-<stamp>` 列目录/读文件与 SHA-256 一致；`.env` → `workspace_file_sensitive`，`.git/config` 与 `.git` 列目录 → `workspace_path_excluded`，`../outside.txt` → `workspace_path_outside_root`；审计 6 条、授权均为 `action_approved`、操作 list/read、结果 ok/failed、无正文；`--stop` 释放端口。Python **231 passed**、前端 **67 passed / 13 文件**、Ruff/mypy 通过。摘要 `build/win-verify-t018-{source,exe}.json`、脚本 `build/verify_win_t018.py`/`verify_linux_t018.py` | SSH 真实文件动作未执行（需逐次授权）；T-018 当时未做真实模型往返，后续 D1 真实模型验收已覆盖 `list_files`/`read_file`（见“有限自治 D1”行）；无文件写入工具、无沙箱；根内校验依赖 `realpath` 与符号链接复核，不是内容扫描 |
| 工作区 UI（T-018） | Windows 通过；打包 exe + headless Edge CDP | 临时 home `build/ui-smoke-t018/home`、端口 4279：动作面板显示“列目录：.”“读文件：notes.txt”、`Local files（Windows 本机）`、目标根、“条目 3 个”、“文件内容”与正文 `T-018 local note`；`.env` 失败项显示“该文件属于默认拒绝的密钥/凭据类别。”；Agent 面板提示包含 `list_files`/`read_file` 与“文件正文前”。1440 与 390×844 截图完成，390 视口 `scrollWidth=390`，控制台 0 error。结果 `build/ui-smoke-t018/result.json`、截图 `build/ui-smoke-t018/file-actions-{1440,full,bottom-1440,390}.png`（仓库忽略） | 仅覆盖成功列表/读取与敏感拒绝；排除目录/根外拒绝仅 API 证据；SSH 与真实模型 UI 未验证 |
| 分发包重建（T-018） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **21,700,265 字节** SHA-256 `8fcffdbc9e0d370cb0ed283f57f6f8ce205054dd3bac96f5a56cd5551b8baac1`；`dist/Harness` **24,095,408 字节** SHA-256 `bcc2c4dae0ee94afc65d328010296cb39a65a9eb6e228528258d01081a7ab284`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,760,830 字节** SHA-256 `7a8bbc08dc989c7c0478e7678e9beace438bc3d027cd471525ae74e9fca5ff06`。三份包均验证 health、新资源 `index-CB6W_BjY.js`/`index-Bp7S18zZ.css`、未认证文件接口 401、bootstrap、`--stop` 端口释放；Windows exe 另验本机与真实 WSL2 文件动作、敏感/排除/根外拒绝与审计无正文；Linux one-file 与 `.deb` 解包二进制另验本机文件动作，`.deb` 内二进制与 one-file 同哈希。日志 `build/win-build-t018.log`、`build/linux-build-t018.log`、`build/linux-verify-t018-{onefile,files,deb,debsetup}.log`、`build/linux-deb-info-t018.txt` | 未在原生 Ubuntu 桌面复验；未执行 `apt install`/卸载，桌面菜单、系统浏览器、zenity、Secret Service 未复验；产物均未签名；未执行真实 SSH 文件动作或真实模型往返 |
| 执行边界加固（T-019） | Windows 本机、真实 WSL2 与 POSIX 通过；源码/测试与打包 exe；2026-12-04 用户验收 | Windows Job Object 在启动后绑定，真实派生父子进程取消后均消失、`stop_result=process_tree_terminated`；Job 绑定失败路径回退 `direct_child_terminated`（单测）。真实 WSL2（Ubuntu 26.04）普通命令退出码/输出不变；取消、2 秒超时与后台关闭均为 `process_tree_terminated`，目标与派生子进程经 `ps`/`pgrep` 确认消失，PGID 文件删除；审计含 3 条 `process_tree_terminated`。WSL 内 POSIX 直接测试父/子均消失、`bridge_exit=-15`。打包 exe：本机与 WSL 均 `process_tree_terminated`，`local_child_gone=true`、`wsl_target_gone=true`、`wsl_child_gone=true`，事件 `process_guard=wsl_group`，端口释放。摘要 `build/win-verify-t019.json`、`build/verify-t019-wsl.json`、`build/verify-t019-posix.json`；脚本 `build/verify_win_t019.py`、`build/verify_t019_wsl_app.py`、`build/verify_t019_posix.py` | **不是沙箱**：无网络/文件系统隔离；Job 绑定在 `Popen` 返回后，极短命令可能在绑定前派生子进程；自行 `setsid` 的后代不保证捕获；WSL 依赖发行版内 `/usr/bin/python3`；正常结束后的后代清理可能终止用户有意留下的后台进程；SSH 远端仍 `unknown`，真实 SSH 终止未执行 |
| 工作区 UI（T-019） | Windows 通过；打包 exe + headless Edge CDP | 临时 home `build/ui-smoke-t019/home`、端口 4279：动作面板显示 `process_tree_terminated` 提示“已确认终止该动作的进程树；这不是沙箱边界。”、取消状态与停止详情、工作区目标与 `process_guard`；旧“只终止直接子进程”文案已不存在。9 项检查全 true；1440/full/390 截图完成，390 视口 `scrollWidth=390`，控制台 0 error。结果 `build/ui-smoke-t019/result.json`，截图 `build/ui-smoke-t019/process-tree-{1440,full,390}.png`，日志 `smoke-r2.log`（仓库忽略） | 仅覆盖 Windows 本机打包版与 headless 浏览器，未做应用内浏览器物理窗口点击；真实 SSH 远端停止与 WSL 失败路径提示未在 UI 复验 |
| 分发包重建（T-019） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **21,707,506 字节** SHA-256 `b09018212bdd121863d73fcf0e411b060b7787b2bac7a6d744b7f40e4618eb8c`；`dist/Harness` **24,101,688 字节** SHA-256 `8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`；`.deb` **23,767,654 字节** SHA-256 `78c47e7c1e035aea67f53d9634215d9286c4f43f394459e75c0ed1cdd1190629`。三份包均验证 health、新资源 `index-Bg2RU7e8.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap 与 `--stop` 端口释放；Windows exe 另验本机/WSL 进程树取消、审计与 `process_guard`；Linux one-file 与 `.deb` 解包二进制均通过标准冒烟。日志 `build/win-build-t019-r2.log`、`build/win-verify-t019-r2.log`、`build/linux-build-t019-r2.log`、`build/linux-verify-t019-r2.log`、`build/linux-deb-verify-t019.log` | `dist/Harness-linux-x86_64` 已于 2026-12-04 文档整理时同步为 T-019 one-file（24,101,688 字节，同哈希）；未在原生 Ubuntu 桌面复验；未 `apt install`/卸载；产物未签名；未执行真实 SSH 目标终止 |
| 有限自治 D1（T-020） | Windows 通过；单测与打包 exe；2026-12-04 真实模型验收并由用户验收，T-020 `Done` | 单次 run 只读授权绑定 `list_files`/`read_file`：自动批准执行并继续，事件标明 `approval_source=grant`/`grant_id`；`run_command` 保持 `pending_approval`；撤回会取消待批准/已批准与只读动作并写 `agent.grant_revoked`/`agent.cancelled`；墙钟（含审批等待，最长 900 秒）与步数为硬闸，过期写 `agent.grant_expired`；`local_only`、无工作区、未启用工具均拒绝签发；后台重启使活动授权失效；`GET /api/usage` 从事件派生分类台账，缺失 usage 记未知不估算，未知 `data_class` 422。**真实模型验收（打包 exe + Qoder 应用内浏览器，真实 DeepSeek `deepseek-chat`，专用项目/工作区，策略仅放行该模型与 `prompt/metadata/code/logs`）**：Run A 只读 `list_files`/`read_file` 自动批准执行并继续（`approval_source=grant`），`run_command` 保持待批准，UI 撤销后待批准命令与循环立即取消，台账 3 次调用 / 4,632 tokens；Run B 墙钟 20 秒在等待批准时到期，grant `expired`、动作取消、循环 `grant_expired`；Run C `max_steps=2` 触发 `limit_reached`/`limit_steps`；Run D 授权生效时 `run_command` 仍需人工批准（`approval_source=manual`、`grant_id` 空）并执行成功（exit 0、stdout `D1-MANUAL-OK`、`process_guard=windows_job`），继续循环后 `completed`（2 步 / 2,643 tokens），grant 以 `completed` 结束；审计 grant 记录无密钥、提示词、stdout 或运行时 token。证据 `build/d1-acceptance-evidence/`（仓库忽略）。Python **244 passed / 1 skipped**、前端 **75 passed / 14 文件**、Ruff/mypy 26 文件通过 | 真实模型验收仅覆盖本机 Windows 工作区与 `deepseek-chat`，未覆盖 WSL2/SSH 自治运行、OpenAI 适配器与供应商错误路径；台账真实供应商 usage 仅核对本次 4 个 run 的少量调用；撤回时正在运行的 `run_command` 按 TDR-020 §6.2 未定义、保持原语义；D2 已于 2026-12-05 验收，D3–D5 未开始 |
| 有限自治与台账 UI（T-020 D1） | Windows 通过；打包 exe + headless Edge CDP；合成事件非真实模型 | 临时 home `build/ui-smoke-t020/home`、端口 4279：启动后注入合成循环与 `model.requested`/`responded`，页面显示“只读授权生效中”、`list_files、read_file`、倒计时与撤销按钮；Token 台账显示“调用 1”、`1,000` token、`read_file` 与 `code`；UI 撤销后显示“只读授权已撤销”、结束原因与“已取消”，事件新增 `agent.grant_revoked`/`agent.cancelled`，审计新增 `agent.grant_revoked`；390 视口 `scrollWidth=390`，控制台 0 error。结果 `build/ui-smoke-t020/result.json`、截图 `grant-revoked-{1440,390}.png`、日志 `smoke.log`（仓库忽略） | 合成循环与事件由脚本注入，**不是真实模型往返**；仅覆盖前台授权/撤销/台账展示，未覆盖过期提示与后台看门狗在 UI 的实时表现 |
| 分发包重建（T-020 D1） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **21,730,585 字节** SHA-256 `687024a563e6ca8bb54cc2b5ebbfec1d6f003516c2549f30548dda6afbdc632a`；`dist/Harness` **24,126,408 字节** SHA-256 `f455dc61518e28789c101bda80b1498a12a5c1be084769c392a0d91b7fc2ab4b`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,791,252 字节** SHA-256 `7008fbb82c0acbcc097942c7362b57649aa30eb26ac9c0e2cb5fe3609f2fbaf6`。三份包均验证 health、新资源 `index-DqhVeCmY.js`/`index-Cf_-rroc.css`、未认证 401、bootstrap 与 `--stop` 端口释放；Windows exe 另验空台账 200、未知 `data_class` 422 与 `run_limit=500`；Linux one-file 与 `.deb` 解包二进制通过标准 `verify.sh`。摘要 `build/win-verify-t020.json`；日志 `build/win-verify-t020.log`、`build/linux-build-t020.log`、`build/linux-verify-t020-{onefile,deb}.log` | 未在原生 Ubuntu 桌面复验；未 `apt install`/卸载；产物未签名；未在包内执行真实模型 D1 循环 |
| 本机目录选择（T-022A） | Windows 打包 exe 与源码单测通过；真实人工点击未验证 | 认证 `POST /api/system/pick-directory` 启动短命子进程显示系统对话框，结果经临时 JSON 回传并校验为存在的绝对目录（≤1000 字符、拒绝相对/不存在/NUL 与控制字符）；忙 409、超时 504、不可用 501、失败 500、取消返回空路径；一次仅一个对话框；前端项目根与 `windows_local` 工作区根显示“浏览…”并自动填名（名称截断 200/100），WSL2/SSH 不显示；所选路径不写事件/审计。新增 14 项 Python 测试（picker 13 + desktop 分发 1）覆盖鉴权 401、成功/取消、忙、超时、不可用、畸形结果、CLI 短路与缺参数；前端新增项目面板 4 项与工作区回填断言。打包版 `Harness.exe --pick-directory` 子进程保持存活 6 秒且未提前写错误结果，证明对话框已启动；**未由人实际点击选择或取消**，证据 `build/ui-smoke-t022/picker-child.json` | 仅验证对话框启动，不验证人工交互；Linux 仅实现 zenity 分支并单测，未在真实桌面验证；未做目录浏览/列表；不保证所有 Windows 主题/缩放下的对话框外观 |
| 打包 UI 冒烟（T-022A） | 通过；打包 exe + headless Edge CDP | 临时 home `build/ui-smoke-t022/home`：打开“项目”标签，仅 stub `/api/system/pick-directory` 返回 `F:\linux\Documents\实验`，点击“浏览…”后根路径回填、名称自动填“实验”；1440 与 390 截图完成，390 视口 `scrollWidth=390` 无横向溢出，控制台 0 error。结果 `build/ui-smoke-t022/result.json`，截图 `picker-1440.png`、`picker-390.png`，日志 `smoke.log`（仓库忽略） | 仅覆盖 Windows 本机打包版与 headless 浏览器；选择接口被 stub，未打开真实系统对话框；WSL2/SSH 仅组件测试覆盖“不显示浏览按钮” |
| 分发包重建（T-022A） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **24,720,777 字节** SHA-256 `1c76c9f080942403cb5779db60d87cb3e0d1ce347872d0c8c42783d9ca5c58de`；`dist/Harness` **24,135,832 字节** SHA-256 `08d7709729e6c8cd874844abd6b868cccb10f3ed71812f7b9098fe608ae5a2f8`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,802,334 字节** SHA-256 `4dc3ee814fa4f7fb98059e05d69c4f3ceae221aaf337713b0119763d77c5b777`。三份包均验证 health、新资源 `index-ybol4uqO.js`/`index-CW5LsCU4.css`、未认证 401、bootstrap 与 `--stop` 端口释放；Windows exe 另验 picker 未认证 401、空台账 200；Linux one-file 与 `.deb` 解包二进制通过标准 `verify.sh`。构建日志 `build/win-build-t022.log`、`build/linux-build-t022.log`；验证 `build/win-verify-t022.{log,json}`、`build/linux-verify-t022-{onefile,deb}.log` | 未在原生 Ubuntu 桌面复验；未 `apt install`/卸载；产物未签名；Linux zenity 选择器未在真实桌面验证；exe 体积因打包 Tcl/Tk 增加约 3 MB |
| 策略可视化编辑（T-022B） | Windows 打包 exe 与源码测试通过；真实人工视觉复核未做 | 认证 `POST /api/policies/preview` 与 `POST /api/policies`：表单生成规范化 TOML 与统一 diff；保存要求先预览且表单变更使预览失效；未知字段/重复项/非法日期 422；现有文件存在校验问题时拒绝预览/保存 409（不覆盖未知内容）；12 位 SHA-256 指纹乐观并发（不一致 409）；旧文件备份 `policies.toml.<UTC>.bak`；临时文件 + `fsync` + `os.replace` 原子写入；`policy.updated` 审计（`source=ui`、前后指纹、备份名），审计失败回滚；`local_only` 云字段显式拒绝；手工编辑仍合法，`CloudEgressGate` 每次读取文件即时生效。新增 12 项 Python 测试（预览/差异、校验拒绝、创建+审计、备份、过期指纹、坏文件、审计回滚、401）与 3 项前端测试 | 未做真实人工点击编辑的视觉复核（随 T-014）；Linux 包仅标准冒烟；无策略版本历史/回滚与项目删除 |
| 打包 UI 冒烟（T-022B） | 通过；打包 exe + headless Edge CDP | 临时 home `build/ui-smoke-t022b/home`、端口 4279：在“策略”标签新建 `smoke-policy`（`local_only`），预览后保存，列表刷新显示“仅本地”；策略文件包含 `[projects."smoke-policy"]` 与 `mode = "local_only"`，首次创建无备份；审计恰 1 条 `policy.updated`（`project=smoke-policy`、`source=ui`、`backup=null`）；1440 与 390 截图完成，390 视口 `scrollWidth=390`，控制台 0 error；`--stop` 返回 0。结果 `build/ui-smoke-t022b/result.json`，截图 `policy-1440.png`、`policy-390.png` | 仅覆盖新建 `local_only` 项目；编辑已有项目、备份与 409 冲突由单测覆盖；未由人实际点击完成视觉效果复核 |
| 分发包重建（T-022B） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **24,732,666 字节** SHA-256 `3d082e96b574631c937eeacc5fcf40f96ebc6278abe9c7e49ed4ac3e278e245f`；`dist/Harness` **24,147,608 字节** SHA-256 `29504c776e69598248e43c6b97408693ae06396f38b535d732851b97a25e8303`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,812,004 字节** SHA-256 `85089778c1ddbcf8fe6c7a9348a73396d28b7bb39f945573841237cf25abbf98`。Windows 包覆盖 health、新资源 `index-CmEeFJ-4.js`/`index-2RN4rOuD.css`、未认证 picker 401、空台账 200、bootstrap 与 `--stop`；Linux one-file 与 `.deb` 解包二进制通过标准 `verify.sh`（health/静态资源/401/bootstrap/`--stop` 端口释放），`.deb` 内二进制与 one-file 同哈希。日志 `build/win-build-t022b.log`、`build/win-verify-t022b.{log,json}`、`build/linux-build-t022b.log`、`build/linux-verify-t022b-{onefile,deb}.log`、`build/linux-deb-info-t022b.txt` | 未在原生 Ubuntu 桌面复验；未 `apt install`/卸载；产物未签名；Linux zenity 选择器未在真实桌面验证 |
| 分发包重建（T-021 D2） | Windows 本机与 WSL Ubuntu 重建/冒烟通过；原生未复验 | `dist/Harness.exe` **24,749,080 字节** SHA-256 `d987fd7893fb2f417a2248c60752b85e97825fb2c7f1a18c9f4d83b4df98ce9f`；`dist/Harness` **24,167,152 字节** SHA-256 `f63c6ddc9f36da016a9a65e2978569c367c58fcf0370ec47a5b234589ba004a1`（同步副本 `dist/Harness-linux-x86_64` 同哈希）；`.deb` **23,833,136 字节** SHA-256 `163d93ecb2d2337b3b53c7c1399aceb126ac9402a308f07d63218cb72c6edb82`。Windows 包覆盖 health、根页面与 `index-CmEeFJ-4.js`/`index-2RN4rOuD.css`、未认证 `/api/runs`/`/api/usage` 与委派 GET/POST 401、认证后缺失父任务与缺失委派 404、空台账、bootstrap 与 `--stop` 端口释放；Linux one-file 与 `.deb` 解包二进制通过标准 `verify.sh`（health/静态资源/401/bootstrap/`--stop` 端口释放），`.deb` 内二进制与 one-file 同哈希。日志 `build/win-build-t021d2.log`、`build/win-verify-t021d2.{log,json}`、`build/linux-build-t021d2.log`、`build/linux-verify-t021d2-{onefile,deb}.log` | 未在原生 Ubuntu 桌面复验；未 `apt install`/卸载；产物未签名；D2 无 UI 入口，未做委派 UI 冒烟；未用真实模型发起委派 |
| 仓库复检 | 最新提交 `cd44439`（TDR-020 骨架）；T-019 实现已提交 `b1364d3` 并由用户验收；当前工作区为 2026-12-04 文档整理、T-020 D1 验收记录、T-022A/T-022B 实现与 T-021 D2 实现（含三份分包重建），**尚未提交、未推送**；T-022/T-014 已由用户复核，T-021 D2 待验收；真实远程 SSH 文件/命令执行未授权 | `git status --short --branch`、`git log -2 --oneline`（2026-12-04） |

## 3. 环境事实（本机）

| 项目 | 值 |
|---|---|
| OS | Windows 11 10.0.26100，x64 |
| Shell | Git Bash |
| 系统 Python | 3.14.7 |
| Anaconda | 26.10.0，base Python 3.13.18 |
| 项目环境 | `.venv`，由 Anaconda base 创建，Python 3.13.18 |
| WSL（T-013 构建/冒烟） | Ubuntu **26.04.1 LTS**，x86_64，Python **3.14.4**，内核 6.18.33.2-microsoft-standard-WSL2；构建 venv `/home/chisato/harness-build-src/.venv-linux`（PyInstaller 6.22.3）；WSL 缺 `ensurepip`/`python3-venv`，sudo 需交互密码，pip 经 `get-pip.py` 引导 |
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
| 任务登记与恢复 | ✅ 基础 | 创建、列出、读取、状态流转；`interrupted` 状态；启动时中断检测；事件源检查点与最新检查点恢复；按任务 ID 或 `?run=` 接回 | 无取消；不探活外部进程、不重放/重试；仅最新检查点，无分支/回滚；Ubuntu 未验证 |
| 事件日志 | ✅ | 每任务 JSONL、fsync、行号即 seq、损坏行显式报错；检查点事件严格解析，非法事件显式失败 | 单进程写入；无跨进程锁；无日志轮转 |
| SSE | ✅ 基础 | `after` 回放、断线自动重连 | 未处理 `Last-Event-ID`；客户端按 seq 去重 |
| 产物 | ✅ 基础 | SHA-256 内容寻址、去重、base64 上传、下载 | 无大文件流式上传；无保留策略 |
| Web UI | ✅ 基础（T-017/T-022/T-014 已验收；T-015C 真实写已完成，待用户验收） | React 19 + TypeScript 5.9 + Vite 7；任务列表、创建、状态更新、事件时间线、人工备注、SSE 实时追加、模型凭证、数据出机策略展示、检查与可视化编辑（T-022B：表单生成 TOML、差异预览、原子保存、时间戳备份、指纹冲突 409、`policy.updated` 审计）、模型探测与真实调用面板（回复/usage/延迟/request id/错误）、检查点面板与恢复确认表单、项目登记与动作面板（提议/批准/拒绝/执行/取消、结果与产物链接，T-018 起含列目录/读文件与文件预览，T-019 起显示停止结果与 `process_guard`）、Agent 循环面板（启动、transcript、工具结果、继续与取消、D1 只读授权开关/倒计时/撤销）、Token 台账折叠面板（汇总、未完整性提示与项目/模型/工具/数据类别表）、Gitea 面板（连接状态、仓库、分支、提交、开放 PR/Issue、本机工作区与克隆表单）、工作区面板（登记、列表、只读探测、删除与能力矩阵、任务与动作的执行目标展示）、项目/工作区根“浏览…”原生目录选择（T-022A，仅项目根与 `windows_local`；WSL2/SSH 手工输入）、检索面板（索引状态、关键词检索、项目时间线、续跑摘要与重建）、全宽代码工作区（fetch/pull/变更/diff、分支创建、逐文件提交、推送与 PR 创建）、`?run=` 深链与按任务 ID 接回、401 引导与失败重试；T-014 起为三栏工作台（任务导航 / 详情 / 运行控制），右栏八标签，语义 token 与系统/手动明暗主题，检查点/执行区可折叠，`≤1120px` 抽屉、`≤820px` 单列；1440/1024/390 视口实测无横向溢出 | T-017 检索面板已由用户验收（2026-12-04）；T-016B1/B2 工作区面板、绑定与目标展示已由用户批准（2026-12-04）；**T-014 与 T-022 已由用户完成视觉/交互复核（2026-12-04）**；T-015C 写操作 UI 已用于真实 push/PR，待用户验收；T-014/T-017 截图由 headless Edge CDP 生成（应用内浏览器本次 viewport 0x0），未取得应用内截图；真实浏览器 E2E 未自动化；Ubuntu 未单独复验 |
| 前端工程 | ✅ 基础 | `frontend/` 源码 + `src/harness/web` 构建产物；Vitest **83 项**（15 文件）；tsc strict；资源带内容哈希 | `npm run dev` 未配置 API 代理；Node 升级需重新验证依赖约束 |
| 本机易用性 v1（T-022） | ✅ 已实现并由用户复核（2026-12-04，`Done`） | T-022A 原生目录选择：认证 `POST /api/system/pick-directory`；子进程系统对话框；路径校验、取消/忙/超时/不可用显式映射；前端项目根与 `windows_local` 工作区根“浏览…”与自动命名；不写事件/审计。T-022B 策略可视化编辑：认证预览/保存接口；表单生成规范化 TOML 与统一差异；现有文件校验问题拒绝覆盖；时间戳备份、原子写入、12 位指纹乐观并发（409）、`policy.updated` 审计与审计失败回滚；手工编辑仍合法。三份分发包重建并复验，打包 UI 冒烟通过。TDR-021 已 `Accepted` | **代理未复验真实人工点击选择/取消**（仅验证打包版对话框子进程启动）；Linux zenity 未在真实桌面验证；用户 2026-12-04 完成视觉复核但未逐项留证；无策略版本历史/回滚与项目删除 |
| 子代理委派 D2（T-021） | ✅ 2026-12-05 用户验收（反馈“T-021 D2验收无误”），D2 `Done` | 用户显式 API `POST /api/runs/{parent_run_id}/delegations` 发起串行单子代理；子代理是一等 run，继承项目/工作区，metadata 携带 `parent_run_id`/`delegation_id`/成员序号，可按 ID 接回；父任务同时最多 1 个活动委派，深度 1，子代理再委派 422；父 JSONL 写 `delegation.started`/`member_started`/`member_ended`/`ended`；后台重启写 `delegation.interrupted(reason=backend_restart)` 与成员中断，子循环置 `interrupted` 并取消待批准动作；台账记录预算 12 步/900 秒（D3 才执行）、成员 loop/grant、tokens、`usage_unknown`、duration、失败位置；事件、台账与记忆索引预留 `task_id`/`owner`/`depends_on`/`ready` 且 v1 恒空；事件与审计不含提示词/回复/argv/密钥。新增 7 项测试；回归 **277 passed / 1 skipped**、mypy 29 源文件、Ruff 通过；三份分发包已重建并冒烟（Windows exe 验委派路由 401/404） | **未用真实模型发起委派**；无 UI 入口（D4）；无并行、树级预算执行、会话树终止（D3）；子 run 的 `run.status` 不随委派自动完成；重启后父/子 run 按 T-006 标 `interrupted`，需用户显式重启；D2 未覆盖 WSL2/SSH 子代理 |
| 凭证存储 | ✅ Windows 基础 | OS 凭证库（`harness:<provider>:<profile>`）、本机 UI 保存/轮换/删除、掩码与指纹、审计不含密钥、fail closed | Ubuntu/Secret Service 未验证；CI 临时环境变量 key 路径未实现；无凭证使用历史/轮换记录 |
| 模型适配 | ✅ Windows 基础 | 固定 provider 注册表（`deepseek`、`openai`）；任务级 `POST /api/runs/{run_id}/model/chat`；发送前强制 `CloudEgressGate`（提示词恒按 `prompt` 检查）；拒绝时不读密钥不发请求；事件只记录模型、参数、usage、延迟、request id 与错误；探测写 `model.probe` 审计；Windows 真实 DeepSeek 调用与 400 错误路径已验证；T-011 起支持 OpenAI 兼容 `tools` / `tool_calls`（真实 DeepSeek 工具调用已验证） | OpenAI 真实调用与工具调用未验证；Ubuntu 未验证；无流式、多轮自由对话、响应持久化、重试、代理与成本控制 |
| Agent 循环 / 工具 | ✅ 基础 + D1 真实模型验收（T-011/T-018 已验收；T-020 D1 已实现并由用户 2026-12-04 验收，`Done`） | 模型只能按项目白名单提议至多一个工具调用（`run_command`、`list_files`、`read_file`）；默认创建待批准动作并人工推进；D1 起若本轮启用只读授权，`list_files`/`read_file` 自动批准执行并自动继续，`run_command` 仍逐次批准；回填 stdout/stderr 前 2 KiB、列目录条目与文件正文前 16 KiB；文件结果加 `logs`+`metadata`，`read_file` 另加 `code`，每步都经过策略；步数 1–12 与墙钟（最长 900 秒，含审批等待）为硬闸，总 token 1–200000 为软闸；供应商未报 usage 记 `usage_unknown` 且不估算；撤回即时取消待批准/已批准与只读动作；后台重启使活动授权失效且不重放；`GET /api/usage` 派生分类台账（项目/任务/模型/工具/数据类别）。T-011 真实模型与 UI 两轮循环已验证；D1 已于 2026-12-04 完成 4 个真实 `deepseek-chat` run（只读自动与撤回、墙钟过期、步数硬闸、命令人工审批，证据 `build/d1-acceptance-evidence/`） | 仍不是完整自主 Agent：无多工具/并行工具、文件写入、流式、循环分支/回滚、成本/价格换算；D1 令牌预算仅靠步数硬闸与 tokens 软闸；撤回时正在运行的 `run_command` 语义未定义（TDR-020 §6.2）；transcript 存 SQLite，无保留策略与内容扫描；D1 真实模型运行已覆盖 `list_files`/`read_file` 往返，但 WSL2/SSH 自治运行与 OpenAI 工具调用未验证；D2 已验收（无 UI/并行/树级预算），D3–D5 未开始 |
| 分类 Token 台账（T-020 D1） | ⚠️ 代理侧通过；2026-12-04 真实供应商 usage 已核对并随 T-020 用户验收 | `GET /api/usage` 从追加式事件日志派生：配对 `model.requested` 与 `model.responded`/`model.failed`，按项目/任务/模型/工具/数据类别聚合调用数、已知/未知 usage、token、失败、未决与延迟；工具归属来自 `agent.tool_proposed`；缺失 usage 记 `usage_unknown` 且不估算，未决调用显式列入问题；支持 project/run_id/model/tool/data_class 过滤与 run_limit 1–500；台账为只读投影，事件日志仍是事实源；UI 显示汇总、未完整性提示与四张分类表。2026-12-04 真实模型 D1 验收的 4 个 run 均从供应商 usage 正确入账（如 Run A 3 次调用 / 4,632 tokens、Run D 2 次 / 2,643 tokens，未知 0、未决 0） | 只读本机事件日志，无价格/成本换算、无跨机器汇总、无保留策略；工具归属依赖同一步的 `agent.tool_proposed`，缺事件时归为无工具；真实供应商 usage 只核对本次少量调用；Ubuntu 未验证 |
| 项目级数据边界（T-012 验收 B） | ✅ Windows 本机验收通过（2026-12-02 用户验收） | 真实 `BITONE - dev` 项目根仅作为元数据登记，策略 `local_only`；预检、真实模型调用与 Agent 循环首步均被 403 / `egress_blocked` 拒绝；不读密钥、不发请求、不创建动作；3 条 `egress.blocked` 审计不含正文；事件无提示词/工具输出 | 只验证了标签级策略，不做内容扫描；跨项目记忆尚未实现，未来实现时必须复用同一策略门；BITONE 内容未读取；Ubuntu 未验证 |
| 数据出机策略 | ✅ Windows 基础 | 本机 `policies.toml`；未配置默认拒绝；`local_only` 禁止云模型；`cloud_allowed` 精确模型与数据类别白名单；发送前 `CloudEgressGate`；允许/拒绝写入 `audit.jsonl`；审计失败按拒绝处理；只读 UI 与检查表单；T-003 真实调用已强制经过同一检查，拒绝时 403 且不读密钥；T-018 文件工具续跑将列目录结果标为 `logs`/`metadata`，读文件另标 `code`，发送前仍走同一检查 | 数据类别由调用方声明，无内容扫描；策略文件依赖 OS 用户账户；无逐次发送确认；Ubuntu 未验证 |
| 跨模型续跑验收 | ✅ 本机验收（T-005） | 同一 run 内记录外部实验命令的计划、失败、换模型分析、同命令修复复跑与续跑摘要；输入哈希、工具版本、事件、审计、产物可追溯 | 命令由验收驱动执行，Harness 不执行命令；无自动恢复/重试；仅本次实验项目；OpenAI/Ubuntu 未验证 |
| 检查点与恢复（T-006） | ✅ Windows 本机验收通过（用户已验收关闭，`8a8a711`） | 后台启动把残留 `running` 标为 `interrupted` 并写事件；检查点存为 `run.checkpoint`；恢复只接受最新检查点、已核实外部状态与非空依据；绕过恢复接口直接 PATCH `running` 返回 409；`?run=` 与任务 ID 接回；真实进程重启与 UI 恢复均已实测 | 不探活外部进程、不自动重放/重试、不校验产物；仅最新检查点，无分支/回滚/删除；Ubuntu 未验证 |
| 本机动作运行时（T-010） | ✅ Windows 本机验收通过（用户已验收，`6922979`） | 项目根登记（`home/projects.json` 严格校验）；`run_command` 工具白名单；提议不执行，逐次审批后单独执行；cwd 与相对可执行文件限制在项目根；裸命令 `shutil.which`；argv 已知密钥形态拒绝；策略预检；超时/取消只终止直接子进程；stdout/stderr 各 1 MiB 上限并保存为内容寻址产物；重启把 `running` 动作标为 `interrupted` 且不重放；真实 API、强杀重启与 UI 验收通过 | **不是沙箱**：当前 Windows 用户权限，可读写项目根外文件并自行联网；无网络/资源隔离；超时/取消不保证终止孙进程；argv 密钥检查只是形态启发，输出不扫描；无自动重试；Ubuntu 未验证 |
| Gitea 集成（T-015A/B 已验收；T-015C 真实远端写 2026-12-05 成功，待验收） | ⚠️ T-015A/B 已实机验收；T-015C 本机写操作与 UI 冒烟通过；真实 push/PR 已通过（PR #2 open） | 固定 `http://127.0.0.1:13000`，不管理 SSH 隧道；令牌从 OS 凭证库 `harness:gitea:lab` 读取，只在 `Authorization` 头发送；`/api/gitea/status` 与仓库/分支/提交/开放 PR/Issue 只读接口；无令牌时 200/`configured=false` 且不访问网络；401/403、404、不可达、请求超时、畸形响应均显式分级，令牌不回显；T-015B 新增克隆、本机工作区状态/变更/diff、fetch 与 `pull --ff-only`，脏工作区/detached/非快进一律 409；T-015C 新增写上下文、从显式基线创建分支、逐文件提交（本机身份、拒绝预暂存/未知/忽略/冲突路径）、确认后 push（不 force、不推标签）与创建 PR（只创建，不合并/批准/删除），默认/受保护分支在提交与推送前由 Gitea API 复核；每次 push/PR 写本地审计，审计失败则取消远程写。真实 Gitea 28.4.0 克隆 `RZTL/pilot-sandbox`、fetch、干净 pull、脏工作区拒绝 18/18 通过；`RZTL/RZTL` 详情超时已修复为精简提交请求（约 0.5 秒）；T-015C UI 冒烟用真实回环 Gitea 创建功能分支并提交本机文件成功；2026-12-05 通过内置浏览器完成真实远端 push（`[new branch]`，远端提交 `42aee23…`）与 PR #2 创建（open，base `main`，`mergeable=true`），审计无令牌，未合并/批准/删除 | 待用户验收；受保护分支远端拒绝、PR 审批规则、原生 Ubuntu 包内 Gitea 操作未验证；最小权限令牌与轮换流程未验证；首次 403 被 UI 误报“无法连接”的匹配顺序缺陷待修 |
| 工作区 / 远程执行 | ⚠️ 登记/探测 + 本机/WSL2 执行（T-016B1/B2 已验收）+ SSH 只读（T-016C 已验收）+ SSH 显式执行（T-016D 已验收；失败关闭/三份分包通过，真实远程未执行）+ 只读文件工具（T-018 已验收）+ 进程树终止（T-019 已实现，真实三端/三份分包/UI 通过，待验收） | `home/workspaces.json` 严格注册表（version 2，兼容 v1）；`windows_local`、`wsl2` 与 `ssh_remote` 登记、列表、详情、删除；Windows/WSL2 只读探测系统/架构/发行版/Shell/Python/Git/根路径；审计 added/removed/probe；`run.workspace_id` 与项目继承；`run_command` 按工作区路由（空 id 保持项目根），WSL2 使用显式 `wsl.exe -d <发行版> --cd <POSIX 目录> --exec <绝对可执行文件>`、无 shell，预检/结束写 `workspace.command` 审计且不含 argv；T-018 的 `list_files`/`read_file` 动作在 `windows_local`/`wsl2` 同步执行（`pid_scope=file`），真实 WSL2 列目录/读文件通过，SSH 复用 SFTP 通道但未对真实远端执行；SSH 使用系统 OpenSSH/SFTP、严格主机密钥、显式 known_hosts、`BatchMode=yes`、单次尝试，探测 + 逐次授权的目录列表/UTF-8 文本读取，`readlink -f` 符号链接二次校验，审计 `workspace.transfer`；T-016D SSH `run_command` 在批准后执行固定只读预检（远端 cwd/可执行文件、根内二次校验），以单引号转义的显式 argv 经 `/bin/sh -c` 运行，取消/超时只终止本机 ssh 并报告远端未知；前端「工作区」面板与动作目标展示，SSH 每次列目录/读文件需确认。真实 WSL Ubuntu 26.04.1 执行/取消与文件读取、Windows 本机执行与文件读取、Windows/Linux 包内 SSH 探测/文件/动作失败关闭通过；T-019 在 Windows 本机用 Job Object、WSL2 用包装器/PGID/kill 脚本确认终止进程组，真实取消/超时/后台关闭均记录 `process_tree_terminated`，POSIX 进程组测试通过，SSH 仍只终止本机客户端并报告 `unknown` | **文件写入、SSH 真实远程文件动作与成功执行、远端写、桌面未实现/未验证**；失败预检（`workspace_changed`/`cwd_invalid`/`executable_not_found`）仅单测覆盖；进程树终止**不是沙箱**，存在 Job 绑定竞态与 `setsid` 逃逸，SSH 远端仍可能残留；SSH 真实实验室主机的探测/列表/UTF-8 读取、主机密钥不匹配（临时 known_hosts 模拟）与代理断线失败关闭、真实成功路径 1440/390 UI 冒烟（仅列目录）均已通过；T-016D 真实远程命令、超时/取消与 UI 成功路径未执行；T-018 SSH 文件动作与真实模型往返未执行；无环境快照、无文件映射；原生 Ubuntu 未验证 |
| 只读文件工具 v0（T-018） | ✅ 本机与真实 WSL2 通过；SSH 未执行；2026-12-04 用户验收 | 项目白名单 `list_files`/`read_file`；模型提议、逐次审批、同步执行（`pid_scope=file`）；列目录最多 200 项并排除 `.git`/`.venv`/`node_modules`/`__pycache__`；读文件仅 UTF-8、最多 256 KiB；`realpath` 根内与符号链接复核；拒绝敏感名、排除目录、根外路径与不存在路径；结果存内容寻址产物，Agent 续跑只回填有界预览（文件正文前 16 KiB），`read_file` 结果加 `code` 数据类；审计只记路径/操作/结果/授权来源。Windows 源码与 exe、Linux one-file 与 `.deb` 解包二进制均完成本机动作；真实 WSL2 列目录/读文件通过；UI 冒烟通过 | 真实 SSH 文件动作未执行（需逐次授权）；T-018 当时未做真实模型往返，后续 D1 真实模型验收已覆盖 `list_files`/`read_file`；只有读取，无写入/复制/搜索/内容扫描；拒绝按名称与目录，不是沙箱；原生 Ubuntu 未验证 |
| 分层记忆 / 检索（T-017） | ✅ 元数据检索 v1（2026-12-04 用户验收） | 派生 SQLite FTS5（trigram）索引 `data/memory.db`：任务标题、白名单事件摘要与产物名；项目时间线；确定性续跑摘要（固定规则、0 模型调用、不出机）；按 `memory_cursor` 增量同步，可删除重建；FTS5 不可用时显式 `available=false`/503 且不阻塞启动；前端「检索」标签；T-016B1 起 `workspace_id` 可由工作区绑定写入，索引文档同步携带 | **只有元数据**：不索引文件内容、提示词、备注、argv、输出、metadata 或产物正文；无向量/云嵌入；无偏好、项目事实、经验晋升；无保留策略；跨 workspace 检索未实现；Ubuntu 未验证；完整分层记忆未实现 |
| Python CLI 启动器 | ✅ 基础 | 复用健康后台；PID + `/api/health` + `started_at` 校验；清理过期/损坏 `runtime.json`；`launcher.lock` + `backend.lock` 单实例保护；后台日志落盘；自动打开系统浏览器已由启动器命令实测；复用健康后台时打印已在运行；`--stop` 读取并校验 `runtime.json`，用 Bearer 令牌请求优雅停止并等待 PID 退出，拒绝强制结束 | 无托盘；`--stop` 遇到损坏清单或“PID 存活但健康失败”会拒绝处理；打包版重复启动弹窗与停止入口已由用户验收；Ubuntu 原生未验证 |
| 桌面打包（Windows） | ✅ Windows 本机验收通过（T-008，2026-12-02） | PyInstaller 6.22.3 one-file `dist\Harness.exe`；冻结态以 `--backend` 复用同一可执行文件启动后台；静态 Web 资产与 keyring 元数据随包；`PYINSTALLER_RESET_ENVIRONMENT=1` 让后台独立解压；health、根页面、静态资源、bootstrap、重复启动复用与过期恢复已实测；重复启动用 Windows `MessageBoxW` 提示，非 Windows 回退控制台，`--no-browser` 不弹窗；工作台顶栏“停止后台”二次确认后调用 `POST /api/shutdown`（需会话），响应后 uvicorn 优雅退出，UI 显示“Harness 已停止”；`dist\Harness.exe --stop` 已在打包版实测，进程、端口与 `runtime.json` 均清理 | 未签名、无安装器/自动更新/托盘；控制台窗口短暂出现；Anaconda `Library/bin` DLL 白名单需随环境升级复核；弹窗与停止入口已由用户验收；Ubuntu 未验证 |
| 桌面打包（Ubuntu 26.04） | ⚠️ WSL 构建与无头/UI 冒烟通过；原生未验证 | `packaging/linux/`：one-file `Harness` 与 `harness-workbench` `.deb`（`/opt/harness/Harness`、`/usr/bin/harness` 符号链接、`.desktop`、SVG 图标、README）；Linux 通知经 `zenity --info`，无 zenity 时回退控制台；`build.sh` 仅限 Linux，缺 pip 时自动引导；`verify.sh` 覆盖 health/根页面/静态资源/未认证 401/bootstrap 303/`--stop`/端口释放。WSL 26.04.1 实测通过，`.deb` 解包后的二进制也已实测；产物已复制到 `dist/` 并校验哈希 | 未在原生 Ubuntu 桌面验证；`apt install`/卸载、桌面菜单、系统浏览器、zenity 实际弹窗、Secret Service 凭证库、真实模型调用均未实测；未签名；WSL 结果不能替代原生验收；不得宣称已支持 Ubuntu |
| Bifrost 桥接 | ❌ | — | 未接 stdio MCP |
| Windows 桌面 / Ubuntu | ✅ 两个平台均由用户完成整体验收（Ubuntu 2026-12-02 反馈）；T-014 后分发包已重建 | 单文件 `.exe` 启动本机后台、复用同一后台，并支持 UI 停止与 `--stop` 优雅退出；Ubuntu one-file 与 `.deb` 已构建、通过 WSL 无头/UI 停止冒烟，并由用户在本机双系统测试；2026-12-02 按 T-014 UI 重建三份产物并复验资源/停止 | 用户未逐项书面确认安装/卸载、桌面菜单、zenity 与 Secret Service；代理未复跑原生细节，相关细节仍标“未单独复验”；T-014 新包未在原生 Ubuntu 复验 |

## 5. 已知工程债

1. **过期运行时文件**：强制终止仍会留下 `runtime.json`；Python 启动器已校验 PID、
   端口与 `/api/health` 的 `started_at` 并清理，直接运行 `python -m harness` 不会。
   桌面 `.exe` 已复用同一启动逻辑并通过过期恢复实测。
2. **SSE 重连语义**：服务端未读取 `Last-Event-ID`；当前依赖 URL 的 `after` 与客户端去重。
3. **事件日志单进程假设**：seq 缓存在进程内；将来多进程或外部写入需要改造。
4. **前端测试与验收证据**：已用 Vitest + jsdom 覆盖事件合并与主流程，并用应用内
   浏览器完成手工验收与截图；真实浏览器交互仍未纳入自动化。`npm run dev` 未配置
   API 代理，只适用于构建后由后台托管。
5. **测试覆盖缺口**：SSE、bootstrap cookie 的浏览器行为、端口回退的真实占用竞争
   仍未自动化；强制终止恢复与并发启动已由集成测试覆盖；启动器自动打开系统浏览器
   已由实机命令验证，双击 `.exe` 的浏览器打开仍待用户复核。
6. **依赖提示**：Starlette 1.10 对 `httpx` 的 TestClient 给出 httpx2 迁移警告；测试通过。
7. **Windows MIME 注册表**：`.js` 可能被系统猜成 `text/plain`；应用启动时已显式固定
   `.js/.mjs/.css/.json/.svg` 的媒体类型，并由测试守护。
8. **本机路径与历史**：README/STATUS/WORKBOARD 中的我方本机路径已改为占位符；
   交接书与已提交历史仍含本机路径。开源前需用户决定是否改写历史。
9. **凭证存储范围**：T-009 已在 Windows Credential Manager 上完成新增、轮换、删除
   与密钥不落盘验证；Ubuntu Secret Service 与 CI 临时环境变量 key 路径未验证/未实现。
   同一 OS 用户下的其他进程仍可读取该用户凭证，产品只保证不主动泄漏。
10. **跨平台未验证**：核心虽按跨平台约束编写，Windows 单文件启动器已构建并自测；
    Ubuntu 26.04 已在 WSL 构建并完成无头/UI 停止冒烟，但原生桌面尚未运行。
11. **桌面控制未立项**：GUI 开发纪律已确认采用 B 方案；产品运行期的桌面控制仍未设计，
    需独立 TDR 定义权限、审计与停止手段。
12. **控制台编码**：Git Bash 以 GBK 显示中文；API 与文件为 UTF-8。不得据此误判数据损坏。
13. **启动器超时路径**：Windows venv 的 `python.exe` 会以子进程启动真实解释器；
    启动器超时后会先终止 redirector，再按 `runtime.json` 的 PID 清理后台。该失败
    路径未构造独立回归测试，正常启动、复用与过期恢复均有测试。
14. **数据出机策略范围**：T-004 已实现文件解析、默认拒绝、项目白名单、审计与只读
    UI；T-003 已让真实模型调用强制经过同一检查（拒绝时不读密钥、不发请求）。
    T-012 已用真实 `BITONE - dev` 项目验证 `local_only` 对 8 个数据类别、真实
    模型调用与 Agent 循环首步的拒绝，且未读取项目正文。数据类别仍是调用方标签
    而非内容扫描；策略文件与审计依赖 OS 用户账户隔离；无逐次发送确认；跨项目
    记忆尚未实现，未来实现时必须复用同一策略门；Ubuntu 路径未运行。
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
20. **动作执行范围**：T-010 已实现 `run_command` 的审批与执行，但只约束项目根、
    cwd 与可执行文件解析；**不是沙箱**，无网络/资源隔离，超时/取消只终止直接
    子进程，孙进程可能存活；强制杀死后台后不探活、不接管原进程；argv 密钥检查
    是形态启发，输出与环境不做内容扫描；无自动重试、文件读写工具或 Agent 工具
    循环。T-005 的外部实验命令仍由验收驱动执行。
21. **检查点恢复范围**：后台启动时把所有残留 `running` 保守标为 `interrupted`；
    不探活外部进程、不重放命令、不重试模型、不校验产物哈希；外部状态是人工声明。
    恢复只支持最新检查点，无分支、回滚、删除或保留策略；损坏检查点事件显式失败
    （API 500、UI 提示），尚无隔离/修复工具。Ubuntu 未验证。
22. **Agent 循环范围**：T-011 已实现模型提议、人工审批/执行与有界结果回填；
    T-020 D1 起可在单次 run 内对 `list_files`/`read_file` 授予只读自动执行并
    自动继续，`run_command` 仍逐次审批；墙钟与步数为硬闸、token 为软闸，
    `usage_unknown` 不估算，撤回即时生效但运行中的 `run_command` 语义未定
    （TDR-020 §6.2）。仍无多工具/并行工具、文件写入、流式、循环分支/回滚；
    transcript 存本机 SQLite，含提示词与有界工具输出，尚无保留策略或内容扫描；
    同任务只能有一个活动循环。T-012 验收 B（BITONE 数据边界）已完成并由用户
    验收（2026-12-02）；D1 真实模型验收已于 2026-12-04 运行（4 个 run，覆盖只读
    自动与撤回、墙钟过期、步数硬闸与命令人工审批，证据
    `build/d1-acceptance-evidence/`）；2026-12-04 用户验收，T-020 标 `Done`。
23. **Windows 打包范围**：T-008 为 PyInstaller one-file、未签名，无安装器、自动
    更新、托盘或开机自启；首次启动需解压到 `_MEI*`；Anaconda `Library/bin` DLL
    为显式白名单，升级 Python 环境或依赖后必须重新构建并实测；停止入口已实现
    （UI 二次确认 + `--stop` 优雅退出），2026-12-02 用户验收通过；Ubuntu 原生
    桌面未验证。
24. **Ubuntu 打包范围**：T-013 为 PyInstaller one-file + `harness-workbench`
    `.deb`，未签名，无服务/开机自启/托盘/自动更新；`.deb` 仅依赖 `libc6`，
    zenity 与 gnome-keyring 只是 Recommends。用户已于 2026-12-02 在原生
    Ubuntu 26.04 整体验收；但未逐项书面确认安装/卸载、桌面菜单、
    `/usr/bin/harness` 符号链接、zenity 弹窗与 Secret Service，代理也未复跑，
    这些细节仍标“未单独复验”。
25. **工作区已有本机/WSL2 执行目标与 SSH 只读**：T-016B1 已有 `workspace_id`、
    Windows 本机与 WSL2 注册表/探测；T-016B2 已把 `run_command` 路由到两类
    target（空 `workspace_id` 保持项目根旧行为），WSL2 用显式 `wsl.exe --exec`
    执行；T-016C 已加入 SSH 只读探测与逐次授权的 SFTP 目录/文本读取，严格
    主机密钥与远端符号链接二次校验；T-019 已把 Windows 本机、POSIX 与 WSL2
    的停止语义升级为进程树终止（SSH 远端仍 `unknown`，不是沙箱）。
    Windows/WSL2 文件写入、SSH 真实远程成功执行与远端写、插件/MCP 与桌面操作
    仍未实现或未验证；T-016D 已实现 SSH 显式命令执行、
    远端预检与本地 ssh 客户端停止语义，本机/三份分发包失败关闭通过，
    2026-12-04 已由用户验收；
    SSH 真实实验室主机的探测/列表/读取已通过，
    主机密钥不匹配（临时 `known_hosts` 模拟）与本机代理断线均已失败关闭，
    真实成功路径 UI 冒烟通过；不得据此宣称三端工作区完整可用。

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
5. M2：T-005 已用户验收（记录提交 `378d120`）；T-006 已用户验收并关闭（记录提交
   `8a8a711`）。
6. M3：T-010 本机动作运行时 v0 已由用户验收并提交为 `6922979`。T-011 Agent 循环
   v0 已实现并通过用户复核（TDR-011 Accepted）。T-012 验收 B 已完成：真实
   `BITONE - dev` 的 `local_only` 策略阻止预检、模型调用与 Agent 循环首步，
   不读密钥、不发请求；2026-12-02 用户验收通过。T-008 Windows 单文件启动器
   已由用户验收（2026-12-02，`281a003`）。T-013 Ubuntu 26.04 分发构建已完成
   代理侧工作，并在 2026-12-02 由用户在本机双系统整体验收（反馈“Ubuntu测试
   非常良好”）；产物在 `dist/`。T-014 UI 刷新已实现并由用户完成视觉复核
   （2026-12-04）。T-015A
   只读连接与浏览、T-015B 克隆与本机工作区、详情超时修复已由用户验收；
   T-015C 分支/提交/推送/PR 已实现并通过本机 UI 冒烟；2026-12-05 真实远端
   push 与 PR 创建已完成（PR #2 open），待用户验收。

7. 下一步按 WORKBOARD 5.1：T-017 已验收收口；T-016A 已评审冻结；T-016B1
   登记/只读探测与 T-016B2 执行目标（`run_command` target 路由与 WSL2
   显式执行）已实现并验收（B2 改动待提交）；T-016C SSH 只读工作区
   （系统 OpenSSH/SFTP、严格主机密钥、SFTP 目录/文本读取、按数据出机
   逐次授权并审计）已在真实实验室主机完成探测/列表/读取，并通过三份分发包
   失败关闭验证，2026-12-04 已由用户验收；T-016D SSH 显式命令执行已实现，
   源码与三份分发包失败关闭验证通过，2026-12-04 已由用户验收，真实远程
   成功/取消路径仍待用户逐次授权；T-018 只读文件工具 v0 已实现并通过用户验收（2026-12-04）；
   T-019 执行边界加固已按“扩展到 WSL2”实现并通过真实 Windows/WSL2/POSIX、
   三份分发包与 UI 冒烟，2026-12-04 用户验收；T-020 D1 有限自治与分类
   Token 台账已实现，源码/单测、三份分发包与打包 UI 冒烟通过，并于 2026-12-04
   完成真实模型验收运行（4 个 run，证据 `build/d1-acceptance-evidence/`）；
   T-020 D1 已于 2026-12-04 由用户验收；T-021 D2 委派台账 + 串行单子代理已
   实现并通过单测/全量回归，2026-12-05 用户验收；D3–D5 未开始。
   T-007 Bifrost stdio MCP 保持 Deferred，待外部工程可用时由用户插入。
   TDR-016 已 `Accepted`；登记/探测、本机/WSL2 执行与只读文件、SSH 只读、
   SSH 显式命令执行与进程树终止（SSH 远端除外）已实现，但文件写入、SSH 真实
   远程成功路径与桌面未验证/未实现；进程树终止不是沙箱，SSH 远端仍可能残留，
   不得宣称三端工作区或远程执行完整可用。

8. **能力缺口提醒（2026-12-04）**：对照交接书与 DSH 参考包的差距清单已写入
   [WORKBOARD.md](WORKBOARD.md) §5.2，分「交接书硬要求、目前完全缺失」与
   「DSH 有、值得抄且成本低」两组。认领新任务前应先读该清单，避免长期只推进
   工作区/执行边界而遗忘分层记忆、分类 Token 台账、外部状态核实、大型代码工程
   能力、文件写入工具、多供应商与本地模型、工程软件适配器、长任务性能监视与
   剩余 5 个验收样本。有限自治与子代理委派（含工作流台账）骨架见
   [TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md)（`Accepted`；
   D1 已实现并由用户 2026-12-04 验收，见 3.27；D2 已由用户 2026-12-05 验收，见 3.29；
   D3–D5 未完成）。
9. **交付规则（2026-12-04）**：`AGENTS.md` 红线 9 已明确，代码/前端/打包配置/
   随包资源变更后必须当天重建并复验三份分发包（Windows exe、Linux one-file 与
   `.deb`），并把哈希/日志写入 STATUS/WORKBOARD；纯文档改动豁免但须在回复中说明。
   `docs/COLLABORATION.md` 已升 0.2 并收敛为单人 `main` 口径。

## 7. 已确认与待用户决策

已确认（2026-11-29）：端口保持 `4276–4279`；仓库使用 `main`；TDR-003 凭证方案 C
（OS 凭证库抽象，允许 CI 临时环境变量与多 profile）；GUI 开发纪律采用 B 方案；
T-000、T-001、T-002、T-003、T-004、T-005、T-006、T-009、T-010 验收通过；T-005
记录已由用户提交为 `378d120`，T-006 为 `8a8a711`，T-010 为 `6922979`；TDR-004
随 T-004 一并接受，TDR-005 随 T-003 一并接受，TDR-010 随 T-010 一并接受。验收用
真实 DeepSeek key 经用户确认保留在 Windows Credential Manager（显示名
`Harness-dev`）。

T-010 已由用户验收并提交。T-011 已由用户复核（2026-12-02），TDR-011 转为
`Accepted`。T-012 验收 B 已于 2026-12-02 通过用户验收，状态 `Done`；该任务无
产品代码改动，验收记录已提交为 `b063747`，Done 状态与基线更新已提交为
`982ced8`。T-008 Windows 单文件启动器已于 2026-12-02 用户验收通过，状态
`Done`，代码与文档提交为 `281a003`，TDR-008 转 `Accepted`。
`AGENTS.md` §6 测试基线已按用户 2026-12-02 批准更新为 **176 passed / 前端 51
passed**（10 文件，mypy 23 源文件）；2026-12-04 用户验收 T-017 后同步为
**189 / 55**（11 文件，mypy 24 源文件）；T-016B1 实现后为
**200 / 59**（12 文件，mypy 25 源文件）；T-016B2 实现后为
**205 / 62**（13 文件，mypy 25 源文件），已按用户 2026-12-04 批准写入
`AGENTS.md` §6；T-016C 累计新增 10 项 Python 与 3 项前端测试后，用户
2026-12-04 验收 T-016C，`AGENTS.md` 基线同步为 **215 / 65**（13 文件，
mypy 25 源文件）；同日验收 T-016D，基线同步为 **222 / 66**（13 文件，
mypy 25 源文件）。T-018 只读文件工具已由用户验收（2026-12-04，反馈“没问题，
继续吧”），`AGENTS.md` §6 基线同步为 **231 / 67**（13 文件，mypy 25 源文件）。
T-019 已经用户验收（2026-12-04），基线切换为 **233 passed / 1 skipped**、
前端 **68 passed / 13 文件**；`AGENTS.md` §6 已同步。T-020 D1 实现后
基线为 **244 passed / 1 skipped**、前端 **75 passed / 14 文件**、mypy
**26 源文件**（D1 已于 2026-12-04 由用户验收，T-020 标 `Done`；同日基线切
244 / 75，`AGENTS.md` §6 已同步）。T-022B 实现后基线为 **270 passed / 1 skipped**、
前端 **83 passed / 15 文件**、mypy **28 源文件**；三份分发包已按 T-022B 重建并
复验；2026-12-04 用户完成 T-022/T-014 复核，`AGENTS.md` 已切到该基线。
T-021 D2 已于 2026-12-05 由用户验收，基线切为 **277 passed / 1 skipped**、
前端 **83 / 15**、mypy **29 源文件**（D2 新增 7 项）。
T-013 用户整体验收通过后，用户指示调整 UI
并提供 DSH Web UI 源码参考包；T-014 已实现三栏工作台、右栏标签、统一 token、
明暗主题与窄屏适配，不引入 DSH 插件架构。T-015A 只读 Gitea、T-015B 克隆与
本机工作区、详情超时修复均已由用户验收，TDR-015 转 `Accepted`。T-015C
分支/提交/推送/PR 已实现并通过本机 UI 冒烟（创建功能分支与本机提交）；
2026-12-05 真实远端 push 与 PR 创建已完成（PR #2 open），T-015 待用户验收。
TDR-014 已转 `Accepted`（2026-12-04 用户完成视觉与交互复核）。

2026-12-02 用户批准 **Workspace v1** 立项并拍板四项边界：项目与工作区一对多；
工作区主配置放 Harness 本机目录、仓库文件可选且密钥永不入仓；SSH 首版使用
系统 OpenSSH + SFTP；远程工作区按数据出机逐次授权并审计。TDR-016 已于
2026-12-04 审阅后转 `Accepted`；T-016B1 登记/只读探测与 T-016B2
本机/WSL2 执行目标已实现并验收（B2 改动待提交）；T-016C SSH 只读探测与
SFTP 目录/文本读取已在真实实验室主机通过，并完成本机/分发包失败关闭、主机
密钥不匹配（临时 known_hosts 模拟）与代理断线、真实成功路径 1440/390 UI
冒烟，2026-12-04 已由用户验收；T-016D SSH 显式命令执行已实现并通过本机/
三份分发包失败关闭验证，2026-12-04 已由用户验收，真实远程执行仍待逐次授权；
Windows/WSL2 文件写入、SSH 真实远程成功路径、进程与桌面尚未验证/未实现。
T-018 只读文件工具（`list_files`/`read_file`，三端范围）随后实现并由用户验收；
T-019 执行边界加固（Windows Job Object、POSIX 与 WSL2 进程组终止）已实现并
通过真实 Windows/WSL2/POSIX、三份分发包与 UI 冒烟，2026-12-04 已由用户验收；
SSH 远端停止仍为 `unknown`，进程树终止不是沙箱。

2026-12-04 用户拍板 **T-017 v1 只检索元数据**：接受本机 FTS5（无向量、无云
嵌入）并预留 `workspace_id`；内容检索、向量化与保留/晋升策略留待 v2 决策。
实现与 API/UI 冒烟已完成，三份分发包已重建，并经用户验收（反馈“没什么问题”），
任务状态 `Done`；`AGENTS.md` 基线已同步为 189/55。不得据此宣称完整分层记忆
完成。TDR-016 已评审，T-016B1 与 T-016B2 已实现并验收（B2 改动待提交）；
T-016C SSH 只读已在真实实验室主机完成探测/列表/读取，并补齐本机/分发包
失败关闭、主机密钥不匹配（临时 known_hosts 模拟）与代理断线、真实成功路径
1440/390 UI 冒烟，2026-12-04 已由用户验收；T-016D SSH 显式命令执行已实现，
源码与三份分发包失败关闭验证通过，2026-12-04 已由用户验收，真实远程执行
仍待逐次授权。

2026-12-04 用户拍板 **DSH 借鉴范围与子代理方向**（决策记录见
[WORKBOARD.md](WORKBOARD.md) §4.1 与
[TDR-014](decisions/TDR-014-workbench-ui.md) §2.3）：滚动几何暂不引入；
**不做**插件市场、定时任务、语音输入、消息点赞/点踩、产品遥测与账户计费；
**子代理树 / agent team 确认为后续引入方向**，尚未立项、尚未实现，引入前需新立
TDR 定义委派授权、树级预算与停止、工作负载隔离与会话树终止，且委派授权必须
复用 `CloudEgressGate`；**分类 Token 台账保留为需求**（本机按项目/任务/模型/
工具与数据类别统计 token 与耗时，含失败、重试与返工，不含余额/价格/云账户/
上报），当前只有单次调用 usage 与循环计数，无跨 run 聚合，**尚未实现**。
用户同日采纳代理论证结论：**DSH 语义的工作流台账层作为子代理立项第一层**
（事件契约 + 中断推断 + 成员导航），再做子代理树 UI，最后做 agent team
任务板；**不做用户可编排的 DAG/条件分支/定时流水线**，固定流程复跑走脚本
产物。多 Agent 协作为已确认产品方向，仍未实现、未立项。

同日在起草 TDR 时另拍板十三项（详见
[TDR-020](decisions/TDR-020-autonomy-subagent-delegation.md) §2.1；该 TDR 已转
`Accepted`，D1 已验收，D2 已由用户 2026-12-05 验收，D3–D5 未实现）：授权取**混合**（只读工具在授权范围内自动执行，`run_command`
与写入仍逐次审批）；**有限自治与子代理委派合并为一份 TDR**，统一授权/预算/停止；
**子代理为一等 run**（`parent_run_id` + `delegation_id`，可按 ID 接回）；
**v1 沿用现有三工具**，写入工具另立 TDR；**授权绑定单次 run / 委派、结束即失效**
（不做项目级常驻授权，跨天续跑重新授权）；**预算硬闸＝步数 + 墙钟，token 只作
软闸**（usage 缺失显式记 `usage_unknown`），**v1 深度 1、并发 2**；**硬闸默认
树级累计 12 步、墙钟 900 秒**（单循环 `max_steps` 默认 6 与单动作超时默认 300
不变）；**墙钟计入排队与等待人工审批时间**（连续计时不暂停，人离开超 900 秒即
停止并须重新授权，UI 须显示剩余墙钟）；**`usage_unknown` 不估算 token**（总量
须标明可能不完整）；**写显式 `delegation.interrupted`**（推断只作兜底）；
**预留 `task_id`/`owner`/`depends_on`/`ready`**（v1 恒空不启用，D5 才解释）；
**只读自动执行每次仍写可见事件、撤回即时生效**（标明批准来源为 grant，撤回后
不再启动新自动动作、待批准动作作废）；**编号与顺序确认**（TDR-020 覆盖
T-020/T-021，分类 Token 台账与 D1 同批 → 台账 → 并行与预算 → 子代理树 UI →
任务板）。这些只是决策，Harness 当前仍是单循环逐次审批，有限自治、子代理与多
Agent 协作**均未实现**。

待用户决策或授权：

1. 正式名称与许可证（开源前必须确定）。
2. 是否清理交接书与已提交历史中的本机路径（改写历史需单独授权）。
3. ~~是否把 `docs/COLLABORATION.md` 的 `dev/main` 旧分支条款一并收敛到当前单人
   `main` 模式。~~ 已于 2026-12-04 文档整理中收敛（COLLABORATION 0.2），无需再决策。
4. T-014 视觉方向、三栏信息架构与明暗主题需用户复核。
5. ~~T-015C 真实远端 push 与 PR 创建需用户逐次授权。~~ 已于 2026-12-05 使用
   一次性功能分支与更新后的 `gitea:lab` 令牌完成真实 push 与 PR #2（open）；
   未直推受保护 `main`、force push、自动合并或自我批准，未删除分支。待用户验收。
6. 构建产物是否进入后续发布、正式名称与许可证（开源前必须确定）。
7. 评审 `TDR-016` 并决定其 §5 未决项：配置 schema、SSH 私钥/agent 行为、
   WSL 文件读取实现、远程授权粒度、默认绑定规则与远端 helper。
