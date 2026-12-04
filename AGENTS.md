# AGENTS.md — Harness agent 强制入口

> 版本 0.8（2026-12-04；T-022/T-014 已验收；T-021 D2 已实现待验收；测试基线 270 / 83 / 28）。工作名 **Harness**；正式名称、许可证与开源时间由用户决定。
> 这是 Harness 专属契约，不沿用其他项目的纪律；修改必须由用户批准。
> 当前实现 agent：Qoder。用户是唯一产品负责人、验收人与推送授权人。

本文件是所有 AI agent 进入本仓库的入口。开始任务前必须按顺序阅读；
聊天记录、旧交接、记忆和“上次好像是这样”都不能替代仓库事实。

## 1. 必读顺序

1. 本文件。
2. [docs/STATUS.md](docs/STATUS.md) — 当前能力、验证结果与工程债的唯一事实源。
3. [docs/WORKBOARD.md](docs/WORKBOARD.md) — 任务、负责人、状态与证据。
4. 与任务相关的决策：[TDR-001 技术栈](docs/decisions/TDR-001-tech-stack.md)、
   [TDR-002 回环端口与会话](docs/decisions/TDR-002-loopback-port.md)、
   [TDR-003 跨平台凭证存储](docs/decisions/TDR-003-credential-storage.md)、
   [TDR-015 Gitea 集成](docs/decisions/TDR-015-gitea-integration.md)、
   [TDR-016 工作区模型与三端执行目标](docs/decisions/TDR-016-workspace-model.md)。
5. [docs/COLLABORATION.md](docs/COLLABORATION.md) — 通用协作细节；与本文冲突时以本文为准。
6. [Harness项目搭建交接书.md](Harness项目搭建交接书.md) — 设计输入与需求样本，
   不是当前实现状态。
7. 最新的 `docs/HANDOFF-*.md`（若存在）— 仅作当次会话交接背景，不替代
   `STATUS.md` 与当天证据。

不要从本文件推断“已经实现”。能力只以 `STATUS.md` 和当天可复现证据为准。

## 2. 产品边界

Harness 是给一位研究者的个人 Agent Harness，当前只承诺 **Windows 11 本机运行**：
Windows 启动器 + 本机 Python 后台 + 系统浏览器 Web UI。后台只监听 `127.0.0.1`，
端口优先 `4276–4279`（用户 2026-11-29 确认）；不提供局域网服务、远程指挥、
即时通讯网关或云控制台。用户选择云模型时，由本机后台主动访问厂商 API。

**Workspace v1（TDR-016 已评审）**增加 WSL2 与远程 SSH 执行目标：
控制面仍是本地回环后台，远程只主动出站，不部署远端后台、不开放入站服务。
项目与工作区一对多；工作区配置以本机目录为主，密钥永不入仓；SSH 首版使用
系统 OpenSSH + SFTP；远程工作区按数据出机逐次授权并审计。登记/探测、Windows/WSL2
命令执行、SSH 只读、SSH 显式命令执行、只读文件工具与进程树终止已分阶段实现；
文件写入、SSH 真实远程成功路径、远端进程树与桌面仍未实现。未在真实目标取得
当天证据的能力，不得宣称可用。

产品成功标准：隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本和
验证结果，并从合适的位置继续。任务身份、事件、产物、模型标识和失败位置必须可追溯。

未来目标是扩展到 Windows 桌面应用、Ubuntu 与三类工作区。因此当前代码遵守
跨平台约束：核心不得依赖 Windows 专有 API；COM、注册表、启动器、OS 凭证、
WSL 桥接与 SSH 等差异必须隔离在适配层；路径使用目标原生表示，不写死盘符；
Ubuntu、WSL2 与 SSH 能力在真实验证前一律标“未验证”。

非目标：多用户、公网访问、远程入站控制面、云端常驻控制面、模型供应商锁定。

## 3. 红线（不可协商）

1. **无证据不宣称能力。** 只有当天实际命令输出、结果与产物路径才算验证；
   mock、单测、文件存在或历史报告不能替代真实进程、真实模型或实机验收。
