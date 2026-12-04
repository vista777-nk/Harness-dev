# TDR-016 工作区模型与三端执行目标

- 状态：Accepted（2026-12-02 用户批准立项并拍板 4 项边界；2026-12-04 用户
  审阅相关文档并指示继续，T-016A 设计冻结；T-016B 分阶段实现）
- 日期：2026-12-02（2026-12-04 冻结 v1 schema）
- 决策人：用户（产品负责人）；实现：Qoder
- 关联：任务 T-016；依赖 TDR-003（凭证存储）、TDR-004（数据出机策略）、
  TDR-010（本机动作运行时）、TDR-015（Gitea 本机工作区）
- 输入：2026-12-02 关于“记忆检索先行，执行/文件/插件/MCP/桌面前先立工作区”
  的讨论；用户提供的 Qoder 界面仅作信息架构参考，不是产品规格

## 1. 问题

Harness 当前把“项目”同时当作研究容器、本机路径与执行位置：`projects.json`
登记一个根目录，`run_command` 只在该 Windows 本机根目录内执行。这个模型足以
支撑单机实验，但无法回答以下问题：

- 同一个研究项目在 Windows 本机、WSL2 发行版和远程 SSH 服务器上各有一份代码时，
  昨天的 run 到底用的是哪一份？
- 目标机器上的 shell、Python、Git、工具版本和路径是什么？
- 某个文件读取、命令执行、MCP 进程或桌面操作应该发生在哪个信任域？
- 远程执行意味着代码、命令和输出离开本机，是否经过授权与审计？
- 目标不可达、断线、进程残留或能力不支持时，如何显式失败而不是静默回退到本机？

如果先扩展文件读写、插件/MCP 或远程执行，而不先定义工作区，所有能力都会继续
把“本地 Windows”写死，之后必须返工。用户已确认：先做工作区模型，再做这些
扩展；记忆检索可以先行，但其记录必须预留工作区维度。

## 2. 决定

### 2.1 术语与关系

- **项目（Project）**：研究意图、项目策略、默认模型、run、产物与记忆的归属；
  不是执行位置。
- **工作区（Workspace）**：一个可执行目标及其根目录、环境、连接方式、能力与
  权限边界。工作区是执行位置，不是研究项目本身。
- **运行记录（Run）**：一次可追溯的尝试；必须记录 `workspace_id` 与启动时的
  环境快照（OS、架构、shell、Python、Git、关键工具版本、根路径）。
- **目标适配器（Target）**：后端内部对某类工作区的操作接口，不是用户可见的
  第四种实体。

已确认：**项目与工作区为一对多**。一个项目可以绑定 Windows 本机、WSL2 和远程
SSH 的多个工作区；项目必须有一个默认工作区，但每次 run 只能属于一个工作区。
工作区是否可被多个项目复用、以及删除工作区时的引用处理，列为 §5 未决项；同一
工作区同一时刻只允许一个写操作（由执行锁保证）。

### 2.2 三类工作区

控制面仍是 Windows 本机后台，继续只监听 `127.0.0.1`；不把后台部署到远端，也不
开放入站服务。三类工作区通过本地 target 适配器访问：

| 类型 | 本质 | 关键差异 | v1 范围 |
|---|---|---|---|
| `windows_local` | 当前本机 Windows | 现有路径、进程与权限模型 | 现有 `run_command` 基线；新增工作区登记与快照 |
| `wsl2` | 同一物理机的独立 Linux 用户空间 | 独立路径、用户、权限、进程树；需 `wsl.exe` 桥接 | 探测、执行、只读文件；不自动安装发行版 |
| `ssh_remote` | 经网络访问的远程主机 | 主机密钥、认证、断线、数据出机与远端残留进程 | 探测、只读、显式命令执行；系统 OpenSSH + SFTP |

“支持三类工作区”不等于“已支持远程自治”。任何未在当天真实目标上验证的能力
都写“未验证”，不得因为本地 mock 通过就宣称可用。

### 2.3 配置与密钥

- **主配置放在 Harness 本机目录**（例如 `home/workspaces.toml`，最终文件名在
  实现时确定），包含连接别名、类型、根路径、默认 shell、Python/工具路径、
  非密钥环境变量、排除路径、超时、默认能力与密钥引用。
- **仓库内可选 `.harness/workspace.toml`** 只允许放可共享、非密钥的项目级默认
  值（如排除路径、默认根相对路径）；不得放主机名、用户名、密钥、令牌或本机
  绝对路径。实现必须显式定义“本机覆盖仓库”的优先级与未知字段报错，不做静默
  合并。
- **密钥永不入仓**：SSH 私钥、passphrase、令牌只存操作系统凭证库或使用
  ssh-agent；配置只保存引用/别名与指纹。日志、事件、SQLite、审计、截图、
  argv、环境变量转储与错误详情都不得包含密钥。
