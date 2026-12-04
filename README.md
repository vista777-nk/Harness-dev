# Harness

> 本机优先的个人 Agent 工作台。工作名 **Harness**；正式名称与许可证待定。

目标：隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本和验证结果，
并从合适的位置继续。Windows 11 与 Ubuntu 26.04 均由用户完成整体验收；Ubuntu
的逐项安装细节尚待补充。后台只监听回环地址。未来目标包括 Windows 桌面应用、
Ubuntu 持续维护，以及 Windows 本机 / WSL2 / 远程 SSH 三类工作区；TDR-016
已评审，T-016B1 已实现工作区登记与 Windows/WSL2 只读探测，T-016B2 已实现
`run_command` 工作区路由与 WSL2 显式执行（B1/B2 均已验收），T-016C 已实现
SSH 只读探测与 SFTP 目录/文本读取，并在真实实验室主机完成探测、目录列表与
UTF-8 文件读取（2026-12-04 用户验收）；T-016D 已实现 SSH 显式命令执行（仅显式
argv、批准后远端预检、本地 ssh 客户端停止语义、审计不含 argv），源码与三份
分发包失败关闭验证通过，2026-12-04 用户验收，真实远程执行仍待逐次授权；
T-018 已实现只读文件工具 v0（模型可提议 `list_files`/`read_file`，Windows 本机
与 WSL2 已实测，2026-12-04 用户验收），SSH 文件动作未在真实目标执行；
T-019 已实现 Windows 本机 / POSIX / WSL2 进程树终止（真实三端、三份分发包与
UI 冒烟通过，2026-12-04 用户验收；SSH 远端仍为 `unknown`，不是沙箱）；
Windows/WSL2 文件写入、SSH 真实远程成功路径与桌面仍未验证/未实现。

当前阶段：**M0.2 + M1 前置 + 本机动作 v0 + Agent 循环 v0 + Windows 单文件启动器 +
Ubuntu 26.04 分发构建 + UI 设计刷新（T-014 已实现，2026-12-04 用户视觉复核验收）+
Gitea 只读集成（T-015A 用户已验收）+ 克隆与本机工作区（T-015B 用户已验收）+
分支/提交/推送/PR（T-015C 实现完成，2026-12-05 真实远端 push 与 PR #2 创建成功，待用户验收）+
工作记忆与检索 v1（T-017 仅元数据，2026-12-04 用户验收）+
Workspace v1 登记/探测、本机/WSL2 执行目标、SSH 只读与 SSH 显式命令执行
（T-016B1/B2/B3/B4；B1–B4 已于 2026-12-04 验收，T-016D 失败关闭/三份分包复验
通过，真实远程执行仍未授权）+ 只读文件工具 v0（T-018 已实现并通过三份分包/UI
冒烟，2026-12-04 用户验收）+ 进程树终止（T-019 已实现，真实 Windows/WSL2/
POSIX、三份分包与 UI 冒烟通过，2026-12-04 用户验收；SSH 远端仍未知，不是沙箱）
+ 有限自治 D1 与分类 Token 台账（T-020 已实现，单测、三份分包、打包 UI 冒烟
与 2026-12-04 真实模型验收均通过，用户验收 `Done`）+ 子代理委派 D2
（T-021 台账事件契约与单子代理串行已于 2026-12-05 用户验收；D3–D5 未开始）+
本机易用性 v1（T-022A 原生目录选择与 T-022B 策略可视化编辑均已实现，
三份分包与打包 UI 冒烟通过，2026-12-04 用户验收；真实人工点击选择未另行复验）**。
已有 Python CLI 启动器、React + TypeScript Web UI、Windows Credential Manager
凭证存储、项目级数据出机策略与审计、DeepSeek / OpenAI 兼容适配器与真实模型调用
（DeepSeek 已实测，OpenAI 未真测）、长任务检查点与显式恢复（T-006 已用户验收
关闭）、本机动作运行时 v0（项目根登记、`run_command` 白名单、逐次审批与单独执行、
输出产物、重启中断；T-010 已由用户验收，提交 `6922979`），以及 Agent 循环 v0
（模型可提议 `run_command`、`list_files`、`read_file`，Harness 校验后创建待批准
动作，人工批准执行后再手动继续；T-011 已于 2026-12-02 通过用户复核）。验收 B（BITONE 项目级数据边界）已完成
本机验证，并于 2026-12-02 通过用户复核。T-008 Windows 单文件启动器已于
2026-12-02 用户验收通过（`281a003`）：`dist\Harness.exe` 启动本机后台、复用健康
后台、重复启动弹窗，并支持工作台“停止后台”与 `--stop` 优雅退出。T-013 已完成
Ubuntu 26.04 分发构建：WSL 26.04.1 产出 one-file `Harness` 与
`harness-workbench` `.deb`，无头验收、UI 停止与 `.deb` 解包运行均通过；用户
2026-12-02 在本机双系统 Ubuntu 测试后反馈“Ubuntu测试非常良好”，整体验收通过。
T-017 已提供**仅元数据**的工作记忆与检索 v1（任务标题、白名单事件摘要与产物名，
本机 FTS5、无向量/云嵌入，2026-12-04 用户验收）；完整分层记忆（偏好、项目事实、
经验晋升）、内容检索与保留策略仍未实现。T-016B1 新增工作区登记与只读探测：
Windows 本机与 WSL2 可登记、探测、删除，任务可记录 `workspace_id` 并继承项目；
T-016B2 已让 `run_command` 按工作区路由，WSL2 以显式 `wsl.exe --exec` 执行
（无 shell；停止语义已由 T-019 从“停止结果未知”升级为确认终止进程组）。T-016C 新增 **SSH 只读工作区**：
系统 OpenSSH/SFTP、严格主机密钥、显式 known_hosts、单次尝试，认证只接受
ssh-agent/默认密钥（无密码输入或回退）；探测与逐次授权的目录列表/UTF-8
文本读取，路径经远端 `readlink -f` 解析后二次校验，目录 200 项、文件
256 KiB 上限。真实实验室主机已完成探测、5 个根目录与子目录列表、29,068
字节 UTF-8 文件读取，未授权/越界请求被拒且审计无正文；主机密钥不匹配（临时
`known_hosts` 模拟）与代理断线均 fail closed，真实成功路径 1440/390 UI 冒烟
通过，2026-12-04 已由用户验收。T-016D 新增 **SSH 显式命令执行**：绑定 SSH
工作区的 `run_command` 在批准后先做固定只读预检（解析远端 cwd/可执行文件并
限定根内），再用单个系统 OpenSSH 进程执行显式 argv；远端每个词 POSIX 单引号
转义，无 TTY/交互 shell、无密码回退、不自动重连；超时/取消只终止本机 ssh 并
报告“远端残留未知”。源码与三份分发包对不可达目标完成失败关闭验证（502
`ssh_unreachable`、无进程、无 argv 审计），2026-12-04 用户验收；真实实验室
主机尚未执行远程命令，需逐次授权。T-018 新增**只读文件工具 v0**：模型可在项目
白名单内提议 `list_files` 或 `read_file`，绑定工作区后按目标执行；Windows 本机
与真实 WSL2 已完成列目录、UTF-8 文本读取、敏感文件名/排除目录/越界拒绝与
产物留证，文件正文回填模型前强制经过 `code` 数据类别策略；SSH 文件动作未在
真实目标执行。T-019 新增**执行边界加固**：Windows 本机绑定 Job Object 后终止
整棵进程树，POSIX 使用独立进程组 TERM→KILL，WSL2 通过固定 Python 包装器、
PGID 文件与独立 kill 脚本确认进程组消失；确认成功记录
`process_tree_terminated`，Job 绑定失败回退 `direct_child_terminated`，WSL
查找/终止失败与 SSH 远端保持 `unknown`。真实 Windows/WSL2 取消、超时与后台
关闭、POSIX 进程组测试、三份分发包与 UI 冒烟均通过，2026-12-04 用户验收。
**Windows/WSL2 文件写入、SSH 真实远程成功路径、SSH 远端进程树与桌面未验证/
未实现；进程树终止不是沙箱，存在 Job 绑定竞态与 `setsid` 逃逸**。仍未实现
文件写入工具、三端工作区/远程执行、沙箱/网络隔离、安装器、
签名与自动更新；用户未逐项书面确认 Ubuntu 安装/Secret Service 细节。

