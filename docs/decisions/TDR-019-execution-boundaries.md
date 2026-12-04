# TDR-019 执行边界加固：进程树终止与残留语义

- 状态：`Accepted`（2026-12-04 用户选择“T-019 扩展到 WSL2”；同日实现、验证并验收，任务 `Done`）
- 日期：2026-12-04
- 关联：T-010 动作运行时、T-016B2/C/D 工作区执行、T-015 安全边界
- 输入：TDR-010 明确 v0 只终止直接子进程；T-016B2/D 对 WSL2 与 SSH
  只能报告 `stop_result=unknown`；用户要求把 WSL2 纳入进程组终止范围。

## 1. 问题

动作超时、取消或后台关闭时，v0 只终止直接子进程。命令自行派生的子进程
（编译、脚本、测试运行器）可能继续占用资源；WSL2 下终止 `wsl.exe` 不等于
终止 Linux 进程。现有 `stop_result` 只能诚实地报告 `unknown`，无法区分
“已确认整棵进程树结束”和“只终止了直接子进程”。

## 2. 决策

### 2.1 Windows 本机

- 每个命令启动后立即创建并绑定 Job Object，启用
  `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`；子进程默认继承同一 Job。
- 超时、取消、后台关闭调用 `TerminateJobObject`；正常结束后关闭 Job 句柄，
  清理仍留在 Job 内的后代。
- 绑定成功并确认终止时记录 `stop_result=process_tree_terminated`；
  绑定失败回退为直接子进程终止并记录 `direct_child_terminated`，不伪装成功。
- 已知竞态：赋值发生在 `Popen` 返回后；极短命命令可能在赋值前派生子进程。
  该窗口不构成安全边界，必须在文档中保留。

### 2.2 POSIX 本机（Linux 构建）

- 以 `start_new_session=True` 启动，直接子进程成为会话/进程组首领。
- 超时、取消、后台关闭向 `-pgid` 发送 `SIGTERM`，宽限 2 秒后 `SIGKILL`；
  确认进程组消失才记录 `process_tree_terminated`，否则
  `direct_child_terminated`。
- 正常结束后尽力终止仍存在的同组后代；自行 `setsid` 脱离进程组的后代不在
  覆盖范围，必须显式说明。

### 2.3 WSL2

- 命令改为经固定只读 Python 包装器启动：包装器 `fork` 后子进程
  `setsid` 并 `exec` 目标可执行文件，父进程把子进程 PID（即进程组 ID）
  写入 WSL 内 `/tmp/harness-action-<action_id>.pgid` 后等待并转发退出码。
- 子进程设置 `PR_SET_PDEATHSIG=SIGKILL`，包装器异常死亡时尽量带走子进程。
- 停止时通过第二个 `wsl.exe -d <distro> --exec <python> -I -c <kill-script>`
  读取 PGID，向进程组发送 `SIGTERM`，宽限 2 秒后 `SIGKILL`，确认消失后
  删除 PGID 文件。只有 kill 脚本退出 0 才记录
  `process_tree_terminated`；找不到 PGID、kill 失败或超时保持 `unknown`。
- 终止进程组后仍会终止本机 `wsl.exe` 桥接以释放管道；WSL 发行版本身不重启、
  不执行 `wsl --terminate`，避免影响无关进程。
- 包装器退出码沿用目标退出码；被信号终止时返回 `128+signal`。stdout/stderr
  直接继承，不改变现有输出产物语义。

### 2.4 SSH 远端

- 仍只终止本机 `ssh` 客户端，无法确认远端进程树；`stop_result=unknown`
  保持不变，不引入远端 agent、不自动重连。

## 3. 审计与 UI

- `action.*` 事件与 `workspace.command` 审计继续记录 `stop_result`，新增值
  `process_tree_terminated`；不新增 argv、输出或环境变量记录。
- UI 对 `unknown` 继续显示“请自行核实”；对
  `process_tree_terminated` 显示已终止进程树的简短提示，不宣称沙箱。

## 4. 非目标

- 不实现网络隔离、文件系统沙箱、CPU/内存硬限制或容器。
- 不保证捕获先于 Job 绑定派生的进程，也不保证捕获自行 `setsid` 的后代。
- 不管理 WSL 发行版生命周期，不终止无关进程，不实现远端 SSH 进程树终止。
- 不改变“审批后执行、同时只允许一个运行中动作”的现有模型。