- 工作区删除只删除 Harness 登记与本地配置，**绝不删除目标机文件、仓库或用户
  目录**；远端目录清理必须另行显式确认。

### 2.4 Target 契约与能力矩阵

Target 不是“所有操作都必须支持”的最低共同接口，而是带能力声明的适配器：

- `probe()`：返回可达性、OS/架构、shell、Python、Git、根路径与关键工具版本；
  只运行固定的只读探测，不执行用户命令。
- `run()`：在目标根内执行显式 argv/命令，返回退出码、stdout/stderr、耗时与
  中断状态；必须支持超时、取消和“停止结果未知”的显式状态。工作区绑定任务
  绝不静默回退到项目根；`workspace_id` 为空的历史任务继续按项目根执行。
- `list/read`：只读文件访问；路径必须限制在工作区根内，解析符号链接后再次
  校验，限制文件大小与编码，不跟随越界链接。
- `write`：**v1 不实现**；后续必须默认新修订、不覆盖原文件、显示 diff、逐次
  确认，并复用项目数据策略。
- `stop/kill`：按目标类型终止进程树；不能用“杀了直接子进程”冒充已停止。
- `capabilities`：显式列出 `probe`、`run`、`read`、`write`、`git`、`process`、
  `desktop` 等能力；UI 禁用不支持项，后端返回明确错误，不静默降级。

路径一律使用目标原生路径；Windows 路径、WSL 路径和 POSIX 路径不得字符串拼接。
UI 同时显示“本机登记路径”和“目标根路径”（如适用），避免把 `/mnt/f/...` 与
`F:\...` 当成同一个东西。

### 2.5 WSL2 边界

- 首版通过 `wsl.exe -d <distro> --cd <posix-cwd> --exec <absolute-executable>
  <args...>` 调用目标发行版；不经过 shell，发行版必须由用户显式选择，
  Harness 不自动安装、不自动升级、不擅自 `--terminate` 整个发行版。
- cwd 在提议时按发行版 POSIX 相对路径解析并限制在工作区根内；执行时重新校验
  已固定的绝对 cwd 仍在根内。可执行文件由目标内固定脚本解析为绝对路径，
  找不到或不可执行时显式失败。
- WSL 进程可能不随 Windows 侧父进程退出；取消/超时必须显式报告“已请求停止”
  与“停止结果未知”，不能假装已清理。PID 作用域标记为 `wsl_bridge`，界面
  明确它是 `wsl.exe` 桥接进程而不是 WSL 内进程。
- 根路径与 cwd 使用发行版内 POSIX 路径；首版不依赖 `\\wsl$` UNC 路径，文件
  读取/写入尚未开放，避免权限、性能和大小写语义混淆。
- WSL 仍属于本机数据边界，但跨了 OS 用户空间；文件与命令操作仍需审计。v1
  不宣称 WSL 是沙箱。

### 2.6 SSH 远程边界

已确认：**SSH 首版使用系统 OpenSSH + SFTP**，不引入第三方 SSH 库或远端常驻
helper。实现约束：

- 只主动出站，不开放入站端口；连接使用显式 host、port、user 与根路径。
- 严格主机密钥校验：使用明确的 `known_hosts`，`StrictHostKeyChecking=yes`；
  主机密钥不匹配、未知主机或认证失败一律 fail closed，不自动接受、不静默
  回退到密码或 `StrictHostKeyChecking=no`。
- 优先 ssh-agent；私钥路径与 passphrase 只通过 OS 凭证库/agent 使用，不进入
  argv、配置样例、日志或事件。首版不支持在 Harness 内代输密码。
- 非交互执行（`BatchMode=yes`），设置连接与命令超时；不支持 TTY、sudo 交互、
  端口转发管理或自动重连后继续。断线后的远端进程状态必须标“未知/可能残留”，
  不自动重放。
- 命令构造必须避免把用户输入拼进 shell 字符串；需要 shell 语义时使用明确的
  POSIX 引用规则并测试特殊字符。文件读取通过 SFTP，限制根路径与大小。
- v1 只做探测、只读与显式命令执行；远端写文件、MCP 常驻进程和桌面操作不在
  本阶段。

### 2.7 远程数据边界

远程工作区操作本身就是数据出机，不能复用 `CloudEgressGate` 的云模型语义：

- 首次连接工作区、每次远程命令执行与每次文件传输都要独立授权；不因“同一个
  工作区”自动复用上一次确认，不自动重试，不自动重连后继续。
- 审计记录工作区、类型、目标、根路径、操作类别、结果与时间；不记录密钥、
  完整环境变量或未授权正文。
- 远程命令可能读取远端数据并把输出带回本地；用户必须显式确认该次操作。
  本地项目若声明 `local_only`，不得自动选择远程工作区。
- 远端输出进入模型上下文前仍须经过项目级 `CloudEgressGate`；远程授权不等于
  云模型授权，两个门都要过。

