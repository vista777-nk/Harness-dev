# Harness 任务板

> 这是唯一的任务状态通道。能力事实见 [STATUS.md](STATUS.md)，协作规则见
> [COLLABORATION.md](COLLABORATION.md)。
> 最近更新：2026-11-29（Qoder）。

## 1. 使用规则

- 状态：`Proposed` / `Claimed` / `In Progress` / `Review` / `Done` / `Blocked`。
- 每人同一时刻最多 1 个 `In Progress`；同一文件只能有一个作者。
- 认领时填写：owner、验收命令；完成时填写证据路径。
- 默认在 `dev` 上小步提交；分支仅在用户明确要求时使用；推送必须用户授权。
- 范围变化先改本表，再改代码；不得“顺手”扩大任务。
- 完成的任务保留在表中，不删除历史。

## 2. 当前任务

| ID | 优先级 | 任务 | 域 | Owner | 状态 | 验收命令 | 证据 |
|---|---|---|---|---|---|---|---|
| T-000 | P0 | 治理基线与 M0 走通骨架 | core | Qoder | Review（2026-11-29，待首次提交） | `pytest`；`ruff check .`；`mypy`；真实进程冒烟 | 见第 3 节 |
| T-001 | P0 | 启动器 + 过期 runtime 检测 + 单实例保护 | launcher | 待认领 | Proposed | 杀进程后重启不误接旧端口；双开不产生两个后台 | — |
| T-002 | P0 | React + TypeScript UI 替换占位页 | ui | 待认领 | Proposed | 浏览器创建任务并实时看到事件；截图留证 | — |
| T-003 | P1 | DeepSeek / OpenAI 兼容适配器与能力探测 | model | 待认领 | Proposed | 一次真实调用；记录模型标识、参数、用量与错误 | 需用户提供 key |
| T-004 | P1 | 项目策略文件与数据出机收口 | policy | 待认领 | Proposed | 禁止出机项目被拦截并写入审计事件 | — |
| T-005 | P1 | 验收 A：实验作业2 跨模型续跑 | acceptance | 待认领 | Proposed | 同 run 换模型恢复并复跑；参数/版本/证据可追溯 | — |
| T-006 | P2 | 长任务检查点与恢复语义 | runtime | 待认领 | Proposed | 杀进程/关标签页后按任务 ID 接回；外部状态先核实 | — |
| T-007 | P2 | Bifrost stdio MCP 桥接 | adapter | 待认领 | Proposed | 六个工具可调用；保留独立解释器与进程 | — |
| T-008 | P3 | Windows 启动器打包 | packaging | 待认领 | Proposed | 双击 `.exe` 启动后台并打开系统浏览器 | — |

## 3. T-000 验证记录

- 建立 `AGENTS.md`、`docs/COLLABORATION.md`、`docs/STATUS.md`、本任务板与两份 TDR。
- 建立 Python 包与 `.venv`（Anaconda base Python 3.13.18，不使用 uv）。
- 实现：回环端口选择与运行时文件、会话 bootstrap、任务登记、状态更新、
  JSONL 事件日志、SSE、SQLite 索引、内容寻址产物、静态占位 UI。
- 测试：**29 passed**；Ruff **All checks passed**；mypy strict **no issues**。
- 冒烟：`127.0.0.1:4276`；health 200；未认证 401；bootstrap 303；伪造 Origin 403；
  创建任务与事件 seq 1/2；SSE `after=1` 仅回放 seq 2；重启同 home 后数据仍在。
- 浏览器验收：修复 `.js` 被 Windows MIME 表报成 `text/plain` 的问题；无缓存重载后
  UI 显示 `v0.0.1 · 4276 · pid 49496`，任务详情与事件 #1 正常；UI 提交备注后
  事件 #2 经 SSE 实时出现。截图 `data/evidence/m0-ui-verified.png`。
- 证据路径：`F:\Temp\harness-smoke\`（临时目录，不属于仓库）；
  命令与输出摘要见 [STATUS.md](STATUS.md) 第 2 节。
- 未验证：真实模型、硬件、`.exe` 启动器；浏览器行为仅手工验收，未自动化。
- 未提交：等待用户确认仓库初始化、首次提交与推送范围。
  因此状态保持 `Review`，满足 DoD 后再转 `Done`。

## 4. 待用户决策

1. 是否现在 `git init` 并做首次提交；是否推送远端。
2. 正式名称与许可证。
3. 端口默认值是否保持 4276–4279。
4. DeepSeek key 的存放方式。
5. GUI 自动化纪律适配条款是否确认。

## 5. 下一步建议

- 先做 T-001：没有启动器与过期检测，M0 的“可重新打开工作台”还不成立。
- 再做 T-002：把占位页换成 TypeScript UI，才能验证真实交互与后续事件协议。
- T-003 与 T-004 应成对推进：先有出机收口，再接云模型，避免先通后补。
