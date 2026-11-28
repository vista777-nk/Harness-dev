# Harness 任务板

> 这是唯一的任务状态通道。能力事实见 [STATUS.md](STATUS.md)，协作规则见
> [AGENTS.md](../AGENTS.md) 与 [COLLABORATION.md](COLLABORATION.md)。
> 最近更新：2026-11-29（Qoder）。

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
| T-000 | P0 | 治理基线与 M0 走通骨架 | core | Qoder | Review（用户已提交 `5ccaf27`、`f23c424`；待用户验收） | `pytest`；`ruff check .`；`mypy`；真实进程冒烟 | 见第 3 节 |
| T-001 | P0 | 启动器 + 过期 runtime 检测 + 单实例保护 | launcher | Qoder | Review（2026-11-29 完成，待用户验收；改动未提交） | 杀进程后重启不误接旧端口；双开不产生两个后台 | 见第 3.1 节 |
| T-002 | P0 | React + TypeScript UI 替换占位页 | ui | 待认领 | Proposed | 浏览器创建任务并实时看到事件；截图留证 | — |
| T-003 | P1 | DeepSeek / OpenAI 兼容适配器与能力探测 | model | 待认领 | Proposed | 一次真实调用；记录模型标识、参数、用量与错误 | 需 T-009 完成与真实 key |
| T-004 | P1 | 项目策略文件与数据出机收口 | policy | 待认领 | Proposed | 禁止出机项目被拦截并写入审计事件 | — |
| T-005 | P1 | 验收 A：实验作业2 跨模型续跑 | acceptance | 待认领 | Proposed | 同 run 换模型恢复并复跑；参数/版本/证据可追溯 | — |
| T-006 | P2 | 长任务检查点与恢复语义 | runtime | 待认领 | Proposed | 杀进程/关标签页后按任务 ID 接回；外部状态先核实 | — |
| T-007 | P2 | Bifrost stdio MCP 桥接 | adapter | 待认领 | Proposed | 六个工具可调用；保留独立解释器与进程 | — |
| T-008 | P3 | Windows 启动器打包 | packaging | 待认领 | Proposed | 双击 `.exe` 启动后台并打开系统浏览器 | — |
| T-009 | P1 | 跨平台凭证存储与密钥录入 | security | 待认领 | Proposed（TDR-003 已批准，可认领） | Windows 与 Ubuntu 真实凭证库可新增/轮换/删除；日志无密钥 | 密钥由用户在本机 UI 输入 |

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
- 未验证：真实模型、硬件、`.exe` 启动器；浏览器行为仅手工验收，未自动化。状态保持
  `Review`，待用户审阅本次决策落档并满足 DoD 后转 `Done`。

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
- 状态：源码、测试与文档在工作区，未提交；待用户审阅后转 `Done`。

## 4. 已确认与待用户决策

已确认（2026-11-29）：端口保持 `4276–4279`；仓库使用 `main`；TDR-003 方案 C
（OS 凭证库抽象，允许 CI 临时环境变量与多 profile）；GUI 开发纪律采用 B 方案。

待用户决策：

1. 正式名称与许可证。
2. 是否清理交接书与已提交历史中的本机路径（改写历史需单独授权）。
3. 是否收敛 `docs/COLLABORATION.md` 的 `dev/main` 旧条款。
4. 是否批准把 `AGENTS.md` §6 的测试基线从 29 passed 更新为 45 passed（契约修改需用户批准，
   本轮未改）。

## 5. 下一步建议

- T-001 已完成待用户验收（第 3.1 节）；验收后转 `Done`。
- 下一项做 T-002：把占位页换成 TypeScript UI，才能验证真实交互与后续事件协议。
- T-009 已解锁：先做凭证存储与出机收口（T-004），再接 T-003 云模型；
  到需要真实 DeepSeek key 时提前通知用户，由用户在本机 UI 输入。