### 2.8 UI 与审计

借鉴 Qoder 的信息架构，而不是复制其 IDE/插件市场：

- 左侧增加“工作区”视图：名称、类型徽标（Windows/WSL2/SSH）、可达状态、
  默认标记与所属项目；项目详情显示绑定的工作区。
- 工作区详情显示：环境快照、能力矩阵、默认根路径、最近 run、连接/探测结果、
  待处理的远程授权与失败原因。
- 右侧上下文按当前工作区聚合：环境、后台进程、最近产物、Gitea 工作区；
  后续再接入技能/MCP 与来源。
- 所有远程操作在 UI 中显示目标与影响范围；不支持的能力禁用并说明原因。
- 审计事件至少覆盖 `workspace.added/updated/removed`、`workspace.probe`、
  `workspace.connect/disconnect`、`workspace.command`、`workspace.transfer`、
  `workspace.failed`；错误详情不含密钥。

### 2.9 非目标

本 TDR 不实现：多用户、远程后台、入站服务、自动 SSH 隧道、自动安装 WSL
发行版或远端软件、远端桌面控制、完整沙箱/网络隔离、插件市场、云同步、
自动重连后继续、自动重试、自动合并或自我批准。

### 2.10 v1 冻结 schema、错误码与审计字段（T-016A）

2026-12-04 冻结以下最小契约；T-016B 首先实现 `windows_local` 与 `wsl2`，
SSH 字段留到 T-016C，未实现的能力必须在能力矩阵中显式为 `false`。

**注册表文件 `home/workspaces.json`（版本 2，严格 JSON；T-016C 起）**

```json
{
  "version": 2,
  "workspaces": [
    {
      "id": "32 位小写十六进制",
      "project_id": "32 位小写十六进制",
      "name": "显示名",
      "kind": "windows_local | wsl2 | ssh_remote",
      "root": "目标原生绝对路径",
      "distro": "WSL 发行版名；其他类型为空字符串",
      "ssh": {
        "host": "主机名或 ~/.ssh/config 别名",
        "port": 22,
        "user": "远端用户名",
        "known_hosts": "本机绝对路径"
      },
      "created_at": "ISO-8601 UTC",
      "updated_at": "ISO-8601 UTC"
    }
  ]
}
```

- `ssh` 仅 `ssh_remote` 必填；其他类型为 `null`/缺省。私钥、passphrase 与令牌
  永远不写入注册表；`known_hosts` 是本机公开路径，不是密钥。
- T-016C 仍接受 **version 1** 条目（无 `ssh` 字段）并在下次写入时升级为
  version 2；未知版本、未知字段、字段与 kind 不一致一律显式失败。
- 单文件最多 50 个工作区；重复 id、同一项目内重复名一律显式失败，不静默修正。
- `windows_local` 的 `root` 必须是已存在目录的规范绝对路径，不能是文件系统根；
  `wsl2` 与 `ssh_remote` 的 `root` 必须是规范化 POSIX 绝对路径（拒绝 `..`
  越界），创建时不要求目录已存在，由探测报告 `root_exists`。
- `wsl2` 必须提供发行版名；`ssh_remote` 必须提供 host/port/user/known_hosts，
  且创建时 `known_hosts` 必须是已存在的本机文件。发行版与 SSH 目标均由用户
  显式选择，不自动安装或启动。
- 删除工作区只删除注册表条目；**绝不删除目标机文件、仓库或用户目录**。
- 仓库内 `.harness/workspace.toml` 覆盖机制不在 T-016B1 实现；主配置只认
  Harness 本机目录，避免提前固化优先级。

**稳定错误码（API detail 与审计 `error_type`）**