T-005 验收 A 已用真实实验作业2 完成同一 run 的失败、换模型分析、修复复跑与
续跑摘要记录，并由用户验收（记录提交 `378d120`）。该验收的外部命令由验收驱动
执行；T-010 起 Harness 已能按审批执行 `run_command`，但仍不是沙箱。T-006 已实现
后台重启后的 `interrupted` 检测、检查点、显式核实恢复与按任务 ID 接回，并已由
用户验收关闭（`8a8a711`）。T-010 已由用户验收并提交为 `6922979`。

## 当前可用

- `127.0.0.1` 本机后台，优先端口 `4276`，占用时自动回退。
- Python CLI 启动器：复用健康后台；校验 PID 与 `/api/health`；清理过期
  `runtime.json`；同一状态目录只允许一个后台。
- 启动令牌 + bootstrap 会话 + Host/Origin 校验。
- 任务登记、状态流转、事件时间线。
- 每任务一份 append-only JSONL 事件日志（fsync，行号即 seq）。
- SQLite（WAL）索引；内容寻址产物（SHA-256）。
- SSE 实时事件流。
- 工作记忆与检索 v1（T-017，仅元数据，2026-12-04 用户验收）：可删除重建的派生
  SQLite FTS5（trigram）索引 `data/memory.db`，只索引任务标题、白名单事件摘要
  与产物名；提示词、备注、argv、stdout/stderr、metadata 与产物正文不入索引。
  提供索引状态、关键词检索（1–2 字符 LIKE 回退）、项目时间线、重建与确定性
  续跑摘要（固定规则、0 模型调用、不出机）；按 `memory_cursor` 增量同步，
  FTS5 不可用时显式 `available=false`/503。T-016B1 起索引文档携带
  `workspace_id`（未绑定工作区时为空）。
- 工作区 v1（T-016B1/B2 已验收；T-016C 2026-12-04 已验收）：
  `home/workspaces.json` 严格注册表（version 2、兼容读取 version 1、最多
  50 个、原子写入），支持 `windows_local`、`wsl2` 与 `ssh_remote`；根路径按
  目标原生表示校验，WSL2 必须指定发行版，SSH 根必须为远端 POSIX 绝对路径且
  `known_hosts` 必须是本机已存在文件。只读探测读取系统、架构、发行版、Shell、
  Python、Git 与根路径存在性，审计 `workspace.added/removed/probe`；新建任务
  可绑定 `workspace_id` 并继承项目。`run_command` 按工作区路由：空
  `workspace_id` 保持项目根旧行为；`windows_local` 在登记根执行；`wsl2` 用
  显式 `wsl.exe -d <发行版> --cd <POSIX 目录> --exec <绝对可执行文件>`，无 shell。
  SSH 用系统 OpenSSH/SFTP，强制 `BatchMode=yes`、
  `PreferredAuthentications=publickey`、`StrictHostKeyChecking=yes`、显式
  `UserKnownHostsFile`、`UpdateHostKeys=no`、单次尝试；目录列表与文件读取每次
  必须显式授权，路径限制在根内并经远端 `readlink -f` 二次校验；目录最多 200
  项，文件仅 UTF-8、最多 256 KiB。能力矩阵：Windows/WSL2 `probe/run=true`；
  SSH 探测成功且 SFTP `cd` 通过时 `probe/read=true`；写入、进程与桌面为 false。
  取消/超时/后台关闭由 T-019 终止 Windows Job、POSIX 或 WSL2 进程组，并只在
  确认消失时报告 `process_tree_terminated`；SSH 远端仍报告 `stop_result=unknown`；
  `workspace.command` 与 `workspace.transfer` 审计不含 argv、正文或密钥。