2. **禁止覆盖原始输入。** 默认写入独立的新修订或新产物；覆盖必须走显式确认。
3. **禁止静默丢弃**不认识的器件、字段、事件、版本或失败；必须显式报错、记录或隔离。
4. **数据出机必须先过项目策略。** 代码、日志、截图、记忆检索结果都可能进入模型上下文；
   没有项目策略与用户授权，不得发送给云模型。仅本地项目禁止自动回退到云模型。
   远程工作区（SSH/WSL2）的连接、命令与文件传输同样属于数据出机，按 TDR-016
   逐次授权并审计；远程授权不等于云模型授权，两道门都要过。
5. **密钥与凭据不得落盘到仓库。** API key、令牌、cookie 不得进入源码、配置样例、
   SQLite、事件日志、截图、前端存储或提交历史。默认存入操作系统凭证库
   （Windows Credential Manager；Ubuntu 的 Secret Service），只把别名与指纹写入配置；
   具体方案见已批准的 TDR-003。`runtime.json` 只存在于被忽略的本机运行目录。
6. **Git 操作必须授权。** 不推送、不改写已提交历史、不修改全局 Git 身份、
   不创建任务分支，除非用户明确要求。禁止 `force push`、`reset --hard`、
   `clean -f` 等可能破坏他人工作的操作。当前仓库只有 `main`；单人阶段在 `main`
   小步提交，不设 `dev` 分支。agent 默认只改工作区，由用户审阅后提交；
   用户明确要求代为提交时，提交信息必须含 `Agent: qoder` trailer。
7. **开发期 GUI 自动化受控（用户 2026-11-29 确认采用 B 方案）。** 产品运行期的
   桌面控制是未来的显式授权能力，必须有权限范围、审计事件和停止手段，另立 TDR；
   未实现前不得宣称。开发期默认禁止用 OS 级鼠标、键盘、UIA、窗口消息、AutoHotkey、
   PowerShell SendKeys 等自动化绕过 API、CLI 或测试来完成开发任务。
   允许使用应用内浏览器对本地回环 UI 做点击、截图与控制台检查，作为 UI 验收证据；
   但不得借此绕过登录、权限或数据出机策略。确需 OS 级桌面操作（安装器、
   系统对话框、厂商 GUI）时，先取得用户当次同意，在 `WORKBOARD` 记录目的、
   范围、时限与证据；禁止代输密码或密钥，禁止操作无关窗口。
8. **不得用占位实现冒充完成。** 读取、导出、仿真、静态页或 mock 不能替代明确要求的
   原生编辑、真实调用或实机能力；范围缩小必须由用户批准并写入 TDR。
9. **代码一动，三份包必须当天重建并复验（用户 2026-12-04 要求写入规则）。**
   触发条件包括 `src/`、`frontend/`、`packaging/`、随包静态资源或任何进入产物的
   文件变更；交付物为 Windows `dist\Harness.exe`、Linux one-file `dist/Harness`
   （并同步 `dist/Harness-linux-x86_64` 副本）与 `.deb`。至少复验 health、根页面/
   静态资源、未认证 401、bootstrap 与 `--stop`，并把哈希与日志路径写入
   `STATUS.md` / `WORKBOARD.md`。纯文档改动可豁免，但回复中必须明确写出
   “本轮未改代码，未重建分发包”。不得只重建其中一个包或只更新源码。

## 4. 协作通道

- 任务状态只写在 `docs/WORKBOARD.md`；认领前先跑 `git status --short --branch`。
- 能力与验证事实只写在 `docs/STATUS.md`，不在多份文档重复维护。
- 已批准的技术决策写入 `docs/decisions/TDR-*.md`；范围变化用新 TDR 取代旧结论。
- 每个改动必须能在 `CHANGELOG.md` 的 `Unreleased` 找到记录。
- 关键决策不得只留在聊天中。
- 同一时刻每人最多 1 个 `In Progress`；同一文件同一时刻只能有一个作者。
- 当前只有 Qoder 一个实现 agent；用户承担复核与推送前确认。作者不能自审。
- 默认不自动提交、不推送；用户明确要求时才执行。发现问题用后续提交修正，
  不改写已推送历史。