| 错误码 | HTTP | 含义 |
|---|---|---|
| `workspace_not_found` | 404 | 工作区 id 不存在 |
| `workspace_project_not_found` | 404 | 绑定项目不存在 |
| `workspace_name_exists` | 409 | 同一项目内工作区名重复 |
| `workspace_project_mismatch` | 409 | 任务的 project 与工作区所属项目冲突 |
| `workspace_limit_reached` | 409 | 工作区数量达到上限 50 |
| `workspace_kind_not_supported` | 400 | 未知或 v1 未支持的 kind |
| `workspace_root_invalid` | 400 | 根路径格式/规范不符合 kind |
| `workspace_distro_required` | 400 | WSL2 缺少发行版或本地工作区误填 |
| `workspace_registry_invalid` | 500 | 注册表损坏或版本/字段不受支持 |
| `wsl_unavailable` | 200（探测结果） | 当前主机找不到 `wsl.exe` |
| `wsl_probe_failed` | 200（探测结果） | WSL 命令失败或发行版不可用 |
| `workspace_root_not_found` | 200（探测结果） | 目标根不存在或不可读 |
| `workspace_probe_timeout` | 200（探测结果） | 探测超时；不自动重试 |
| `workspace_changed` | 409 | 动作批准后工作区被删除、改名或目标字段变化 |
| `workspace_cwd_invalid` | 400 | cwd 越界或 WSL 内不存在/不可进入 |
| `executable_not_found` | 400 | WSL 内找不到可执行文件或不可执行 |
| `workspace_target_unavailable` | 409/500 | `wsl.exe` 缺失、目标检查超时或注册表未接入 |
| `workspace_ssh_required` | 400 | `ssh_remote` 缺少 SSH 配置 |
| `workspace_ssh_invalid` | 400 | SSH 字段非法或 `known_hosts` 不是已存在文件 |
| `ssh_unavailable` | 502 | 本机找不到系统 OpenSSH 客户端 |
| `ssh_unreachable` | 502 | 连接被拒绝、超时或主机不可达；不自动重试 |
| `ssh_auth_failed` | 502 | 公钥/agent 认证失败；不回退密码 |
| `ssh_host_key_mismatch` | 502 | 未知主机或主机密钥变化；fail closed |
| `ssh_probe_failed` | 200（探测结果） | 其他 SSH 探测失败 |
| `sftp_unavailable` | 200（探测结果） | SSH 可达但 SFTP 子系统不可用 |
| `ssh_transfer_failed` | 502 | SFTP 命令失败或输出不完整 |
| `ssh_realpath_failed` | 502 | 远端无法解析符号链接（如缺少 `readlink -f`） |
| `workspace_authorization_required` | 400 | 文件传输未携带本次显式授权 |
| `workspace_read_not_supported` | 400 | 非 SSH 工作区请求远程文件读取 |
| `workspace_path_invalid` | 400 | 路径语法非法或包含反斜杠/控制字符 |
| `workspace_path_outside_root` | 400 | 词法或符号链接解析后越出工作区根 |
| `workspace_path_not_found` | 404 | 远端路径不存在 |
| `workspace_permission_denied` | 403 | 远端路径权限不足 |
| `workspace_not_a_directory` | 400 | 目录列表目标不是目录 |
| `workspace_not_a_file` | 400 | 文件读取目标不是普通文件 |
| `workspace_file_too_large` | 400 | 超过 256 KiB 文本读取上限 |
| `workspace_file_size_unknown` | 400 | 无法确认文件大小，拒绝读取 |
| `workspace_file_binary` | 400 | 疑似二进制，首版只读 UTF-8 |
| `workspace_file_encoding_invalid` | 400 | 不是有效 UTF-8 |
| `workspace_filename_unsupported` | 400 | 文件名含控制字符，无法安全展示 |
| `workspace_transfer_timeout` | 502 | SSH/SFTP 传输超时；不自动重试 |

探测失败不是服务器错误：API 返回 200 的 `WorkspaceProbe`，由
`reachable=false`、`error_type` 与 `error_detail` 说明；创建/删除/注册表错误
使用上表 HTTP 状态。执行前预检失败不启动进程，并写 `workspace.command`
审计（`phase=preflight`、`result=failed`）。

**能力矩阵 v1（T-016B2）**

| 能力 | windows_local | wsl2 |
|---|---|---|
| `probe` | true | true |
| `run` | true | true |
| `read` | false | false |
| `write` | false | false |
| `git` | 按探测 | 按探测 |
| `process` | false | false |
| `desktop` | false | false |

上表为 T-016B2 阶段；`run=true` 表示 `run_command` 已通过工作区 target 路由
到目标根。SSH 只读能力见 T-016C 实现记录：`probe/read/git` 按探测结果，
`run/write/process/desktop` 仍为 false。Windows/WSL2 的 `read`、`write`、
`process`、`desktop` 仍未实现。空 `workspace_id` 的历史任务继续按项目根执行，
不因本阶段切换而改变位置。

**审计字段（`data/audit.jsonl`）**

- `workspace.added`、`workspace.removed`：`workspace_id`、`project_id`、`kind`、
  `root`、`name`、结果。
- `workspace.probe`：`workspace_id`、`project_id`、`kind`、`reachable`、
  `root_exists`、`error_type`、`duration_ms`、结果。
- `workspace.command`：仅工作区绑定动作；`workspace_id`、`workspace_name`、
  `project_id`、`kind`、`root`、`action_id`、`phase`（`preflight`/`started`/
  `finished`）、`result`；结束时另记退出码、耗时、错误类型与 `stop_result`。
  **不记录 argv、环境变量、stdout/stderr 正文或密钥。**
- 不记录密钥、完整环境变量、SSH 私钥、passphrase、令牌或文件正文；错误详情
  只保留受控短文本。

## 3. 分阶段实施

1. **T-016A 设计冻结**：本 TDR 评审；确定配置 schema、错误码与审计字段。
2. **T-016B 本机与 WSL2**：工作区登记/探测/状态/UI；将现有 `run_command`
   路由到 target 抽象；WSL 只读文件与显式执行。仍不写文件。