- 长任务检查点与显式恢复：后台启动把残留“运行中”任务标为“已中断”并写事件；
  检查点存为 `run.checkpoint`；恢复只接受最新检查点、人工核实的外部状态与非空
  依据；可从 `?run=<id>` 或粘贴任务 ID 接回。恢复不探活外部进程、不自动重放或
  重试，也不校验产物。
- React 19 + TypeScript 5.9 + Vite 7 Web UI：宽屏三栏工作台（任务导航 / 任务
  详情 / 运行控制），右栏八标签（含「工作区」与「检索」），系统/手动明暗主题，检查点与
  执行区可折叠；
  任务登记、状态更新、事件时间线、人工备注与 SSE 实时追加；窄屏右栏转抽屉、
  更窄时单列；构建产物随包分发，运行时不依赖 Node。
- 实验室 Gitea 集成（T-015A/B 已由用户实机验收；T-015C 真实远端写 2026-12-05
  完成，待用户验收）：固定访问手动 SSH 转发后的 `127.0.0.1:13000`；令牌存操作系统
  凭证库，只在请求头或 Git 子进程环境发送。只读层提供连接诊断与仓库、分支、
  最近提交、开放 PR/Issue 浏览；T-015B 提供显式目标路径克隆、本机工作区状态/
  diffstat/diff、fetch 与 `pull --ff-only`，脏工作区/非快进 pull 返回 409，不
  自动 stash/reset。T-015C 新增写操作上下文、从显式本地基线创建功能分支、
  逐文件勾选提交（使用本机 Git 身份，不改全局配置）、确认后推送当前分支与
  创建 PR；默认/受保护分支在提交与推送前由 Gitea API 复核并拒绝，push 不使用
  force、不推标签，PR 只创建、不自动合并/批准/删除分支，每次远程写都写本地
  审计。2026-12-05 通过内置浏览器将 `feature/t015c-live-20261205`（提交
  `42aee23`）推送到真实 `RZTL/pilot-sandbox` 并创建 PR #2（open，base
  `main`），未合并、批准或删除分支；首次 403 被 UI 误报“无法连接”的匹配顺序
  缺陷待修。全宽「代码工作区」显示分支、ahead/behind、变更与最近提交。不管理隧道。
- 模型凭证：本机 UI 录入/轮换/删除；密钥写入操作系统凭证库（Windows Credential
  Manager；Ubuntu Secret Service 未验证），SQLite 只存 provider/profile、掩码与
  SHA-256 指纹；API 不回传完整密钥，审计日志不含密钥。
- 数据出机策略：本机 `policies.toml` 与默认拒绝；`local_only` 项目禁止云模型；
  `cloud_allowed` 需要精确模型与数据类别白名单及授权记录；发送前检查并写入
  `data/audit.jsonl`；Web UI 只读展示策略并支持预检，不提供写入入口。
- 模型调用：按已登记任务发起 DeepSeek / OpenAI 兼容单轮对话；发送前强制经过
  项目策略，拒绝时不读取密钥、不发请求；支持模型列表探测；事件只记录模型、参数、
  usage、延迟、request id 与错误，不记录提示词/回复；密钥只从 OS 凭证库读取。
- 本机动作 v0：登记项目根后，可提议 `run_command`（argv 数组，不经 shell）与
  只读 `list_files`/`read_file`（仅绑定工作区；256 KiB 文件、200 项目录上限，
  拒绝 `.env`/私钥等敏感文件名与 `.git`/`.venv`/`node_modules`/`__pycache__`）；
  提议不执行，必须逐次批准后再单独执行；cwd 与相对可执行文件限制在项目根；
  T-016B2 起，绑定工作区的动作改按工作区根校验并在该目标执行（WSL2 使用
  发行版内绝对可执行文件与 POSIX 路径）；stdout/stderr 与文件结果保存为内容
  寻址产物；T-019 起超时/取消/后台关闭终止 Windows Job、POSIX 或 WSL2 进程组，
  确认成功记 `process_tree_terminated`，Job 绑定失败回退 `direct_child_terminated`，
  SSH 远端仍为 `unknown`；后台重启把残留运行中动作标为“中断”，不探活、不重放。
  **不是沙箱**：Windows 本机命令以当前用户权限运行，WSL2 命令以该发行版默认
  用户运行，均可读写目标根以外的文件并自行联网，详见下文边界。