## 5. 验收

- Windows 本机：命令派生一个长时间子进程，取消或超时后父/子 PID 均消失，
  `stop_result=process_tree_terminated`；绑定失败路径有单元测试。
- WSL2：真实 Ubuntu 发行版内派生 `sleep` 子进程，取消后通过 `ps`/`pgrep`
  确认父/子与进程组消失，PGID 文件删除；kill 失败路径保持 `unknown`。
- Linux 构建：POSIX 进程组终止真实子进程，退出码与输出保持正确。
- SSH：仍为 `unknown`，不新增远程能力。
- 全量 `pytest`、`ruff check .`、`mypy`、前端测试与构建通过；代码变化后
  重建并冒烟 Windows exe、Linux one-file 与 `.deb`。

## 6. 风险

- Job 绑定竞态与 POSIX 进程组逃逸仍需在文档中如实标注。
- WSL2 包装器增加一次 Python 启动开销；目标命令的 argv/环境/退出码必须
  保持原语义，需真实回归。
- 正常结束后的后代清理可能终止用户有意留下的后台进程；这是动作语义的
  明确选择，需在 UI/文档中说明。

## 7. 实现与验证记录（2026-12-04）

- 实现：`src/harness/actions.py` 的 `_ProcessGuard` 统一封装
  `windows_job`/`posix_group`/`wsl_group`/`ssh_client`/`direct_child`；
  Windows 绑定失败回退直接子进程终止，WSL 包装器退出码沿用目标命令
  （信号终止为 `128+signal`），停止失败保持 `unknown`。前端动作面板按目标
  说明停止语义；T-019 源码重建前发现旧“只终止直接子进程”文案，已修正并
  重建资源。
- 自动化：Python **233 passed / 1 skipped**（跳过项仅 POSIX 专用），Ruff
  全绿，mypy strict 25 源文件无问题；前端 **68 passed / 13 文件**；日志
  `build/t019-regression.log`。
- 真实 Windows 本机：命令派生长时间子进程后取消，父/子 PID 均消失，
  `stop_result=process_tree_terminated`；Job 绑定失败回退由单测覆盖。
- 真实 WSL2（Ubuntu 26.04）：普通命令退出码/输出保持；取消、2 秒超时与
  后台关闭均为 `process_tree_terminated`，`ps`/`pgrep` 确认目标与派生子进程
  消失，PGID 文件删除。摘要 `build/verify-t019-wsl.json`，脚本
  `build/verify_t019_wsl_app.py`。
- POSIX：WSL 内 `.venv-linux` 直接测试父/子均消失、`bridge_exit=-15`；
  摘要 `build/verify-t019-posix.json`。
- 分发包：`dist/Harness.exe` **21,707,506 字节** SHA-256
  `b09018212bdd121863d73fcf0e411b060b7787b2bac7a6d744b7f40e4618eb8c`，
  本机与 WSL 进程树取消、审计、资源与 `--stop` 通过；`dist/Harness`
  **24,101,688 字节** SHA-256
  `8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`；
  `.deb` **23,767,654 字节** SHA-256
  `78c47e7c1e035aea67f53d9634215d9286c4f43f394459e75c0ed1cdd1190629`。
  one-file 与 `.deb` 解包二进制均通过标准 health/静态资源/401/bootstrap/
  `--stop` 冒烟；摘要 `build/win-verify-t019.json`，日志
  `build/win-verify-t019-r2.log`、`build/linux-verify-t019-r2.log`、
  `build/linux-deb-verify-t019.log`。
- UI：打包 exe + headless Edge CDP，9 项检查全 true，确认“已确认终止该动作的
  进程树；这不是沙箱边界。”、取消状态、目标与 `process_guard` 可见；
  1440/390 无横向溢出，控制台 0 error；结果 `build/ui-smoke-t019/result.json`。
- 状态：实现与当天验证完成，**待用户验收**；SSH 远端仍未验证进程树终止，
  仍为 `unknown`。`dist/Harness-linux-x86_64` 在 T-019 构建时未同步；该副本已于
  2026-12-04 文档整理时同步为同一 one-file（24,101,688 字节，同哈希）。