3. **T-016C SSH 只读**：系统 OpenSSH/SFTP 连接、主机密钥校验、探测与只读；
   真实一次性主机验收。
4. **T-016D SSH 执行**：显式命令执行、超时、取消、进程树/残留状态与远程授权
   审计；不自动重连。
5. **后续**：T-018 只读文件工具（`list_files`/`read_file`，2026-12-04 实现并
   验收，三端目标）、文件写入（默认新修订、不覆盖、diff 预览、逐次确认）、
   MCP/插件、桌面操作（仅 Windows 本地，另立 TDR）；执行边界加固与这些阶段
   同步进行。

记忆检索（T-017）可以先行；其索引与记录从第一版起必须保留 `workspace_id`、
目标类型与环境快照字段，避免后续迁移。

## 4. 验收与证据

- 单元/契约测试：三类 target 的 fake 实现、能力矩阵、路径越界、主机密钥
  不匹配、超时/取消、停止结果未知、审计不含密钥。
- 真实 WSL2：指定发行版探测、只读文件、显式命令、超时停止与断线状态；
  记录发行版、内核、Python 与日期。
- 真实 SSH：一次性测试主机（或用户明确授权的测试目录）完成连接、探测、
  只读、命令执行、主机密钥不匹配拒绝与断线状态；记录主机别名、根路径与日期，
  不记录密钥。
- UI：工作区列表/详情、能力禁用、远程授权提示、1440/390 视口无横向溢出。
- 未在真实目标上跑过的项目一律写“未验证”；mock、单测和文件存在不能替代
  实机证据。

## 5. 未决事项

- 工作区主配置文件名 `workspaces.json` 与 schema 已在 §2.10 冻结；仓库内可选
  `.harness/workspace.toml` 的读取与优先级仍未实现。
- SSH 私钥/passphrase 的具体保存方式与 ssh-agent 跨 Windows/WSL 的行为。
- WSL 文件读取与命令执行的实现细节（`wsl.exe --exec` 桥接的输入注入、退出码、
  编码与性能边界）；只读文件工具已用固定 Python 脚本实现（T-018），WSL 写入
  仍未实现。
- 远程命令/文件传输的授权粒度是否需要“单次会话授权 + 每次操作确认”的组合。
- 工作区是否允许一个工作区绑定多个项目；v1 按一个工作区归属一个项目实现，
  如放宽需新决策。删除工作区目前只删除注册表，任务中的 `workspace_id`
  仍保留为历史引用。
- 是否为远端提供可选的版本化 helper；首版明确不提供。

## 6. 实施记录

- 2026-12-02：完成决策草案与用户四项边界确认。
- 2026-12-04：T-016A 评审通过，§2.10 冻结注册表 schema、错误码、能力矩阵与
  审计字段。
- 2026-12-04：T-016B1 实现并通过本机验收证据：
  - 后端 `workspaces.py`：严格读取/原子写入 `home/workspaces.json`（version 1，
    未知字段拒绝，最多 50 个），本机与 WSL2 根路径校验，Windows 本机与 WSL2
    只读探测（系统、架构、发行版、Shell、Python、Git、根路径存在性），稳定
    错误码与耗时；审计 `workspace.added/removed/probe`，不含密钥。
  - API：`GET/POST /api/workspaces`、`GET/DELETE /api/workspaces/{id}`、
    `POST /api/workspaces/{id}/probe`；新建任务可携带 `workspace_id`，项目由
    工作区继承，不一致时 409。
  - `runs.workspace_id` 持久化（旧库自动迁移），事件、产物与记忆索引携带
    同一标识；前端新增「工作区」面板（登记、列表、探测、删除）。
  - 真实 WSL2 证据：Ubuntu 26.04.1 LTS、x86_64、Python 3.14.4、Git 2.53.0、
    根路径 `/home/chisato` 存在；Windows 本机探测通过。证据
    `build/wsl-evidence-20261204/api-evidence.json`。
  - 能力矩阵保持 `probe=true`、`run/read/write/process/desktop=false`
    （该阶段；T-016B2 起 `run=true`，见下），
    Git 能力按探测结果返回。**未实现**：`run_command` 的 target 路由与 WSL2
    执行（T-016B2，后已实现）、文件读写、进程与桌面能力、SSH 工作区（T-016C/D）；
    不得据此宣称三端工作区或远程执行可用。