- Agent 循环 v0：按 OpenAI 兼容 `tools` / `tool_calls` 让模型在项目白名单内
  至多提议一个工具调用（`run_command`、`list_files`、`read_file`）；提议只创建
  待批准动作，批准与执行仍分开；动作终态后手动「继续循环」，把命令输出前 2 KiB
  或文件正文前 16 KiB/目录清单与元数据回填给模型；文件正文自动追加 `code`
  类别，必须通过项目数据出机策略；步数、单次 token 与总 token 有上限；每步发送前
  都经过数据出机策略；失败不自动重试；后台重启把请求中的循环标为“中断”，
  不重放该步。T-020 D1（已实现，2026-12-04 完成真实模型验收运行）允许在单次
  run 内对 `list_files`/`read_file` 授予只读授权：自动批准执行并自动继续，
  `run_command` 仍逐次审批；步数与墙钟（最长 900 秒，含审批等待）为硬闸，token
  为软闸，缺失 usage 不估算；撤回即时生效。`GET /api/usage` 提供按项目/任务/
  模型/工具/数据类别聚合的分类 Token 台账，前端任务详情有「Token 台账」面板。
- Windows 单文件启动器（T-008）：PyInstaller one-file 构建 `dist\Harness.exe`；
  运行后启动本机后台、复用健康后台并打开系统浏览器；重复运行复用同一后台，
  并通过 Windows 对话框提示“Harness 已在运行”和基础 URL；顶栏“停止后台”
  或 `--stop` 可优雅退出并释放端口；强制终止后再次运行会清理过期 `runtime.json`。
  未签名，无安装器、自动更新或托盘；2026-12-02 用户验收通过。
- Ubuntu 26.04 分发包（T-013，用户整体验收通过）：
  PyInstaller one-file `Harness` 与 `harness-workbench_0.0.1_amd64.deb`；
  `.deb` 安装 `/opt/harness/Harness`、`/usr/bin/harness` 符号链接、桌面菜单与
  SVG 图标，不安装服务或开机自启。Linux 复用 zenity 提示；无 zenity 时回退
  控制台。产物在 `dist/`。用户 2026-12-02 反馈原生测试通过；安装/卸载与
  Secret Service 细节未逐项书面确认。

## 工作区（T-016B1 登记/探测，T-016B2 执行目标，T-016C SSH 只读，T-016D SSH 显式执行）

2026-12-02 用户拍板 Workspace v1 边界，2026-12-04 审阅并冻结设计，见
[TDR-016](docs/decisions/TDR-016-workspace-model.md)：

- 项目与研究结果、run、策略、记忆绑定；工作区代表执行位置；**项目与工作区
  一对多**，每个 run 记录 `workspace_id`。该字段已持久化，启动时的环境快照
  尚未实现。
- 目标覆盖 Windows 本机、WSL2 与远程 SSH；后台仍是本地回环控制面，远程只
  主动出站，不开放入站服务，也不部署远端后台。
- 工作区主配置为 Harness 本机目录下的 `workspaces.json`；仓库内
  `.harness/workspace.toml` 可选读取尚未实现。密钥永不入仓，只存 OS 凭证库
  或 ssh-agent。
- SSH 使用系统 OpenSSH + SFTP，严格主机密钥校验；远程工作区按数据出机
  逐次授权并审计，不复用云模型策略。不传私钥、不回退密码、不自动重试或重连。
- 已实现：登记、列表、详情、删除、Windows/WSL2 只读探测、状态/能力矩阵、
  审计、`run.workspace_id` 与前端「工作区」面板；`run_command` 按工作区
  路由并在 `windows_local`/`wsl2` 执行（WSL2 显式 `wsl.exe --exec`、无
  shell，cwd 限制在工作区根，预检/结束审计不含 argv）；SSH 登记、探测与
  逐次授权的 SFTP 目录/文本读取（根内限制、符号链接二次校验、大小/编码
  限制、`workspace.transfer` 审计）；SSH `run_command` 经逐次审批、执行前
  远端预检与根内 cwd 校验，以显式 argv 运行，审计 `workspace.command` 不含
  argv；T-018 起 `list_files`/`read_file` 作为一等动作工具，Windows 本机与
  WSL2 均按工作区根执行，默认排除目录与敏感文件名，结果存为产物并以
  `action_approved` 审计。
- 已实测：主机密钥不匹配（临时 `known_hosts` 模拟）与本机代理断线均 fail
  closed（无传输/无正文、不自动重试）；真实成功路径在打包 UI 完成 1440/390
  冒烟（只列目录、不读正文）；SSH 动作对不可达目标在源码与三份分发包中
  fail closed（502、无进程、无 argv 审计）；T-018 在 Windows 本机与真实
  WSL2 完成列目录、读取、敏感/排除/越界拒绝，`code` 出机类别由单元测试覆盖；
  T-020 D1 真实模型验收（2026-12-04）已覆盖 `list_files`/`read_file` 的模型往返。
- 未实现/未验证：Windows/WSL2 文件写入、SSH 真实远程成功/超时/取消与
  远端文件动作、SSH 远端进程树、桌面；T-019 已实现 Windows 本机/POSIX/WSL2
  进程树终止（2026-12-04 用户验收），但**不是沙箱**，不得据此宣称三端工作区或
  远程执行完整可用。

## 快速开始

前置：Python 3.11+（本机用 Anaconda base 3.13.18）。运行产品不需要 Node；
只有修改 `frontend/` 并重新构建静态资源时才需要 Node 20.19+。

```powershell
# 在 Harness 仓库根目录执行
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 推荐：启动器；已在运行时复用后台并打开浏览器
.\.venv\Scripts\harness-launcher.exe

# 停止该 home 的后台并释放端口
.\.venv\Scripts\harness-launcher.exe --stop

# 仅启动后台（在前台控制台运行，Ctrl+C 停止）
.\.venv\Scripts\python.exe -m harness
```

注意：`python -m harness` 只接受 `--home`、`--port`、`--no-browser`，是前台
后台进程，不支持 `--stop`；停止源码后台请用 Ctrl+C，或另开终端运行
`harness-launcher.exe --stop`。打包后的 `dist\Harness.exe` 同时支持启动与
`--stop`。