## 5. 完成定义（DoD）

一项任务只有同时满足以下条件才算完成：

1. 改动范围与 WORKBOARD 登记一致，没有顺手夹带无关修改。
2. 新增或更新对应测试；纯文档任务除外。
3. `CHANGELOG.md` 的 `Unreleased` 有记录。
4. 全量非 live 回归通过：`pytest`、`ruff check .`、`mypy`。
5. **代码、前端、打包配置或随包资源发生变化时，必须重建并复验三份分发包**
   （Windows `dist\Harness.exe`、Linux one-file、`.deb`），至少覆盖 health、
   根页面/静态资源、未认证 401、bootstrap 与 `--stop`，并在 STATUS/WORKBOARD
   记录哈希与日志路径。纯文档改动可豁免；用户不需要逐次提醒。
6. 涉及能力或边界变化时，更新 `docs/STATUS.md`。
7. 在 WORKBOARD 写入结果与证据路径（命令、输出摘要、产物目录）。
8. 若用户授权提交，提交信息含 `Agent: qoder`（或实际 agent 标识）trailer。

真实模型、浏览器、硬件或外部软件的能力必须附当天证据；没有当天运行就写“未验证”。
禁止通过跳过、删除或放宽测试来“通过”。

## 6. 常用命令（Windows，当前已验证）

```powershell
# 接手前检查
git status --short --branch

# 测试（2026-12-04 T-022/T-014 验收后基线：270 passed / 1 skipped；前端 83 passed / 15 文件；mypy 28 源文件；T-021 D2 实现后当前 277 passed / 29 源文件，待 D2 验收后切换）
.\.venv\Scripts\python.exe -m pytest

# Lint 与类型检查（strict）
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m mypy

# 启动本机后台（默认 127.0.0.1:4276，占用时回退）
.\.venv\Scripts\python.exe -m harness

# 无浏览器启动（冒烟 / CI）
.\.venv\Scripts\python.exe -m harness --no-browser

# 分发包（代码/前端/打包配置/随包资源变更后必须执行；红线 9）
.\packaging\windows\build.ps1
# Linux 在 WSL Ubuntu 26.04 或原生 Ubuntu 仓库根目录执行：
bash packaging/linux/build.sh
bash packaging/linux/verify.sh ./dist/Harness
```

Linux 构建必须在 Linux 上执行，不支持从 Windows 交叉编译；`.deb` 解包后的
二进制也要做 health/`--stop` 冒烟。三份产物的哈希与日志写入
`STATUS.md` / `WORKBOARD.md` 后才算交付完成。

Ubuntu 26.04 已由用户在本机双系统完成整体验收（2026-12-02 反馈“Ubuntu测试
非常良好”）；代理侧证据仍来自 WSL Ubuntu 26.04.1 的构建、无头验收与 UI 停止
冒烟（见 `docs/WORKBOARD.md` 3.12）。安装/卸载、桌面菜单、zenity 与 Secret
Service 细节未逐项书面确认，不得写成代理已复验。

## 7. 冲突与不确定

- 解释顺序：用户最新指令 > `STATUS.md` > TDR > 本文件/协作纪律 > WORKBOARD > 交接书与历史。
- 事实冲突以可复现命令为准；不可复现的结论降级为“未验证”。
- 不确定就停下来问用户，不猜需求，不扩大范围，不用“顺手重构”代替交付。
- 纪律条款与用户当次指令冲突时，以用户当次指令为准，并立即记录。

## 8. 对用户的回复格式

固定四段，中文、简短：

1. **现状**：任务处于什么状态。
2. **本次改动**：改了哪些文件/能力。
3. **验证**：命令与结果；未验证项明确写出。
4. **下一步**：下一项任务，以及需要用户决策的事项。