- 2026-12-04：T-016B2 实现并通过本机与真实 WSL2 证据：
  - `run_command` 提议与执行统一经过 target 解析；动作固定工作区快照字段，
    批准后工作区删除/改名/目标变化显式 409 `workspace_changed`，不回退。
  - WSL2 使用 `wsl.exe -d <distro> --cd <posix-cwd> --exec <absolute> <args>`
    执行，不经过 shell；cwd 限制在工作区根内，目标内可执行文件预解析为绝对
    路径；超时/取消只终止 `wsl.exe` 桥接并标记 `stop_result=unknown`。
  - 空 `workspace_id` 历史任务保持项目根行为；Windows 本机工作区与旧项目根
    均通过真实包执行验证。
  - 能力矩阵 `run` 在 `windows_local`/`wsl2` 探测可达时开放；前端新增工作区
    绑定建任务与目标/停止结果展示。
  - 测试：Python 205 passed，前端 62 passed / 13 文件；ruff 与 mypy 通过。
  - 真实证据：WSL Ubuntu 26.04.1 目标根写入与 stdout、取消后停止结果未知、
    Windows 本机工作区与旧项目根执行；审计 6 条 `workspace.command`，不含
    argv。摘要 `build/win-verify-t016b2-source.json`、`...-exe.json`、Linux
    `build/linux-evidence-t016b2/onefile.json` 与 `deb.json`，UI 截图
    `build/ui-smoke-t016b2/0*.png`。
  - 三份分发包复验：Windows `dist/Harness.exe`、Linux one-file
    `dist/Harness`、`dist/harness-workbench_0.0.1_amd64.deb`；SHA-256 见
    `docs/STATUS.md`。
  - **仍未实现**：文件读写、进程树终止、桌面能力、SSH 工作区（T-016C/D）；
    不得据此宣称三端工作区或远程执行可用。
- 2026-12-04：用户批准 T-016B2（回复“批准 T-016B2，继续推进吧”）；状态
  `Done`，实现随 `85bdcc3`、审批文档随 `ffc01c1` 提交；`AGENTS.md` §6 基线
  经批准同步为 205 / 62（13 文件，mypy 25 源文件）。
- 2026-12-04：T-016C SSH 只读实现（真实实验室探测/列表/读取通过，2026-12-04 用户验收）：
  - 注册表升级到 version 2，新增 `ssh` 字段并兼容读取 version 1；SSH 创建时
    校验 host/port/user、远端 POSIX 根与本机已存在的 `known_hosts`。
  - 系统 OpenSSH：`ssh -T`、`BatchMode=yes`、`PreferredAuthentications=publickey`、
    `StrictHostKeyChecking=yes`、显式 `UserKnownHostsFile`、`UpdateHostKeys=no`、
    `ClearAllForwardings=yes`、连接/命令超时与单次尝试；不传 `-i`，不回退密码，
    不自动重试或重连。
  - 探测复用固定只读脚本，SFTP `cd <root>` 通过才把 `read` 标为真；认证失败、
    未知主机/密钥变化、连接失败与 SFTP 不可用均为显式错误。登记不会自动连接，
    探测由用户在 UI 单独触发并写入 `workspace.probe` 审计；文件列表/读取仍由
    后端强制 `authorize=true`，不复用探测授权。
  - `POST /api/workspaces/{id}/files/list|read`：每次必须 `authorize=true`；
    路径按词法限制在根内，并用远端 `readlink -f` 解析符号链接后再次校验；
    `list` 最多返回 200 项；`read` 仅 UTF-8 文本、最多 256 KiB，拒绝二进制/
    未知大小；审计 `workspace.transfer` 记录操作、路径、结果、耗时与字节数，
    不含文件正文、密钥或完整环境变量。
  - 前端工作区面板开放 SSH 登记（host/port/user/known_hosts）、探测与显式
    确认的目录/文件读取；首版只接受 ssh-agent/默认密钥，不提供密码输入或回退；
    SSH `run/write/process/desktop` 仍为 `false`。
  - 用户首次对实验室主机探测返回 `Permission denied (publickey,password)`，
    据此修正错误映射：认证失败映射 `ssh_auth_failed`，探测未连接成功时根路径
    显示“未知”而非“不存在”。
  - 真实实验室目标（用户逐次授权；`bit118@10.50.84.132:7000`，根
    `/data2/projectDir/vista/project1/d2l-zh`，临时 home
    `build/harness-t016c-live-s5hojkxp`，端口 30066）：Windows OpenSSH +
    ssh-agent 探测成功（Ubuntu 20.04.6 LTS、Python 3.11.7、Git 2.25.1；
    `probe/read/git=true`，`run/write/process/desktop=false`）；根列表 5 项，
    子目录 25/25/26/25/1 项；授权读取 `学习笔记/00-导论讲义.md` 29,068 字节、
    UTF-8 14,448 字符、SHA-256
    `f7b92d0f8a2a68ca3abc888b48a4b9939ae5db7bb60fa4e7363c6aa48e87226c`；
    未授权 read 与 `../outside.txt` 越界均 400；审计 explicit、成功 ok、无正文。
    远程 `ls -l` 的掩码权限位 `-rw-******` 暴露解析缺陷，修正正则并新增回归
    测试后读取成功。证据 `build/live-t016c-{probe-list,children,read}.json`。
    Git Bash 启动时 PATH 会先命中 MSYS `ssh.exe`，无法访问 Windows
    ssh-agent；本次将 Windows OpenSSH 置前，正常桌面/PowerShell 不受影响。
  - 测试：Python 215 passed、前端 65 passed / 13 文件；ruff 与 mypy 通过；
    本机真实 OpenSSH 对关闭端口的探测返回 `ssh_unreachable`（fail closed）。
  - 分发包复验（2026-12-04，真实主机解析修复后重建）：`dist/Harness.exe`
    21,679,719 字节 SHA-256
    `bf1759cea22b5e47ebfc3b10dc2316e75ad49fe41a16f3f727c5c4831773ad8b`；
    `Harness-linux-x86_64` 23,904,904 字节 SHA-256
    `47c4908ffaa5f8c4140ccbfb6075ed1df08437f37f6b238cfcd62543a9ec84e7`；
    `.deb` 23,566,050 字节 SHA-256
    `e0846bd5540a7fdc371bf8006939786390dcee798716654d200b64f375733e67`。
    Windows 包与 Linux one-file/解包 `.deb` 均验证静态资源
    `index-Dt-_08wS.js`、未认证 401、bootstrap、SSH 探测 `ssh_unreachable`、
    未授权 400、授权后 502、审计无正文与 `--stop`；摘要
    `build/win-verify-t016c-exe.json`，日志
    `build/linux-verify-t016c-parser-*.log`。headless Edge UI 冒烟验证 SSH
    登记、失败探测（根路径“未知”）、读取前授权确认与错误显示，1440×960 无
    横向溢出（`build/ui-smoke-t016c-r4/`，仓库忽略）。
  - 失败路径（2026-12-04，客户端真实执行；未改服务器）：临时假
    `known_hosts` 使探测返回 `ssh_host_key_mismatch`，审计 0 条 transfer、
    无正文，假私钥已删除（`build/live-t016c-hostkey.json`）；本机 TCP 代理
    在读取 16 KiB 后切断，读取返回 502 `ssh_unreachable`，审计
    failed/explicit/0 字节、无正文且未自动重试
    （`build/live-t016c-disconnect.json`）。
  - 真实成功路径 UI（2026-12-04，打包 exe，home
    `build/ui-smoke-t016c-r5/home`，端口 51502）：探测可达；根列表 5 项、
    `学习笔记` 子目录 1 项；两次授权确认；无文件预览、未读正文；1440×960 与
    390×844 均无横向溢出，控制台 0 error；审计 1 条 probe ok + 2 条 list
    explicit ok，无 content；`--stop` 清理 runtime 与端口。证据
    `build/ui-smoke-t016c-r5/`（仓库忽略）。
  - **仍未验证/未实现**：UI 成功冒烟只列目录、不读正文；主机密钥不匹配
    （模拟）/代理断线未在 UI 重复；删除确认与 390 窄屏下的失败态未单独复验；
    T-016C 阶段的命令执行、远端取消/残留与远程写入尚未实现（后续见下条）。