启动器在后台拉起 Python 后台，日志写入 `%LOCALAPPDATA%\Harness\logs\backend.log`；
强制终止后留下的过期 `runtime.json` 会在下次启动时校验并清理。启动后会自动打开
系统浏览器；也可以手动读取 `%LOCALAPPDATA%\Harness\runtime.json` 中的 `port` 与
`token`，访问 `http://127.0.0.1:<port>/bootstrap?token=<token>`。关闭浏览器标签页
**不会**停止后台；请使用工作台顶栏的“停止后台”按钮或 `--stop`。

无浏览器启动：

```powershell
.\.venv\Scripts\harness-launcher.exe --no-browser
.\.venv\Scripts\python.exe -m harness --no-browser
```

环境变量：`HARNESS_HOME` 覆盖状态目录（测试用）。

### Windows 单文件版（T-008，2026-12-02 用户验收通过）

```powershell
# 构建（PyInstaller 是可选依赖）
.\.venv\Scripts\python.exe -m pip install -e ".[packaging]"
.\packaging\windows\build.ps1

# 运行；重复运行会复用同一后台
.\dist\Harness.exe

# 停止后台并释放端口（也可用工作台顶栏“停止后台”）
.\dist\Harness.exe --stop
```

产物 `dist\Harness.exe` 是未签名单文件，首次运行会解压到临时目录；后台仍只监听
`127.0.0.1`，默认端口 `4276`。第二次运行复用已有后台，Windows 会弹出模态对话框
“Harness 已在运行”，列出基础 URL 与浏览器打开结果；`--no-browser` 不弹窗。
工作台顶栏的“停止后台”按钮会二次确认，停止后显示“Harness 已停止”页；`--stop`
可在无浏览器或页面失联时使用。两者都经会话令牌请求后台优雅退出，清理
`runtime.json` 并释放端口。构建产物与测试 home 均被 Git 忽略。
2026-12-04 已按 T-019 源码重建
`dist\Harness.exe`（21,707,506 字节，SHA-256
`b09018212bdd121863d73fcf0e411b060b7787b2bac7a6d744b7f40e4618eb8c`）。
包内引用 `index-Bg2RU7e8.js` / `index-Bp7S18zZ.css`，包含进程树终止提示与
`process_guard`、只读文件工具（`list_files`/`read_file`）、SSH 工作区表单、
文件浏览与命令执行提示、原有「工作区」「检索」标签、Gitea 面板、全宽代码
工作区与写操作表单；`/api/health` 返回 200/`status=ok`，未认证
`/api/workspaces`、文件与动作接口返回 401；本机与真实 WSL2 的进程树取消均
记录 `process_tree_terminated`，目标/子进程消失且审计不含 argv；`--stop`
复验通过，运行文件和端口均已清理。证据为 `build/win-verify-t019.json`、
`build/win-verify-t019-r2.log`（仓库忽略）。

### Ubuntu 26.04 分发包（T-013，用户整体验收通过）

只能在 Ubuntu 26.04 x86_64 上构建，不支持从 Windows 交叉编译。构建脚本会创建或
复用 `.venv-linux`，缺 pip 时尝试自动引导，并调用 PyInstaller 与 `dpkg-deb`：

```bash
# 构建 one-file Harness 与 .deb（在仓库根目录）
bash packaging/linux/build.sh

# 无头验收：临时 home、随机端口、health/静态资源/bootstrap、--stop
bash packaging/linux/verify.sh ./dist/Harness

# 若从 Windows 盘复制 one-file，先补执行位
chmod +x dist/Harness

# 安装（使用 apt 解析本地 .deb；需要 sudo）
sudo apt install ./dist/harness-workbench_0.0.1_amd64.deb

# 启动；也可从桌面菜单打开
harness

# 停止并释放端口
harness --stop
```

安装布局为 `/opt/harness/Harness`、`/usr/bin/harness` 符号链接、桌面入口与
`/usr/share/icons/hicolor/scalable/apps/harness.svg`；不安装 systemd 服务、开机
自启或托盘。数据目录为 `~/.harness`，仍只监听 `127.0.0.1`，端口优先
`4276–4279`。凭证依赖 Secret Service（GNOME Keyring）；不可用时按 fail closed
拒绝保存，不回退明文。提示使用 `zenity --info`，无 zenity 时回退控制台。

WSL 26.04.1 已构建并验证 one-file 与 `.deb` 解包后的二进制；当前 `dist/` 中有
`Harness`（24,101,688 字节，SHA-256
`8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`）与
`harness-workbench_0.0.1_amd64.deb`（23,767,654 字节，SHA-256
`78c47e7c1e035aea67f53d9634215d9286c4f43f394459e75c0ed1cdd1190629`），
均为 2026-12-04 按 T-019 源码重建，包含进程树终止、只读文件工具、SSH 工作区、
文件浏览与命令执行提示、原有「工作区」「检索」面板、Gitea 面板、全宽代码
工作区与写操作表单，构建产物被 Git 忽略。`.deb` 解包后的
`/opt/harness/Harness` 本次为 24,103,512 字节，与 one-file 不保证同哈希；
两者均通过 health/静态资源/bootstrap/`--stop` 与端口释放冒烟：根页面引用
`index-Bg2RU7e8.js` / `index-Bp7S18zZ.css`，未认证接口返回 401；证据为
`build/linux-verify-t019-r2.log`、`build/linux-deb-verify-t019.log`
（仓库忽略）。`dist/Harness-linux-x86_64` 已于 2026-12-04 同步为同一 T-019
one-file（24,101,688 字节，同哈希）。用户已于 2026-12-02 在本机
双系统 Ubuntu 26.04 整体验收通过，但未逐项书面提供桌面菜单、系统浏览器、
zenity、Secret Service、`apt install`/卸载与真实模型调用的结果；这些细节
仍标“未单独复验”。

## 模型凭证

启动后在左侧「模型凭证」面板填写 provider、profile 与密钥（例如
`deepseek` / `default`），点击「保存到系统凭证库」。密钥只写入操作系统凭证库，
页面和 API 只显示末四位掩码与 SHA-256 指纹；轮换使用同一 provider/profile 再保存，
删除使用列表中的「删除」。密钥不会进入 SQLite、事件日志、审计或 API 响应。
凭证库不可用时保存会明确失败（503），不会回退到明文文件。

当前只在 Windows Credential Manager 上验证；Ubuntu 的 Secret Service 尚未验证。
真实模型 key 由用户在本机输入，不通过聊天传递。

## 数据出机策略

策略文件位于 Harness 状态目录：Windows 为 `%LOCALAPPDATA%\Harness\policies.toml`，
其他平台为 `~/.harness/policies.toml`。没有条目的项目默认拒绝云模型出机；
`local_only` 项目无条件拒绝；`cloud_allowed` 必须同时声明 `allowed_models`、
`allowed_data`、`authorized_by` 与 `authorized_at`。数据类别当前固定为 `prompt`、
`metadata`、`code`、`logs`、`screenshots`、`memory`、`metrics`、`artifacts`，
按精确名称匹配。

策略文件由用户维护，Harness 只读不写。左侧「数据出机策略」面板展示当前策略与
解析问题，并可对“项目 + 模型 + 数据类别”做预检；预检不发送任何数据。所有检查
（允许与拒绝）都写入 `data/audit.jsonl`；审计写失败按拒绝处理。T-003 的真实模型
调用已强制经过同一检查：拒绝时返回 403，不读取密钥，也不发网络请求。

2026-12-02 验收 B：真实 `BITONE - dev` 项目根只作为元数据登记，策略设为
`local_only`。8 个数据类别的预检、一次使用不存在 profile 的真实模型调用与
Agent 循环首步全部返回 **403 / `egress_blocked`**；未读取密钥、未发网络请求、
未创建动作，3 条 `egress.blocked` 审计不含正文。该验收未读取 BITONE 文件内容，
已于 2026-12-02 通过用户复核。证据见 `docs/STATUS.md` 与
`data/evidence/t012-live-2026-12-02.json`（仓库忽略）。

## 模型调用

左侧「模型调用」面板绑定当前选中的任务，项目取自任务本身。选择 provider
（`deepseek` 或 `openai`）、profile、模型、提示词、数据类别与参数后，可先「探测模型」，
再「发送调用」。固定供应商与 base URL，不接受任意地址；提示词始终按 `prompt`
类别检查，即使界面漏选也会由后台补入。

调用按顺序执行：策略允许 → 写 `egress.allowed` 审计 → 写 `model.requested` 事件
→ 从 OS 凭证库读取密钥 → 发 HTTP → 写 `model.responded` 或 `model.failed`。
事件只记录模型标识、参数、prompt 字符数、usage、延迟、request id、错误与策略
指纹；不记录提示词或回复正文。回复只显示在当前页面，不写入事件、SQLite 或产物。

当前为同步单轮、非流式、无自动重试；不读取环境代理（`trust_env=False`）。
2026-11-29 DeepSeek 实测模型为 `deepseek-flash`、`deepseek-v4-pro`；策略必须使用
探测返回的精确 ID，供应商改名后需重新探测并更新策略。OpenAI 真实调用未验证。

## 本机动作（v0）

先在左侧「项目」面板登记项目根与允许工具（`run_command`、`list_files`、
`read_file`），再在任务详情的「本机动作」面板填写可执行文件、每行一个参数、cwd
（相对项目根或任务所绑定工作区的根）、超时与期望退出码。文件工具由 Agent 循环
提议，或经 API 创建；同样逐次批准后执行。提议只会创建“待批准”记录，不会启动
进程；审批说明必填，批准后需再点“执行”。结果展示退出码、耗时、stdout/stderr
产物链接与预览；文件动作展示条目数或文件大小/SHA-256、实际路径、内容预览与
产物链接；同一任务同一时刻只允许一个运行中动作，退出码等于期望值才算成功，
不自动重试。

v0 的边界：**不是沙箱**。Windows 本机命令以当前用户权限运行，WSL2 命令以该
发行版默认用户运行，均可读写目标根以外的文件并自行联网；超时/取消只终止直接
子进程，不保证清理孙进程，WSL 下停止结果未知；后台被强制终止后不探活、不接管
原进程，重启只把动作标为“中断”；argv 中的已知密钥形态会被拒绝，但命令输出与
环境不做密钥扫描；无文件写入工具；只读文件工具限制在工作区根内并拒绝默认
排除目录/敏感文件名，但命令仍可访问其他路径；无网络/资源隔离。项目根或工作区根
只约束 cwd 与相对可执行文件解析，不能阻止命令访问其他路径。

## Agent 循环（v0）

任务处于“运行中”且项目已登记并启用至少一个工具时，可在任务详情的「AGENT 循环」
面板启动循环：填写 provider、profile、模型、提示词、最大步数、总 token 上限与
单次 `max_tokens`。模型每步最多提议一个工具（`run_command`、`list_files`、
`read_file`）；文件工具还要求任务绑定工作区。Harness 校验工具名、参数、
cwd 与目标根后，创建普通的“待批准”动作，**不会批准或执行**。到「本机动作」面板
填写审批说明并批准、再单独执行；动作结束后回「AGENT 循环」点「继续循环」，把
退出码、耗时、截断标志与 stdout/stderr 前 2 KiB（文件动作则为目录清单或正文前
16 KiB）回填给模型。模型返回纯文本即完成。