- 2026-12-04：T-016D SSH 显式命令执行实现（失败关闭与三份分发包复验通过；
  真实远程执行待用户逐次授权与验收）：
  - `run_command` 可绑定 `ssh_remote` 工作区；动作创建只做本机校验，不连接
    远端；批准后执行前运行固定只读预检（`readlink -f`/`pwd -P`/`command -v`），
    远端 cwd 必须落在工作区根内，可执行文件必须存在且可执行，失败不启动进程。
  - 执行使用单个系统 OpenSSH 进程，`/bin/sh -c` 接收脚本与位置参数；每个远端
    词 POSIX 单引号转义，不把 argv 拼入未转义 shell 文本；无 TTY/交互 shell、
    无 `-i`、无密码回退、无端口转发、不自动重连。
  - 超时/取消/后端中断只终止本机 ssh 客户端，`stop_result=unknown` 并提示
    远端可能残留；启动后连接丢失同样未知；主机密钥/认证失败发生在启动前，
    标为 `not_started`；ssh 自身 255 映射稳定错误类型，远端命令退出码原样记录。
  - `workspace.command` 审计记录阶段、结果与错误类型，不含 argv/输出；SSH
    探测在根存在且可执行时开放 `run=true`，写/进程/桌面仍为 false。
  - 测试：Python 222 passed、前端 66 passed / 13 文件；ruff 与 mypy 通过。
  - 失败关闭证据（2026-12-04）：源码与 exe 对不可达目标创建并批准 SSH 动作，
    执行返回 502 `ssh_unreachable`；动作 `failed`、无 pid/stdout、无
    `action.started`，审计 `preflight/failed` 无 argv。摘要
    `build/win-verify-t016d-source.json`、`win-verify-t016d-exe.json`。
  - UI 冒烟（2026-12-04，打包 exe，headless Edge）：动作面板显示 SSH 目标、
    无沙箱/无 TTY/远端残留提示；批准并执行后显示“SSH 目标不可达。”，刷新后
    动作失败、无 running pid；1440/390 无横向溢出，控制台 0 error。证据
    `build/ui-smoke-t016d/result.json` 与截图（仓库忽略）。
  - 分发包复验：`dist/Harness.exe` 21,682,340 字节 SHA-256
    `6222c890…`；`dist/Harness` 24,078,976 字节 SHA-256 `44453477…`；
    `.deb` 23,744,058 字节 SHA-256 `e212460f…`；三份包均验证 health、新资源、
    未认证 401、bootstrap、SSH 动作失败关闭与 `--stop`。
  - **仍未验证/未实现**：真实实验室主机未执行任何远程命令；成功、超时、取消、
    远端残留与 UI 成功路径待用户逐次授权并另取证据；文件写入、进程树、桌面、
    自动重连与交互 shell 不在本阶段。
  - 2026-12-04：用户验收 T-016D（回复“验收 T-016D 并更新 AGENTS.md 测试基线”），
    状态 `Done`；`AGENTS.md` §6 基线同步为 **222 / 66**（13 文件，mypy 25
    源文件）。真实远程执行仍未授权。