循环状态为 `requesting`、`waiting_action`、`completed`、`failed`、
`limit_reached`、`cancelled` 或 `interrupted`。每步发送前都经过项目数据出机策略：
首步只有 `prompt`，出现工具结果后自动追加 `logs` 与 `metadata`，`read_file`
结果另加 `code`；策略缺少对应类别时拒绝发送。事件只记录模型、
参数、usage、延迟、request id、消息/工具数与状态，不记录提示词、回复正文、工具
参数或工具输出；完整输出仍在内容寻址产物里。transcript 保存在本机 SQLite，包含
提示词与有界工具输出，不进入事件日志。

默认仍按**人工逐步推进**；T-020 D1 起可显式启用单次 run 的只读授权，让
`list_files`/`read_file` 自动批准执行并继续，命令始终逐次审批。仍不是完整自主
Agent：没有多工具/并行工具、文件写入工具、流式或成本控制；步数与墙钟为硬闸，
token 上限依赖供应商返回 usage，未知时标记 `usage_unknown` 且不估算；同一任务
同一时刻只允许一个活动循环。T-011 已于 2026-12-02 通过用户复核；D1 已于
2026-12-04 由用户验收，T-020 标 `Done`，TDR-020 转 `Accepted`。

## 前端开发

修改 UI 时使用 `frontend/`（Node 20.19+）：

```powershell
cd frontend
npm install
npm run test    # Vitest + jsdom
npm run build   # tsc --noEmit + vite build，输出到 ../src/harness/web
```

构建产物由 Python 后台直接挂载，运行产品不需要 Node。`npm run dev` 未配置 API
代理，不作为验收路径。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m mypy

cd frontend
npm run test
npm run build
```

2026-12-05 当前回归（T-021 D2 验收后）：Python **277 passed / 1 skipped**
（跳过项仅 POSIX 专用）；前端 **83 passed / 15 文件**；Ruff 全绿；mypy strict
无问题（29 个源文件）；构建 52 modules（JS 348.93 kB / CSS 42.59 kB，
`index-CmEeFJ-4.js` / `index-2RN4rOuD.css`，D2 未改前端）。`AGENTS.md` §6
已把 T-021 D2 验收后的 277 / 83 / 29 作为当前基线。代码、前端、打包
配置或随包资源变更后必须当天重建并复验三份分发包（`AGENTS.md` 红线 9）。
真实进程、启动器、过期 runtime 恢复、浏览器交互、Windows 凭证库、数据出机策略、
真实 DeepSeek 调用、T-006 检查点/恢复、T-010 本机动作、T-011 Agent 循环、T-008
单文件启动器、T-013 Ubuntu 构建/冒烟、T-014 回环布局、T-017 检索、T-016B1/B2
工作区探测与执行、T-016C SSH 只读真实主机探测/列表/读取、主机密钥不匹配
（模拟）与代理断线失败关闭、真实成功路径 1440/390 UI 冒烟，T-016D SSH
动作失败关闭，T-018 只读文件工具（三端范围、本机/WSL2 真实动作与 UI 冒烟），
以及 T-019 Windows/WSL2/POSIX 进程树终止与 UI 冒烟的证据见
[docs/STATUS.md](docs/STATUS.md) 与
[docs/WORKBOARD.md](docs/WORKBOARD.md) 3.12–3.25。T-017 已由用户验收
（2026-12-04）；T-014 视觉与交互、T-015C 代码工作区、T-016B1 工作区面板、
T-016B2 执行目标已由用户批准（2026-12-04）；T-016C 真实主机、失败关闭与 UI
成功路径均通过，2026-12-04 已由用户验收（首版不提供密码输入或回退）。
T-015C 真实远端 push/PR 已于 2026-12-05 在一次性功能分支上完成（PR #2
open），待用户验收；未合并或删除分支。
TDR-016 已 `Accepted`；登记/探测、本机/WSL2 命令执行、SSH 只读、SSH 显式命令
执行、只读文件工具与进程树终止已实现（T-019 已验收），真实远程执行仍未授权。
仍无文件写入工具；SSH 文件动作与真实远程成功路径、SSH 远端进程树与桌面未验证/
未实现，进程树终止不是沙箱，不得宣称三端工作区或远程执行完整可用。
Windows/Linux 三份分发包已于 2026-12-04 按 T-019 源码重建并冒烟；Windows 包
显式复验本机与真实 WSL2 进程树取消、审计与 `process_guard`；仍未在原生 Ubuntu
桌面逐项复验，也未执行真实远程 SSH 文件动作或命令。

## 架构

```text
Python 启动器（源码）、`dist\Harness.exe`（T-008）或 Ubuntu `Harness`/`harness`（T-013）
        │  锁 / 读取 runtime.json / PID + 健康检查
        ▼
Python 后台（FastAPI，127.0.0.1）
   ├── 会话与来源校验
   ├── 任务索引（SQLite WAL）
   ├── 事件日志（每任务 JSONL，append-only）
   ├── 产物（SHA-256 内容寻址）
   ├── 凭证（OS 凭证库；SQLite 只存元数据与指纹）
   ├── 数据出机策略（本机 TOML，默认拒绝；发送前检查 + 审计）
   ├── 模型适配（DeepSeek / OpenAI 兼容；策略前置；事件仅元数据）
   ├── 项目与动作（项目根、`run_command`/`list_files`/`read_file`、逐次审批、执行与输出产物）
   ├── 工作区（登记/探测；命令执行目标路由；只读文件工具本地/WSL2；SSH 只读 SFTP 与审计）
   ├── Agent 循环（模型只提议；待批准动作；有界命令/文件结果回填；步数/token 上限）
   ├── 工作记忆索引（派生 FTS5，仅元数据；增量同步、可重建、不出机）
   └── SSE ──► 系统浏览器 Web UI