- 2026-12-04：T-018 只读文件工具 v0 实现（用户确认“模型工具＋三端”“按名拒绝
  ＋排除目录”；三份分发包与 UI 冒烟通过，同日用户验收）：
  - 新增一等模型工具 `list_files`/`read_file`，进入项目工具白名单；模型只提议，
    继续沿用待批准动作、逐次审批与执行三段式，文件动作同步执行且
    `pid_scope=file`，不启动进程。执行目标覆盖 `windows_local`、`wsl2` 与
    `ssh_remote`；SSH 复用 T-016C 的 SFTP 通道，真实远端未执行。
  - 列目录最多 200 项并排除 `.git`/`.venv`/`node_modules`/`__pycache__`；
    读文件仅 UTF-8、最多 256 KiB；`realpath` 根内校验与符号链接复核；按名拒绝
    `.env`、`id_rsa`、`*.pem`、`credentials` 等敏感文件；拒绝排除目录、根外
    路径与不存在路径，错误类型显式。
  - 结果写入内容寻址产物（`action-<id>-listing.json`/`action-<id>-file.txt`），
    动作/审计不含文件正文；Agent 续跑只回填有界预览（文件正文前 16 KiB），
    新增 `logs`/`metadata` 数据类，`read_file` 另加 `code`，发送前仍过
    `CloudEgressGate`。
  - 测试：Python 231 passed、前端 67 passed / 13 文件；ruff 与 mypy 通过。
  - 真实证据（2026-12-04）：源码与打包 exe 均完成 Windows 本机与真实 WSL2
    列目录/读文件、敏感/排除/根外拒绝、审计无正文与 `--stop`；Linux one-file
    与 `.deb` 解包二进制完成本机文件动作与拒绝路径；三份分发包重建并复验，
    摘要 `build/win-verify-t018-{source,exe}.json`，日志
    `build/linux-verify-t018-*.log`；UI 冒烟结果
    `build/ui-smoke-t018/result.json`（仓库忽略）。
  - **仍未验证/未实现**：真实 SSH 文件动作（需逐次授权）、真实模型往返、
    文件写入、文件搜索、内容扫描、沙箱与桌面；进程树终止随后由 T-019 覆盖
    （Windows 本机/POSIX/WSL2，SSH 远端仍 `unknown`，不是沙箱）。
  - 分发包：`dist/Harness.exe` 21,700,265 字节 SHA-256 `8fcffdbc…`；
    `dist/Harness` 24,095,408 字节 SHA-256 `bcc2c4da…`；`.deb` 23,760,830
    字节 SHA-256 `7a8bbc08…`。
  - 状态 `Done`（2026-12-04 用户验收：反馈“没问题，继续吧”）；
    `AGENTS.md` §6 基线同步为 231 / 67。
- 2026-12-04：T-019 执行边界加固（用户选择“扩展到 WSL2”）：
  - Windows 本机：`Popen` 后绑定 Job Object，超时/取消/后台关闭终止整棵
    进程树，确认成功记 `process_tree_terminated`；绑定失败回退
    `direct_child_terminated`。
  - POSIX：独立会话/进程组 TERM→KILL，确认组消失。
  - WSL2：固定 Python 包装器 `setsid` + PGID 文件 + 独立 kill 脚本，确认组
    消失后删除 PGID 文件并释放本机 `wsl.exe` 桥接；不重启发行版。
  - SSH：仍只终止本机客户端，远端保持 `unknown`；不是沙箱。
  - 真实 Windows/WSL2/POSIX、三份分发包与 UI 冒烟通过；Python **233 / 1
    skipped**、前端 **68 / 13**；TDR-019 已接受，任务状态 `Review`，
    **待用户验收**。