```

设计取舍见：

- [TDR-001 技术栈](docs/decisions/TDR-001-tech-stack.md)
- [TDR-002 回环端口与会话](docs/decisions/TDR-002-loopback-port.md)
- [TDR-003 跨平台凭证存储](docs/decisions/TDR-003-credential-storage.md)
- [TDR-004 数据出机策略](docs/decisions/TDR-004-data-egress-policy.md)
- [TDR-005 模型适配器与真实调用边界](docs/decisions/TDR-005-model-adapter.md)
- [TDR-006 长任务检查点与恢复语义](docs/decisions/TDR-006-checkpoint-recovery.md)
- [TDR-008 Windows 启动器打包](docs/decisions/TDR-008-windows-packaging.md)
- [TDR-010 本机动作运行时 v0](docs/decisions/TDR-010-local-action-runtime.md)
- [TDR-011 Agent 循环 v0](docs/decisions/TDR-011-agent-loop.md)
- [TDR-013 Ubuntu 26.04 分发打包](docs/decisions/TDR-013-ubuntu-packaging.md)
- [TDR-014 三栏工作台 UI](docs/decisions/TDR-014-workbench-ui.md)
- [TDR-015 实验室 Gitea 集成](docs/decisions/TDR-015-gitea-integration.md)
- [TDR-016 工作区模型与三端执行目标](docs/decisions/TDR-016-workspace-model.md)
- [TDR-017 工作记忆与检索 v1](docs/decisions/TDR-017-memory-retrieval.md)
- [TDR-019 执行边界加固](docs/decisions/TDR-019-execution-boundaries.md)
- [TDR-020 有限自治与子代理委派（Accepted）](docs/decisions/TDR-020-autonomy-subagent-delegation.md)
- [TDR-021 本机易用性：原生目录选择与策略可视化编辑（Accepted）](docs/decisions/TDR-021-local-usability.md)
- [交接书](Harness项目搭建交接书.md)（设计输入，不是当前状态）

## 目录

```text
src/harness/          后台、存储、事件、产物
src/harness/web/      Vite 构建后的静态资源（由前端构建生成）
frontend/             React + TypeScript UI 源码
packaging/windows/    PyInstaller 入口、spec 与构建脚本（T-008）
packaging/linux/      Ubuntu one-file/.deb 入口、spec、构建与验收脚本（T-013）
tests/                Python 单元与集成测试
docs/                 STATUS、WORKBOARD、协作纪律、TDR
AGENTS.md             agent 强制入口
CHANGELOG.md          变更记录
```

## 边界

- 不做远程指挥、局域网服务、即时通讯网关或云控制台。
- 云模型只由本机后台在项目策略允许时主动调用；仅本地项目禁止自动回退到云模型。
- 模型请求直连固定供应商地址，不继承环境代理；需要代理时必须显式配置并纳入策略与审计。
- 密钥、运行时数据、本机路径不进入 Git。
- Windows 单文件启动器未签名，无安装器、自动更新或托盘；首次运行会解压到临时
  目录，升级 Python 环境或依赖后必须重新构建并实测。
- Ubuntu `.deb` 未签名，无服务、开机自启、托盘或自动更新；zenity 与
  gnome-keyring 仅为 Recommends；原生整体验收已由用户完成，逐项细节未复验。
- 开发期不使用鼠标/键盘/UIA 自动化绕过 API 或测试；产品级桌面控制是未来的显式授权能力。
- 不做插件市场、定时任务、语音输入、消息点赞/点踩、产品遥测与账户计费；
  也不引入 DSH 的滚动几何（当前事件时间线无流式、无历史分页、无折叠动画）。
  用户 2026-12-04 确认，见 `docs/decisions/TDR-014-workbench-ui.md` §2.3。
- 分类 Token 台账已随 T-020 D1 实现（本机按项目/任务/模型/工具与数据类别统计
  token 与耗时，含失败与未决；缺失 usage 不估算；不含余额、价格、云账户或上报），
  2026-12-04 真实模型验收已核对真实供应商 usage，随 T-020 用户验收。
- 有限自治 D1 已实现（只读自动、命令逐次审批、授权绑定单次 run、步数/墙钟
  硬闸、撤回与过期），2026-12-04 真实模型验收并由用户验收（`Done`）；子代理委派
  D2 已实现（用户经认证 API 发起、父 run 串行只允许一个子代理、四类台账事件、
  重启写显式 `delegation.interrupted`、协作字段预留但恒为空），已于 2026-12-05
  用户验收，
  暂无前端入口；并行化、树级预算、子代理树 UI 与 agent team 看板（D3–D5）
  **尚未实现**。TDR-020 已转 `Accepted`，定义混合授权、授权绑定
  单次 run/委派（结束即失效）、步数与墙钟硬闸（默认树级 12 步 / 900 秒，墙钟含
  等待审批时间，token 软闸且不估算缺失 usage，v1 深度 1、并发 2）、
  工作负载隔离与会话树终止；只读自动执行仍逐条写可见事件、授权可即时撤回，
  台账写显式中断事件并预留 agent team 协作字段（v1 不启用），委派授权必须复用
  数据出机策略门。见
  `docs/decisions/TDR-020-autonomy-subagent-delegation.md`
  与 `docs/WORKBOARD.md` §4.1。

## 许可证

待定。开源前必须补齐 LICENSE、SECURITY.md、第三方声明与名称确认。
