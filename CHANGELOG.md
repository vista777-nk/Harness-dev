# Changelog

All notable changes to Harness are documented in this file.

## Unreleased

### Added

- T-021 D2 单子代理与委派台账（2026-12-04）：新增 `src/harness/delegation.py`
  （SQLite `delegations` 索引与 `DelegationRuntime`）。用户可通过认证接口
  `POST /api/runs/{parent_run_id}/delegations` 发起**串行单子代理**委派；子代理
  是一等 run，继承父任务项目/工作区，metadata 携带 `parent_run_id`、
  `delegation_id` 与成员序号，可用现有 run API 按 ID 接回。父任务同时最多
  1 个活动委派；深度 1，子代理再委派返回 422。父任务 JSONL 写
  `delegation.started`/`member_started`/`member_ended`/`ended` 四类事件；
  后台重启对残留活动委派写 `member_ended(outcome=interrupted)` 与显式
  `delegation.interrupted(reason=backend_restart)`，子循环置 `interrupted` 并
  取消待批准动作，不重放。台账与记忆索引预留 `task_id`/`owner`/`depends_on`/
  `ready`，v1 恒空；预算记录 12 步 / 900 秒但 D3 才执行；事件与审计不含提示词、
  模型回复、argv 或密钥。新增 7 项 Python 测试；全量回归 **277 passed /
  1 skipped**、mypy **29 源文件**、Ruff 通过。**限制**：无 UI 入口（D4）、无
  并行/树级预算执行/会话树终止（D3）、未用真实模型发起委派。分发包哈希见
  STATUS §2。
- T-022B 策略可视化编辑（2026-12-04）：新增认证接口
  `POST /api/policies/preview` 与 `POST /api/policies`。前端策略面板可新建或
  编辑项目策略（模式、允许模型、数据类别、授权人/日期、备注），生成规范化
  TOML 与统一差异预览；保存前必须预览且表单变更会使预览失效。后端复用现有
  TOML 校验，未知字段、重复项与非法日期显式拒绝（422）；现有文件存在校验
  问题时拒绝预览/保存（409），不覆盖未知内容；以 12 位 SHA-256 指纹做乐观
  并发控制（不一致 409）；旧文件按 UTC 时间戳备份为
  `policies.toml.<timestamp>.bak`；临时文件 + `fsync` + `os.replace` 原子写入；
  写 `policy.updated` 审计（不含密钥或模型内容），审计失败回滚文件；手工编辑
  仍合法，`CloudEgressGate` 每次读取文件即时生效。新增 12 项 Python 测试与
  3 项前端测试；回归 **270 passed / 1 skipped**、前端 **83 passed / 15 文件**、
  mypy **28 源文件**、Ruff 通过。三份分发包重建并验证 health、新资源
  `index-CmEeFJ-4.js`/`index-2RN4rOuD.css`、未认证 401、bootstrap 与
  `--stop`；打包 UI 冒烟通过（预览→保存→列表刷新、390 视口无横向溢出、
  控制台 0 error）。**限制**：未执行真实人工点击策略编辑全流程的视觉复核
  （T-014 视觉复核随后一并做）；Linux 包仅标准冒烟。分发包哈希见 STATUS §2。
- T-022A 原生目录选择（2026-12-04）：新增认证接口
  `POST /api/system/pick-directory`，由本机后台启动短命子进程显示系统目录
  对话框（Windows tkinter；开发态 `python -m harness --pick-directory`，打包态
  `Harness.exe --pick-directory`），结果经临时 JSON 回传并校验为存在的绝对
  目录；忙 409、超时 504、不可用 501、失败 500、取消返回空路径，一次仅允许
  一个对话框；前端项目根与 `windows_local` 工作区根新增“浏览…”按钮并自动
  填名，WSL2/SSH 保持手工输入，所选路径不写事件/审计。Windows PyInstaller
  包补齐 `tk86t.dll`/`tcl86t.dll`/`zlib.dll`。新增 14 项 Python 测试与 5 项
  前端断言；回归 **258 passed / 1 skipped**、前端 **80 passed / 15 文件**、
  mypy **27 源文件**。三份分发包重建并验证 health、新资源
  `index-ybol4uqO.js`/`index-CW5LsCU4.css`、未认证 401（含 picker）、
  bootstrap 与 `--stop`；打包 UI 冒烟通过（stub picker 回填与自动命名）。
  新增 [TDR-021](docs/decisions/TDR-021-local-usability.md)（`Accepted`）并把
  T-022 登记为 `In Progress`。**限制**：打包版仅验证对话框子进程可启动
  （`build/ui-smoke-t022/picker-child.json`），真实人工点击选择/取消未验证；
  Linux zenity 分支未在真实桌面验证。分发包哈希见 STATUS §2。

### Changed

- T-015C 真实远端写完成（2026-12-05，纯文档）：用户更新 `gitea:lab` 令牌
  （审计 `credential.rotate`，指纹 `e242509c1df9`）后，通过内置浏览器将
  `feature/t015c-live-20261205`（提交 `42aee23`）推送到真实
  `RZTL/pilot-sandbox`，并创建 PR #2（open，base `main`，`mergeable=true`）；
  未合并、批准或删除分支，审计无令牌。首次推送因 PAT 缺少写作用域被 Gitea
  以 403 拒绝；UI 将其误报“无法连接”的 `_failure` 匹配顺序缺陷待修。证据：
  `build/t015c-push-success.png`、`build/t015c-pr-success.png`、
  `build/t015c-live-verify.log`、`build/live-t015c-20261205/home/data/audit.jsonl`；
  详见 `docs/WORKBOARD.md`。
- T-021 D2 验收收口（2026-12-05，纯文档）：用户反馈“T-021 D2验收无误”，
  D2 标 `Done`，`AGENTS.md` 升 **0.9** 并把测试基线切到 **277 passed /
  1 skipped、前端 83 passed / 15 文件、mypy 29 源文件**；同步 WORKBOARD、
  STATUS、README 与 TDR-020，并记录后续开发顺序：T-015C 真实写 → T-016 剩余
  → T-018 → T-021 D3，之后 D4 → D5 → T-017 v2 → T-007。本轮未改代码，
  未重建分发包。
- T-022/T-014 验收收口（2026-12-04，纯文档）：用户完成 T-022 与 T-014 的
  视觉/交互复核并指示继续；T-022、T-014 标 `Done`，TDR-014 转 `Accepted`，
  `AGENTS.md` 升 **0.8** 并把测试基线切到 **270 passed / 1 skipped、前端
  83 passed / 15 文件、mypy 28 源文件**；同步 WORKBOARD、STATUS 与 README。
  T-021 D2 随后实现，当前实际为 277 passed / 29 源文件，待 D2 验收后切换基线。
- T-020 D1 验收收口（2026-12-04，纯文档）：用户验收后 T-020 标 `Done`、
  TDR-020 转 `Accepted`，`AGENTS.md` 升 **0.7** 并把测试基线切到
  **244 passed / 1 skipped、前端 75 passed / 14 文件、mypy 26 源文件**；
  同步 WORKBOARD、STATUS 与 README 的 D1 状态。本轮未改代码或前端，未重建
  分发包。
- T-020 D1 真实模型验收运行（2026-12-04，纯文档记录）：以打包 exe 与 Qoder
  应用内浏览器，在专用项目 `d1-acceptance` 上对真实 `deepseek-chat` 完成 4 个
  run——只读自动执行与授权撤回（台账 3 次 / 4,632 tokens）、墙钟 20 秒在等待
  批准时过期、`max_steps=2` 步数硬闸，以及授权生效时 `run_command` 仍需人工
  批准/执行并成功（stdout `D1-MANUAL-OK`，grant 以 `completed` 结束）。证据
  `build/d1-acceptance-evidence/`（仓库忽略）；同步 WORKBOARD 3.27、STATUS、
  TDR-020 §7.1 与 README。本轮未改代码或前端，未重建分发包。
- 文档整理与规则收口（2026-12-04，纯文档）：`AGENTS.md` 升 **0.5**，新增**红线 9**
  （代码/前端/打包配置/随包资源变更后必须当天重建并复验三份分发包；纯文档豁免但
  须在回复中说明），并同步 T-019 后回归口径 **233 passed / 1 skipped**、前端
  **68 passed / 13 文件**（已验收基线仍为 231 / 67，待 T-019 验收后切换）；
  `docs/COLLABORATION.md` 升 **0.2**，把 `dev/main` 旧分支口径收敛为当前单人
  `main` 小步提交，并在审查清单加入分发包检查；README 补 TDR-020 索引与
  `Harness-linux-x86_64` 同步状态；STATUS/WORKBOARD 更新提交号、包状态、待决策
  项与文档整理记录；TDR-019 实施记录补充副本同步注记。本轮未改代码或前端，
  未重建分发包。
- 新增 [TDR-020 有限自治与子代理委派（含工作流台账）](docs/decisions/TDR-020-autonomy-subagent-delegation.md)
  **骨架（`Draft`，与用户讨论中，未批准、无实现）**：用户 2026-12-04 拍板十三项——
  授权粒度取**混合**（`list_files`/`read_file` 在授权范围内自动执行，`run_command`
  与任何写入仍逐次审批）；**合并 T-020 有限自治与 T-021 子代理为一份 TDR**，统一
  授权范围、预算与停止；**子代理为一等 run**（携带 `parent_run_id`/`delegation_id`，
  可按任务 ID 接回）；**v1 沿用现有三工具**，文件写入工具另立 TDR；**授权绑定
  单次 run / 委派、结束即失效**（不做项目级常驻授权，跨天续跑与后台重启后必须
  重新授权）；**预算硬闸＝步数 + 墙钟时长、token 只作软闸**（usage 缺失显式记
  `usage_unknown`、不得按 0 计），**v1 递归深度 1、并发 2**，达上限拒绝新启动；
  **硬闸默认树级累计 12 步、墙钟 900 秒**（12＝2 × 单循环默认 6，步数按所有子
  代理累计；单循环 `max_steps` 默认 6/1–12 与单动作 `timeout_seconds` 默认
  300/1–3600 不变）；**墙钟计入排队与等待人工审批时间**（连续计时不暂停，人离开
  超 900 秒即停止、grant 失效须重新授权，UI 须显示剩余步数与剩余墙钟）；
  **`usage_unknown` 不按字符估算 token**（只显式标记，总量须标明可能不完整）；
  **写显式 `delegation.interrupted`**（后台启动恢复留证，DSH 式推断只作台账投影
  兜底）；**预留 `task_id`/`owner`/`depends_on`/`ready`**（v1 只预留不启用、恒空，
  D5 agent team 任务板才写入与解释，参照 T-017 预留 `workspace_id`）；
  **只读自动执行每次仍写可见事件、撤回即时生效**（沿用 `action.*` 并标明批准
  来源为 grant，撤回后不再启动新自动动作、运行中只读动作终止留证、待批准动作
  作废）；**编号与立项顺序确认**（TDR-020 覆盖 T-020/T-021，分类 Token 台账与
  D1 同批，分层记忆建议先行）。
  台账事件契约借 DSH 四事件并落到本仓库命名
  （`delegation.started/member_started/member_ended/ended` + `interrupted`）；
  台账为派生投影、事实源不变；树级预算、并发与深度上限、
  会话树终止（SSH 仍 `unknown`）、按工作区隔离与 `CloudEgressGate` 复用；明确
  `local_only` 项目受本地模型（Ollama）缺失阻塞；分阶段 D1 有限自治 → D2 台账与
  单子代理 → D3 并行（并发 ≤2）与树级预算 → D4 子代理树 UI → D5 agent team
  任务板；§6.1 记本轮已决九条、§6.2 剩 3 项未决事项。D1 前置为 T-019 验收。
  同时记录不做用户可编排 DAG/定时流水线。
- 能力缺口提醒文档化：[WORKBOARD](docs/WORKBOARD.md) 新增 §5.2「能力缺口清单
  （提醒：勿因当前任务而遗忘）」，分 A「交接书硬要求、目前完全缺失」10 项
  （分层记忆、Token 方案对比、外部状态核实、大型代码工程能力、文件写入工具、
  插件/SDK/多语言桥、多供应商与本地模型、工程软件适配器与桌面控制、长任务性能
  监视、剩余 5 个验收样本）、B「DSH 有、值得抄且成本低」7 项（轨迹耗时表、
  对话流+流式+工具卡片、Markdown/高亮/Diff、审批与提问接管输入框、文件树与
  文档图片预览/附件视觉输入、统一设置页、密钥掩码与 @ 引用/斜杠命令/快捷键/
  目录选择器）、C 已确认不做与后续引入；[STATUS](docs/STATUS.md) §6 新增第 8 条
  指向该清单，要求认领新任务前先读。无代码或测试变化。
- 范围决策文档化（2026-12-04 用户拍板，无代码或测试变化）：对照交接书与 DSH
  参考包做差距评审后，用户确认**滚动几何暂不引入**；**不做**插件市场、定时
  任务、语音输入、消息点赞/点踩、产品遥测与账户计费；**子代理树 / agent team
  为后续引入方向**（尚未实现，前置为 T-019 进程树终止、分层记忆与
  分类 Token 台账，骨架已起草见上方 TDR-020，定义委派授权/树级预算与停止/
  工作负载隔离/会话树终止，委派授权必须复用 `CloudEgressGate`）；**账户计费不做但分类 Token 台账
  保留为需求**（本机按项目/任务/模型/工具与数据类别统计 token 与耗时，含失败、
  重试与返工，不含余额/价格/云账户/上报，尚未实现）。记录写入
  [TDR-014](docs/decisions/TDR-014-workbench-ui.md) §2.3、
  [WORKBOARD](docs/WORKBOARD.md) §4.1（含待用户决策 7）、
  [STATUS](docs/STATUS.md) §7 与 README「边界」。同时记录代理论证并**经用户
  同日采纳**：DSH `ui-workflow-run` 是子代理运行的持久台账层
  （四类事件折叠、`phase` 分组、`childId` 导航、无 run-end 且 Turn 以
  interrupted/forked 关闭时推断中断），与 `ui-subagent` 导航层、`ui-agent-team`
  协作层属同一子系统三层；用户采纳台账层作为子代理立项第一层，不做用户可编排的
  DAG/定时流水线。参考包只含 client 半边，host 引擎不在副本内，相关行为未验证。
- 文档收口（T-017 验收，2026-12-04）：新增
  [TDR-017 工作记忆与检索 v1](docs/decisions/TDR-017-memory-retrieval.md)
  （补记仅元数据、本机 FTS5、确定性续跑与 `workspace_id` 预留决策）；README
  更新阶段、七标签、检索面板、测试基线、架构、TDR 索引与分发包哈希；
  STATUS/WORKBOARD 将 T-017 标为 `Done` 并记录验收证据；`AGENTS.md` §6 基线
  同步为 189/55；`docs/HANDOFF-2026-12-02.md` 标注为历史快照、以
  STATUS/WORKBOARD 为准。无代码或测试变化。
- 新增 [TDR-016 工作区模型与三端执行目标](docs/decisions/TDR-016-workspace-model.md)
  （`Proposed`，尚无实现）：记录用户 2026-12-02 拍板的四项边界——项目与工作区
  一对多；工作区主配置放 Harness 本机目录、仓库文件可选且密钥永不入仓；SSH
  首版使用系统 OpenSSH + SFTP；远程工作区按数据出机逐次授权并审计。TDR 同时
  定义 Windows/WSL2/SSH target 契约、能力矩阵、环境快照、远程授权与阶段验收，
  并明确工作区、远程执行与文件工具尚未实现。
- 同步路线与交接文档：`AGENTS.md` 升 **0.4**，加入 TDR-015/016 阅读项与
  “本地控制面 + 三类执行目标”边界；README 增加工作区方向与 TDR-014/015/016
  索引；STATUS/WORKBOARD 更新 T-016 Review 状态、T-017 记忆检索先行、
  T-016B Workspace v1 实现阶段、T-018/T-019/T-020 建议顺序，并新增会话交接快照
  `docs/HANDOFF-2026-12-02.md`。该文档同步本身没有代码或测试变化；分发包随后
  按当前源码再次重建并冒烟，见 T-015C 条目与 `WORKBOARD.md` 3.17。
- T-016B2 经用户批准（2026-12-04，回复“批准 T-016B2，继续推进吧”）：
  WORKBOARD/STATUS/TDR 实施记录状态改为 `Done`，`AGENTS.md` §6 测试基线经
  批准同步为 **205 / 62（13 文件，mypy 25）**；实现与文档已随
  `85bdcc3`/`ffc01c1` 提交。

### Added

- 新增 T-020 D1 有限自治与分类 Token 台账（2026-12-04 实现；单测、三份分发包
  与打包 UI 冒烟通过；真实模型验收运行见本节同日记录）：单次 run 只读授权绑定
  `list_files`/`read_file`，自动批准执行后自动继续；`run_command` 仍逐次批准与
  执行。步数上限与墙钟（最长 900 秒，含审批等待）为硬闸，总 token 为软闸；
  供应商未报 usage 记 `usage_unknown` 且不估算。撤回即时取消待批准/已批准与
  只读动作，过期由看门狗停止，后台重启使活动授权失效；`local_only`、无工作区
  与未启用工具拒绝签发。只读自动执行仍写 `action.*` 事件（`approval_source=grant`）
  与审计，不含密钥。新增 `POST /api/runs/{run_id}/agent/grant/revoke` 与
  `GET /api/usage`：台账从事件日志配对请求与结果，按项目/任务/模型/工具/数据
  类别聚合，缺失 usage 不算 0，未决调用显式列出。前端 Agent 面板增加授权开关、
  墙钟输入、倒计时与撤销，新增 Token 台账折叠面板，动作面板显示“授权自动”徽标。
  回归 **244 passed / 1 skipped**、前端 **75 passed / 14 文件**、mypy 26 源文件；
  三份分发包按本源码重建并冒烟，哈希见 `docs/STATUS.md` 第 2 节与
  `docs/WORKBOARD.md` 3.27。
- 新增 T-019 执行边界加固（2026-12-04 实现；真实 Windows/WSL2/POSIX、三份
  分发包与 UI 冒烟通过；**待用户验收**）：Windows 本机在 `Popen` 后立即绑定
  Job Object（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`），超时/取消/后台关闭用
  `TerminateJobObject` 确认整棵进程树结束；POSIX 使用独立会话/进程组，
  TERM→2 秒→KILL 并确认组消失；WSL2 通过固定 Python 包装器 `setsid`、
  `PR_SET_PDEATHSIG`、PGID 文件与独立 kill 脚本终止进程组，随后释放本机
  `wsl.exe` 桥接，不重启发行版。确认成功记录
  `stop_result=process_tree_terminated`；Job 绑定失败回退
  `direct_child_terminated`；WSL 查找/终止失败与 SSH 远端保持 `unknown`。事件新增 `process_guard`
  （`windows_job`/`posix_group`/`wsl_group`/`ssh_client`/`direct_child`），
  审计仍不含 argv/输出/环境变量。前端动作面板按目标说明停止语义，确认终止时
  显示“已确认终止该动作的进程树；这不是沙箱边界。”，并修正旧“只终止直接
  子进程”文案。真实 Windows 派生父子进程取消后均消失；真实 WSL2 取消、2 秒
  超时与后台关闭均为 `process_tree_terminated`，目标/子进程消失且 PGID 文件
  删除；WSL 内 POSIX 进程组测试通过。测试增至 Python **233 passed / 1
  skipped**（跳过项仅 POSIX 专用）、前端 **68 passed / 13 文件**，Ruff 与
  mypy strict 通过。三份分发包已重建：`dist/Harness.exe` 21,707,506 字节
  SHA-256 `b0901821…`；`dist/Harness` 24,101,688 字节 SHA-256 `8ff5dccd…`；
  `.deb` 23,767,654 字节 SHA-256 `78c47e7c…`，资源为
  `index-Bg2RU7e8.js`/`index-Bp7S18zZ.css`；均通过 health/静态资源/401/
  bootstrap/`--stop`，Windows exe 另验本机与 WSL 进程树取消、审计与
  `process_guard`。headless Edge UI 冒烟 9 项检查全 true，1440/390 无横向
  溢出、控制台 0 error（`build/ui-smoke-t019/`，仓库忽略）。**不是沙箱**：
  无网络/文件系统隔离；Job 绑定竞态与 `setsid` 逃逸不保证捕获；SSH 远端仍
  可能残留；`dist/Harness-linux-x86_64` 已同步为同一 T-019 one-file（同哈希）。
- 新增 T-018 只读文件工具 v0（2026-12-04 实现；三份分发包与 headless Edge UI
  冒烟通过；同日用户验收，状态 `Done`）：模型可通过项目工具白名单提议 `list_files` 与
  `read_file`，沿用待批准动作、逐次审批与执行三段式；文件动作同步执行，
  `pid_scope=file`，不启动进程。执行目标覆盖 `windows_local`、`wsl2`（固定
  只读 Python 脚本）与 `ssh_remote`（SFTP；本次未对真实远端执行，仍按
  TDR-016 逐次授权）。列目录上限 200 项并排除 `.git`/`.venv`/`node_modules`/
  `__pycache__`；读文件仅 UTF-8、上限 256 KiB；`realpath` 根内校验与符号链接
  复核；按名拒绝 `.env`、`id_rsa`、`*.pem`、`credentials` 等敏感文件，并拒绝
  排除目录与根外路径。结果写入内容寻址产物（`action-<id>-listing.json` /
  `action-<id>-file.txt`）；Agent 续跑只回填有界预览（列目录条目、文件正文前
  16 KiB）并新增 `logs`/`metadata`，`read_file` 另加 `code` 数据类，仍先过
  `CloudEgressGate`。前端动作面板显示目标、条目/大小/SHA-256、正文预览与拒绝
  原因；Agent 提示与默认提示词同步只读工具。测试增至 Python **231 passed**、
  前端 **67 passed / 13 文件**，Ruff 与 mypy strict 通过。源码与打包 exe 均
  复验 `windows_local` 与真实 WSL2 的列目录/读文件、敏感/排除/根外拒绝、
  审计仅路径与结果不含正文、`--stop` 释放端口；Linux one-file 与 `.deb`
  解包二进制复验本机文件动作与拒绝路径。三份分发包已按 T-018 源码重建：
  `dist/Harness.exe` 21,700,265 字节 SHA-256 `8fcffdbc…`；`dist/Harness`
  24,095,408 字节 SHA-256 `bcc2c4da…`；`.deb` 23,760,830 字节 SHA-256
  `7a8bbc08…`，资源为 `index-CB6W_BjY.js`/`index-Bp7S18zZ.css`。打包 exe 的
  UI 冒烟显示列目录/读文件、目标根、条目数与文件预览、敏感文件拒绝原因，
  1440/390 无横向溢出且控制台 0 error（`build/ui-smoke-t018/`，仓库忽略）。
  未验证：SSH 真实文件动作（未授权）、真实模型往返与文件工具写入（未实现）。
  2026-12-04 用户验收 T-018（反馈“没问题，继续吧”）；`AGENTS.md` §6 基线
  同步为 **231 / 67（13 文件，mypy 25 源文件）**。
- 新增 T-016D SSH 显式命令执行（2026-12-04 实现；失败关闭、测试与三份分发包
  复验通过，真实远程执行待用户逐次授权与验收）：绑定 `ssh_remote` 工作区的
  `run_command` 在创建时不连接远端，批准后执行前运行固定只读预检
  （`readlink -f`/`pwd -P`/`command -v`），解析并校验远端 cwd 位于工作区根内、
  可执行文件存在；预检失败不启动进程。执行使用单个系统 OpenSSH 进程，
  `/bin/sh -c` 接收脚本与位置参数，远端每个词 POSIX 单引号转义；无 TTY/
  交互 shell、无 `-i`、无密码回退、端口转发或自动重连。超时/取消/后端中断
  只终止本机 ssh 客户端并标记 `stop_result=unknown`，启动后连接丢失同样未知，
  主机密钥/认证失败在启动前标记 `not_started`；ssh 255 映射为稳定错误类型，
  远端命令退出码原样记录。`workspace.command` 审计记录阶段/结果/错误类型，
  不含 argv 或输出；SSH 预检通过时探测能力开放 `run=true`，写/进程/桌面仍为
  false。测试增至 Python **222 passed**、前端 **66 passed / 13 文件**，Ruff
  与 mypy strict 通过。失败关闭：源码与打包 exe 对 `127.0.0.1:1` 执行 SSH
  动作返回 **502 `ssh_unreachable`**，动作 `failed`、`pid=null`、
  `stdout_bytes=0`，无 `action.started`，审计 `preflight/failed` 且无 argv。
  三份分发包已按 T-016D 源码重建：`dist/Harness.exe` 21,682,340 字节
  SHA-256 `6222c890…`；`dist/Harness` 24,078,976 字节 SHA-256 `44453477…`；
  `.deb` 23,744,058 字节 SHA-256 `e212460f…`，均验证新资源
  `index-BbAAaYh1.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap、SSH 动作
  失败关闭与 `--stop`。打包 exe 的 headless Edge UI 冒烟显示 SSH 目标/无沙箱/
  无 TTY/残留提示，批准执行后显示“SSH 目标不可达。”与失败徽标，未出现运行中
  客户端 pid，1440/390 无横向溢出且控制台 0 error（`build/ui-smoke-t016d/`，
  仓库忽略）。真实实验室主机未执行远程命令；成功、超时、取消与
  远端残留仍未验证。2026-12-04 用户验收 T-016D，状态 `Done`；`AGENTS.md`
  §6 基线同步为 **222 / 66（13 文件，mypy 25 源文件）**。
- 新增 T-016C SSH 只读工作区（2026-12-04 实现；真实实验室探测/列表/读取、
  主机密钥不匹配（模拟）与代理断线失败关闭、真实成功路径 UI 冒烟通过，
  2026-12-04 用户验收）：注册表升级 version 2，新增 `ssh{host,port,user,known_hosts}` 并兼容
  读取 version 1；非 SSH 类型禁止携带 SSH 字段，SSH 类型必须提供且
  `known_hosts` 必须是已存在的本机文件。后端使用系统 OpenSSH/SFTP：
  `BatchMode=yes`、仅公钥/agent、`StrictHostKeyChecking=yes`、显式
  `UserKnownHostsFile`、`UpdateHostKeys=no`、单次尝试与超时；不传 `-i`、
  不回退密码、不自动重试。新增固定只读 SSH 探测（OS/架构/发行版/Shell/Python/
  Git/根存在性，SFTP `cd` 成功才开放 `read`）与
  `POST /api/workspaces/{id}/files/list|read`，每次必须显式授权；路径限制在
  工作区根内并用远端 `readlink -f` 二次校验符号链接，目录最多 200 项，文件仅
  UTF-8、最多 256 KiB，拒绝二进制/未知大小；审计 `workspace.transfer` 不含
  正文或密钥。前端新增 SSH 登记、探测与逐次确认的文件浏览，并明确首版只接受
  ssh-agent/默认密钥、不提供密码输入。用户首次对实验室主机探测返回
  `Permission denied (publickey,password)`，据此修复两处误报：
  `permission denied (...)` 现在映射 `ssh_auth_failed`，不再显示“远端路径权限
  不足”；探测未连接成功时根路径显示“未知”，不再误称“不存在”。真实实验室目标
  （用户逐次授权；`bit118@10.50.84.132:7000`，根
  `/data2/projectDir/vista/project1/d2l-zh`）：Windows OpenSSH + ssh-agent
  探测成功（Ubuntu 20.04.6 LTS、Python 3.11.7、Git 2.25.1；
  `probe/read/git=true`，`run/write/process/desktop=false`）；根目录 5 项，
  子目录 25/25/26/25/1 项；授权读取 `学习笔记/00-导论讲义.md` 29,068 字节、
  UTF-8 14,448 字符、SHA-256
  `f7b92d0f8a2a68ca3abc888b48a4b9939ae5db7bb60fa4e7363c6aa48e87226c`；
  未授权 read 与 `../outside.txt` 越界均 400；审计 explicit、成功 ok、无正文。
  首次读取暴露远程 `ls -l` 掩码权限位 `-rw-******` 解析缺陷，修正正则并新增
  回归测试后读取成功。验证：Python **215 passed**、前端 **65 passed / 13 文件**、
  `ruff check .` 全绿、mypy strict **25 source files**；本机真实 OpenSSH 对
  关闭端口 fail closed（`ssh_unreachable`）。三份分发包按解析修复后的 T-016C
  源码重建并复验：`dist/Harness.exe` **21,679,719 字节** SHA-256
  `bf1759cea22b5e47ebfc3b10dc2316e75ad49fe41a16f3f727c5c4831773ad8b`；
  `Harness-linux-x86_64`（与 `dist/Harness` 同步）**23,904,904 字节** SHA-256
  `47c4908ffaa5f8c4140ccbfb6075ed1df08437f37f6b238cfcd62543a9ec84e7`；
  `.deb` **23,566,050 字节** SHA-256
  `e0846bd5540a7fdc371bf8006939786390dcee798716654d200b64f375733e67`。
  Windows 包与 Linux one-file/解包 `.deb` 均验证静态资源
  `index-Dt-_08wS.js`/`index-Bp7S18zZ.css`、未认证 401、bootstrap、SSH 探测
  `ssh_unreachable`、未授权文件请求 400、授权后连接失败 502、
  `workspace.transfer` 审计无正文与 `--stop`。headless Edge UI 冒烟覆盖失败
  与成功两条路径：失败路径登记成功、探测显示 `ssh_unreachable` 且根路径为
  “未知”、授权确认后无列表；成功路径用打包 exe 对真实实验室主机探测可达，
  根列表 5 项、`学习笔记` 子目录 1 项，两次授权确认，无文件预览或正文读取，
  1440×960 与 390×844 均无横向溢出，控制台 0 error，审计 1 条 probe ok +
  2 条 list explicit ok 且无 content。主机密钥不匹配（临时假 `known_hosts`
  模拟）返回 `ssh_host_key_mismatch` 且无传输；本机 TCP 代理在 16 KiB 后切断连接，
  读取返回 502 `ssh_unreachable`、审计 failed/explicit/0 字节、未自动重试。
  证据 `build/live-t016c-{probe-list,children,read,hostkey,disconnect}.json`、
  `build/ui-smoke-t016c-r5/`、`build/win-verify-t016c-exe.json`、
  `build/linux-verify-t016c-parser-*.log`（仓库忽略）。**仍未在 UI 重复**
  主机密钥不匹配（模拟）/代理断线，UI 成功路径只列目录；Git Bash 启动需将 Windows OpenSSH
  置前才能使用 Windows ssh-agent。SSH 命令执行、远端写入、进程树与桌面仍未
  实现。
- 新增 T-016B2 工作区执行目标（`run_command` 路由与 WSL2 显式执行，2026-12-04
  实现并经用户批准）：动作新增 `workspace_id`/目标快照字段；绑定工作区的
  `run_command` 按 `windows_local` 或 `wsl2` target 执行，空 `workspace_id`
  保持项目根旧行为，且工作区路径绝不回退到项目根。WSL2 通过显式
  `wsl.exe -d <发行版> --cd <POSIX 目录> --exec <绝对可执行文件>` 运行，不经
  shell；cwd 必须位于工作区根内，可执行文件先按目标解析，失败返回
  `workspace_changed` 409、`workspace_cwd_invalid`/`executable_not_found` 400
  或 `workspace_target_unavailable`。预检与结束写入 `workspace.command` 审计
  （不含 argv/输出）；超时/取消仍只终止直接子进程，WSL 下明确报告
  `stop_result=unknown`；能力矩阵 `probe/run=true`，读取/写入/进程/桌面仍为
  false。前端新建任务可绑定/继承工作区，动作面板显示目标根与发行版。验证：
  Python **205 passed**、前端 **62 passed / 13 文件**、`ruff check .` 全绿、
  mypy strict **25 source files**、`npm run build` **51 modules**；真实
  Windows 本机与 WSL Ubuntu 26.04 执行成功、WSL 取消报告未知、旧项目根路径
  回归与审计无 argv 均通过；打包 exe 的应用内浏览器冒烟执行真实 WSL 动作成功。
  三份分发包按 T-016B2 重建：`dist/Harness.exe` SHA-256
  `d6d88325c5de1967cf6a414eea051d1a4976611ea8968ad9d698e54fca7079c3`；
  `Harness-linux-x86_64`（与 `dist/Harness` 同步）SHA-256
  `bada4a08c24b3d8fcb0dab0d1d46d47a31f0afc73d1105e9079c7221d04583ac`；
  `.deb` SHA-256
  `fb7249556bfa9927a807347a2e77b211276cd6e4c48e97370469e0df6832c6fc`。
  证据在 `build/win-verify-t016b2-{source,exe}.json`、
  `build/wsl-evidence-20261204/verify-t016b2-*.log`、
  `build/ui-smoke-t016b2/`、`build/linux-evidence-t016b2/` 与
  `build/linux-*-t016b2.log`（仓库忽略）。**未实现**：工作区文件读写、
  进程树控制、桌面与 SSH（T-016C/D）；失败预检仅单测覆盖，不得宣称三端
  工作区完整可用。
- 新增 T-016B1 工作区 v1 第一阶段（登记与只读探测，2026-12-04）：后端
  `src/harness/workspaces.py` 提供严格 `home/workspaces.json`（version 1、
  未知字段拒绝、最多 50 个、原子写入）、`windows_local` / `wsl2` 根路径校验、
  Windows 本机与 WSL2 只读探测（系统、架构、发行版、Shell、Python、Git、
  根路径存在性）与稳定错误码；审计 `workspace.added/removed/probe`，不含
  密钥。新增 `GET/POST /api/workspaces`、`GET/DELETE /api/workspaces/{id}`、
  `POST /api/workspaces/{id}/probe`；新建任务可携带 `workspace_id`，项目由
  工作区继承（不一致 409），`runs.workspace_id` 持久化并进入事件、产物与
  记忆索引（旧库自动迁移）。前端右栏增至 8 标签并新增「工作区」面板。
  WSL2 探测必须使用 `wsl.exe --exec`，否则默认 bash 会丢弃位置参数；该问题
  由真实 WSL Ubuntu 26.04.1 探测发现并修复。验证：Python **200 passed**、
  前端 **59 passed / 12 文件**、`ruff check .` 全绿、mypy strict **25 source
  files**、`npm run build` **51 modules**；真实 WSL2 返回 Ubuntu 26.04.1 LTS、
  x86_64、Python 3.14.4、Git 2.53.0、根 `/home/chisato` 存在，Windows 本机
  探测通过；headless Edge UI 冒烟显示 8 标签、探测“可达”与能力矩阵，
  1440×960 无横向溢出。三份分发包按 T-016B1 重建：`dist/Harness.exe`
  SHA-256 `4b524c332654eb55e6997b2e8abf3772caecd7cfe8e74638fba219cc2b005f0d`；
  `Harness-linux-x86_64`（与 `dist/Harness` 同步）SHA-256
  `8c19af9c200125003c20cac75cfa087eb4c02ae3f7825f33a3b9d662694e6b17`；
  `.deb` SHA-256
  `de5c560e5d89fb25f195c2525e47e5c4824f6172dee3db026474ccac64820417`。
  Windows 包覆盖 health、根页面/静态资源、未认证 401、bootstrap、
  workspaces API、本地与真实 WSL 探测、run 绑定与 `--stop`；Linux one-file
  与 `.deb` 解包二进制通过同一冒烟，解包哈希与 one-file 一致。证据在
  `build/wsl-evidence-20261204/`、`build/ui-smoke-t016b1/`、
  `build/win-verify-t016b1.{log,json}`、`build/linux-*-t016b1.log`（仓库忽略）。
  **未实现**：`run_command` target 路由与 WSL2 执行（T-016B2）、工作区文件
  读写、进程/桌面与 SSH（T-016C/D）；不得宣称三端工作区可用。
- 新增 T-017 工作记忆与检索 v1（仅元数据；2026-12-04 实现、本机冒烟与用户验收
  完成）：用户 2026-12-04 拍板 v1 只索引元数据并预留 `workspace_id`。后端新增
  可删除重建的派生 SQLite FTS5 索引 `data/memory.db`（`tokenize='trigram'`），
  只索引任务标题、白名单事件摘要与产物名；提示词、备注、argv、stdout/stderr、
  metadata 与产物正文不进入索引。事件日志与 run 索引仍是事实源，同步按
  `memory_cursor` 增量执行；FTS5 不可用时状态显式报 `available=false`，搜索与
  重建返回 503。新增 `GET /api/memory/status`、`GET /api/memory/search`
  （≥3 字符用 FTS5 短语，1–2 字符用 LIKE 回退；支持项目、任务与类别过滤）、
  `GET /api/memory/timeline`、`POST /api/memory/rebuild` 与
  `GET /api/runs/{run_id}/resume-summary`（固定规则，`source=deterministic_rules`、
  `model_calls_made=0`，不调用模型、不出机）。前端右栏新增「检索」标签：索引
  状态、关键词/项目检索、项目时间线、打开任务、续跑摘要与确认后重建。验证：
  Python **189 passed**（T-017 新增 13 项）、前端 **55 passed / 11 文件**
  （记忆面板 4 项）；`ruff check .` 全绿；mypy strict **24 source files**；
  `npm run build` **50 modules**（JS 317.93 kB / gzip 95.28；CSS 38.27 kB /
  gzip 7.25；`index-CisUYsi8.js` / `index-Br1_L76q.css`）。真实回环验证：临时
  home、端口 4285，2 个任务 / 7 个事件 / 1 个产物索引为 10 个文档；检索“实验
  作业”命中 3 条、“校验”2 条、“论文”1 条；时间线按更新时间倒序；中断任务
  续跑摘要按规则生成。UI 冒烟用 headless Edge CDP（应用内浏览器本次 viewport
  0×0，沿用 T-014/T-015C 证据方式）：检索标签显示“已索引 10 项”，检索命中
  3 条，点击结果打开对应任务，续跑摘要含“状态为已中断”与“未调用模型”，
  确认后重建无错误；1440/390 视口无横向溢出；控制台仅 favicon 404。截图与
  日志在 `build/ui-smoke-t017/`（仓库忽略），后台经 `/api/shutdown` 停止。
  分发包按 T-017 源码重建：`dist/Harness.exe` **21,640,651 字节** SHA-256
  `ef5868fc95ce62736fc20e1873dd078ecef13af326f5d578d04cb6311da9e582`；
  `Harness-linux-x86_64` **23,855,240 字节** SHA-256
  `9ae3528b14245b6be4ee4e3f52a112995ffc547789f39951f9f2489cf2e5662b`；
  `.deb` **23,515,708 字节** SHA-256
  `e1a023b1246ea4ff7f927e0f2c8b9550bbb20bea592d2f4cbeb85dce26aaa802`。
  Windows 包实测 health/根页面/新静态资源 200，未认证 `/api/memory/status`
  401，bootstrap 后 `available=true`/trigram，创建任务后检索命中与续跑摘要
  `deterministic_rules`，`--stop` 清理 runtime 与端口；Linux one-file 通过
  `verify.sh` 与同一套 memory 检查；`.deb` 解包二进制哈希与 one-file 一致并
  通过同一检查；`dist/Harness` 同步更新为同一哈希。日志
  `build/win-package-check-t017.log`、`linux-verify-t017.log`、
  `linux-package-check-t017.log`、`linux-deb-check-t017.log`（仓库忽略）。
  未验证：内容/向量检索、保留与经验晋升策略、Ubuntu 原生。2026-12-04 用户
  验收通过（反馈“没什么问题”），任务 `Done`；`AGENTS.md` §6 基线已同步为
  **189 / 55**（11 文件，mypy 24），不得据此宣称完整分层记忆完成。
- 新增 T-015C Gitea 分支、提交、推送与 PR（实现与本机 UI 冒烟完成，真实远端
  push/PR 待用户逐次授权验收）：代码工作区新增写操作上下文（默认/受保护分支、
  本地/远端分支、用户 Git 身份、ahead/behind）、从显式本地基线创建功能分支、
  逐文件勾选提交、确认后推送当前分支、创建 PR 并显示编号/链接。后端新增
  `GET /api/gitea/workspaces/{project_id}/write-context`、
  `POST .../branches`、`POST .../commit`、`POST .../push`、
  `POST .../pull-requests`，均要求 Harness 会话；push/PR 必须 `confirm=true`。
  默认分支与受保护分支在提交和推送前由 Gitea API 复核并拒绝；提交只接受当前
  变更列表中用户勾选的路径，拒绝 ignored/unmerged、未知路径与预暂存索引；作者
  身份从本机 Git 配置读取并通过环境变量注入，不修改全局身份；push 使用
  `--porcelain --no-tags`，不 force、不推标签；每次 push/PR 先写
  `gitea.push` / `gitea.pull_request` attempt 审计，结束记录 ok/failed，审计
  失败则取消远程写；PR 只创建，不自动合并、批准或删除分支。验证：Python
  **176 passed**（新增 12 项）、前端 **51 passed / 10 文件**（代码工作区 11 项）、
  Ruff 全绿、mypy 23 源文件、构建 **49 modules**（JS 310.05 kB / gzip 93.37；
  CSS 35.82 kB / gzip 6.94；`index-vNhdSs0u.js` / `index-kNO_3O6R.css`）。
  真实回环 Gitea UI 冒烟：`main` 受保护时提交/推送禁用；从 `main` 创建
  `feature/ui-smoke-1796224633402` 后写入并提交 `notes-ui-smoke.txt` 成功
  （`06e75a1`），无 inline error/warning；推送可用、PR 因未推送禁用；
  1440/390 视口无横向溢出。**冒烟未点击 push 或 PR，未向远端写入。**
  `AGENTS.md` 基线已按用户批准更新为 **176 / 51**。三份分发包按 T-015C 源码
  重建，并在文档收口后再次重建/冒烟（当前 `dist/`）：Windows `dist/Harness.exe`
  **21,615,591 字节** SHA-256
  `8e3dc366c82c0d98d079823101daff89bb6c02b906ddab78c00a9d01843762bf`；
  Linux one-file `Harness-linux-x86_64` **23,828,152 字节** SHA-256
  `1ff92c66dbf6e7aafc301ea0f748784ee4a9ff92d4fb31370ff7a30e099db8c0`；
  `.deb` **23,488,612 字节** SHA-256
  `1857e95b3664cb6ee22de05853c50a64e3ac90adedb6ab1b2b5495feffeb23f4`。
  Windows 包新增显式 `/api/health` 断言，且与 Linux 均复验资源、Gitea
  401/bootstrap 与 `--stop`；`.deb` 内二进制哈希与 one-file 一致。日志见
  `build/win-package-check-docs-20261202.log`、`build/linux-*-docs-20261202.log`
  （仓库忽略）。详见 `WORKBOARD.md` 3.17。
- 新增 T-015B Gitea 克隆与本机工作区（真实 Gitea 验证完成，待用户 UI 验收）：
  用户显式选择绝对目标路径克隆，目标已存在、父目录缺失、根目录、重名项目或
  已登记项目根一律拒绝；成功后登记为 Harness 项目。新增本机工作区摘要/状态/
  diffstat/按需 diff、显式 fetch 与 `pull --ff-only`；脏工作区、detached HEAD
  与非快进 pull 返回 409，绝不自动 stash/reset/覆盖本地改动。令牌只从 OS 凭证库
  `harness:gitea:lab` 读取，只通过 Git 子进程环境
  `GIT_CONFIG_COUNT/KEY_0/VALUE_0` 注入 `http.extraHeader`，不进入 argv、URL、
  `.git/config`、响应或日志；Git 子进程禁用 system/global 配置、重定向、代理、
  凭证助手与 hooks，网络操作前拒绝不安全的本地配置，输出统一擦除令牌。新增
  `/api/gitea/workspaces`（列表）、`/api/gitea/repos/{owner}/{repo}/clone`、
  `/api/gitea/workspaces/{project_id}`、`/diff`、`/fetch`、`/pull`，均要求
  Harness 会话。前端新增全宽「代码工作区」，显示分支、upstream、ahead/behind、
  变更与最近提交，提供显式 fetch、带确认的 pull、变更列表、diffstat 与完整
  diff；Gitea 面板新增本机工作区与克隆表单，克隆成功后自动打开工作区。
  T-015A 的真实令牌与手动隧道已由用户截图验收（“已连接 · v28.4.0”、
  `@vista777-nk`、四个仓库）。验证：Python **163 passed**（新增 11 项）、前端
  **45 passed / 10 文件**（新增代码工作区 5 项、Gitea 面板 2 项、App 全宽工作区与
  成功提示 2 项）、Ruff 全绿、mypy 23 源文件、构建 **49 modules**（JS 301.48 kB /
  gzip 91.29；CSS 33.85 kB / gzip 6.69；`index-DHIrRztZ.js` / `index-BYOAbhUi.css`）。
  真实 Gitea 18/18 检查通过：临时 home 克隆 `RZTL/pilot-sandbox` 成功，分支
  `main`、upstream `origin/main`、提交 `0d70d79`；fetch 与干净 pull 成功；
  本地脏文件使 pull 返回 409；令牌不在 `.git/config`、argv、状态/diff 响应、
  SQLite、项目登记或后续 argv。另以 headless Edge CDP 从 UI 完成真实克隆：
  成功后显示绿色 `banner-success` 并自动进入全宽代码工作区，1440/390 视口均无
  横向溢出；冒烟发现成功提示误用红色错误横幅，已修复并补 1 项 App 测试。
  分发包已按最终源码重建：Windows `dist/Harness.exe` **21,601,181 字节**
  SHA-256 `c16feb35…`；Linux one-file `Harness-linux-x86_64` **23,813,768 字节**
  SHA-256 `d9880816…`；`.deb` **23,474,908 字节** SHA-256 `d15789bf…`。Windows
  包与 Linux one-file/.deb 均复验新静态资源、Gitea UI/API 401 与 `--stop` 清理。
  真实仓库出现远端新提交时的快进合并、令牌 scope 最小化、用户对代码工作区的
  视觉验收仍未验证；分支/提交/推送/PR 属 T-015C，未实现。`AGENTS.md` 基线仍为
  142 / 28，待批准后更新为 164 / 45。上述包哈希为超时修复前的构建；修复后的
  最终三包哈希见 README 与 `WORKBOARD.md` 3.16。
- 新增 T-015A Gitea 只读集成（真实令牌与手动隧道已由用户验收）：固定访问
  `http://127.0.0.1:13000`，不管理 SSH 隧道；令牌只从 OS 凭证库
  `harness:gitea:lab` 读取并放在 `Authorization` 头，API 响应、页面、日志与
  SQLite 均不回传。后端新增 `/api/gitea/status`、`/api/gitea/repos` 与
  `/api/gitea/repos/{owner}/{repo}`，只读仓库、分支、最近提交、开放 PR 与
  Issue；未保存令牌返回 200/`configured=false` 且不访问网络；401/403、404、
  隧道不可达与畸形响应分别显式报错。前端右侧新增「Gitea」标签，显示连接状态、
  仓库列表与只读详情，不提供任何写入按钮。TDR-015（`Proposed`）定义后续
  T-015B 克隆/工作区与 T-015C 分支/提交/推送/PR，写入必须逐次确认且禁止
  force push、禁止直推受保护 `main`。验证：Python **152 passed**（新增 10 项）、
  前端 **36 passed**（新增 Gitea 面板 4 项与 App 标签 1 项）、Ruff 全绿、
  mypy 22 源文件、构建 **48 modules**（JS 291.19 kB / gzip 88.72；CSS
  28.66 kB / gzip 6.03；`index-CdwGci3f.js` / `index-5cHBhjYk.css`）。
  回环临时 home 冒烟：未认证 `/api/gitea/status` 401，认证后 200、
  `configured=false`，detail 含 provider/profile，令牌字符串未出现在响应；
  根页面引用新 JS；停止后 runtime 删除、4279 释放。README 同步六标签、
  Gitea 只读边界与当前回归数字。真实 Gitea 令牌、隧道与仓库数据已于 2026-12-02 由用户实机验收。
  `AGENTS.md` 基线仍为 142 / 28，待批准后更新为当前实际 163 / 45。
- 2026-12-02 用户在本机双系统 Ubuntu 26.04 测试后反馈“Ubuntu测试非常良好”，
  T-013 整体验收通过，TDR-013 转 `Accepted`。用户未逐项提供安装命令、桌面截图
  或 Secret Service 结果，代理未复跑原生细节；WSL 证据仍只作构建/冒烟证据。
  `AGENTS.md` §6 测试基线更新为 **142 passed / 前端 28 passed**。
- 新增 T-014 UI 设计刷新（实现完成，待用户视觉复核）：参考
  `dsh-web-ui-reference/`，只借布局、token、控件与响应式思想，不引入 Cordis
  插件容器、动态模块表、dockkit 或声明合并类型体系。Web UI 改为宽屏三栏
  （任务导航 / 任务详情 / 运行控制），右栏五个标签只挂载当前面板；新增语义
  token 层与系统/手动明暗主题（`harness-theme` 存 `localStorage`），首屏前
  按存储或 `prefers-color-scheme` 设置；检查点与执行区改为可折叠 disclosure，
  无待处理动作时事件时间线保持首屏可见；`≤1120px` 右栏转抽屉、`≤820px` 单列，
  顶栏按钮带 `aria-expanded`/`aria-controls`；补齐 `:focus-visible` 与
  `prefers-reduced-motion`。功能 API、事件语义与凭证边界未变。
  验证：前端 **31 passed**（新增主题/标签切换、折叠面板、窄屏默认收起 3 项）；
  Python **142 passed**；Ruff 全绿；mypy strict 21 源文件；构建 **47 modules**
  （JS 284.90 kB / gzip 87.19；CSS 26.09 kB / gzip 5.65；index 1.02 kB），
  产物 `assets/index-CMxJmXje.css`、`assets/index-DJjTpwVi.js`。回环 1440 /
  1024 / 390 视口实测无横向溢出，明暗切换与抽屉/单列生效；证据
  `build/ui-smoke-t014/shots/`（仓库忽略，headless Edge CDP；应用内浏览器本次
  viewport 0x0，未取得应用内截图）。`AGENTS.md` 基线仍为 142 / 28，待用户
  视觉复核时一并决定是否更新为 142 / 31；TDR-014 保持 `Proposed`。
- 2026-12-02 按 T-014 UI 源码重建全部分发包：Windows
  `dist/Harness.exe` **21,564,505 字节** SHA-256 `5c42461a…`；Linux
  `dist/Harness` **23,774,712 字节** SHA-256 `fef546c1…`；`.deb`
  `harness-workbench_0.0.1_amd64.deb` **23,435,482 字节** SHA-256 `795ce428…`，
  `Version 0.0.1`、`amd64`、`Installed-Size 23288`。Windows 包实测 health 与
  根页面 200，引用新 `index-DJjTpwVi.js` / `index-CMxJmXje.css`，未认证 API
  401，重复启动复用，`--stop` 删除 `runtime.json` 并释放端口。Linux one-file
  `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303
  port=54661`，停止后端口释放；另测根页面引用新资源且均 200；`.deb` 解包
  二进制哈希一致并复验通过。两份 Linux 产物已复制到 Windows `dist/`，哈希与
  WSL 构建一致。Linux 证据仍来自 WSL，未执行 `apt install`/卸载；三份产物均
  未签名；详见 `docs/WORKBOARD.md` 3.13。
- 新增 T-013 Ubuntu 26.04 分发构建：`packaging/linux/` 提供冻结入口、PyInstaller
  one-file spec、`build.sh` 与无头验收 `verify.sh`，以及 `.deb` 元数据、`.desktop`
  入口、SVG 图标和包内 README。构建产物为 `Harness` one-file 与
  `harness-workbench_0.0.1_amd64.deb`；安装布局为 `/opt/harness/Harness`、
  `/usr/bin/harness` 符号链接与桌面菜单，不安装服务、开机自启或托盘。
- Linux 通知适配：`src/harness/notify.py` 在 Linux 使用 `zenity --info`，无 zenity
  或启动失败时回退控制台 `False`；Windows `MessageBoxW` 行为不变。`tests/test_notify.py`
  扩为 9 项，Python 总数 **142 passed**。
- Ubuntu 26.04 构建与冒烟（WSL **26.04.1 LTS**，x86_64，Python 3.14.4，
  PyInstaller 6.22.3）：`dist/Harness` **23,769,536 字节** SHA-256
  `30a4340123569306ac53df399defbd50f50194ae2fad3a70ae4f30ed9d4d1700`；
  `dist/harness-workbench_0.0.1_amd64.deb` **23,430,486 字节** SHA-256
  `178569d962db0cd2be2b65ef7275bd37222491107353afac63b6d05272f87186`。
  `verify.sh` 输出 `health=200 root=200 js=200 css=200 runs=401 bootstrap=303
  port=53707`，停止后端口释放且 backend.log 无 Traceback。WSL 内启动后 Windows
  侧 health 200，应用内浏览器显示完整工作台；重复启动复用同一后台，UI“停止后台”
  优雅退出并清理 PID/端口/`runtime.json`；修复 Windows 专属文案后重建，
  端口 60573 / PID 1000 复验通过。`.deb` 解包后的二进制 health 200（PID 1098、
  端口 44937）且 `--stop` 退出码 0。产物已复制到 Windows `dist/`
  （`Harness-linux-x86_64` 与 `.deb`），两侧 SHA-256 一致。
  **WSL 证据不等于原生验收**；详见 `docs/WORKBOARD.md` 3.12。
- 新增 `docs/decisions/TDR-013-ubuntu-packaging.md`（`Proposed`）：仅面向
  Ubuntu 26.04 LTS x86_64，不允许交叉编译；one-file + `.deb`；不装服务/自启；
  zenity 可选；Secret Service fail closed；WSL 仅用于构建与冒烟，不替代原生验收。
- 停止页文案去 Windows 化：`App.tsx` 改为“下次启动 Harness 会重新打开工作台”，
  避免 Ubuntu 包内出现“双击 Harness.exe”。
- 2026-12-02 用户验收 T-008：Windows 单文件启动器、重复启动 `MessageBoxW` 提示与
  停止入口（UI“停止后台”/`--stop`）通过；TDR-008 转 `Accepted`，代码与文档由
  用户提交为 `281a003`。`AGENTS.md` §6 基线先更新为 **137 passed / 28**，
  T-013 新增 Linux 通知测试后当前实际 **142 passed / 28**。
- 新增 T-011 Agent 循环 v0：`src/harness/agent.py` 使用 OpenAI 兼容
  `tools` / `tool_calls`，模型每步至多提议一个 `run_command`；Harness 校验项目
  白名单与参数后创建普通 `pending_approval` 动作，循环本身不批准、不执行。
  用户批准并执行后，手动「继续循环」把 stdout/stderr 前 2 KiB、退出码、耗时、
  截断标志与错误说明回填给模型；步数 1–12、单次 1–8192 tokens、总 token
  1–200000，失败不自动重试、不自动回退模型。
- 新增循环存储与 API：SQLite `agent_loops` 保存循环与 transcript；
  `GET /api/runs/{id}/agent`、`POST /api/runs/{id}/agent`、
  `/agent/continue`、`/agent/cancel`；同一任务只允许一个活动循环。
- 新增 `agent.*` 事件：started、step_requested、step_responded、tool_proposed、
  waiting_action、continued、completed、failed、limit_reached、cancelled、
  interrupted，仅记录模型、参数、usage、延迟、request id、消息/工具数与状态，
  不记录提示词、回复正文、工具参数或工具输出。
- 出机策略接入每一步：首步类别为 `prompt`，transcript 含工具结果后自动追加
  `logs` + `metadata`；拒绝转 `failed`，不读密钥、不发请求。
- 后台重启把残留 `requesting` 循环标为 `interrupted` 并写事件，不重放该步。
- 新增 React「AGENT 循环」面板：启动表单（provider/profile/model/prompt/
  max_steps/max_total_tokens/max_tokens）、状态与预算、transcript、工具结果、
  继续与必填说明的取消；`RunDetail` 接线，SSE `agent.*` 触发刷新；与「本机动作」
  共用一个最大 46vh 的滚动容器。
- 新增 10 个 Python Agent 测试与 7 个 AgentPanel 测试；Python 总数
  **120 passed**，前端 **27 passed**（8 文件）；mypy **19 source files**；
  构建 46 modules（JS 279.25 kB / CSS 17.03 kB）。
- Windows 真实验收（2026-11-29）：`deepseek-flash` 在 run `3a7c17d6…` 提议
  `python -c print(open('marker.txt').read().strip())`；动作先待批准，未批准前
  无新进程；批准后执行 exit 0、36 ms、stdout 14 字节 `T011-TOOL-OK`；继续后
  第 2 步类别为 `["prompt","logs","metadata"]`，循环完成（2 步、1969 tokens）。
  应用内浏览器又完成一轮完整 UI 循环（2 步、2187/10000 tokens），控制台
  0 error/warn。证据 `data/evidence/t011-live-2026-11-29.json`、
  `data/evidence/t011-ui-*.png`、`data/evidence/t011-ui-2026-11-29.txt`
  （仓库忽略）。
- 新增 `docs/decisions/TDR-011-agent-loop.md`：Agent 循环 v0 的状态、预算、审批
  分离、有界回填、出机与重启语义；2026-12-02 用户复核无问题，状态 `Accepted`；
  实现已由用户手动提交为 `b7c604e`，验收记录为 `b063747`。
- 完成 T-012 验收 B（BITONE 项目级数据边界）：真实 `BITONE - dev` 项目根仅作为
  元数据登记，策略 `local_only`；8 个数据类别的预检、使用不存在 profile 的真实
  模型调用与 Agent 循环首步全部被 403 / `egress_blocked` 拒绝，未读密钥、未发
  请求、未创建动作；3 条 `egress.blocked` 审计不含正文，事件无提示词或工具输出；
  未读取 BITONE 文件内容。2026-12-02 用户验收通过，状态 `Done`。证据
  `data/evidence/t012-live-2026-12-02.json`（仓库忽略）。
- 新增 T-008 Windows 单文件启动器：`packaging/windows/Harness.spec` 以
  PyInstaller 6.22.3 one-file 构建 `dist\Harness.exe`；`packaging/windows/entry.py`
  与 `src/harness/desktop.py` 在冻结态通过内部 `--backend` 把同一可执行文件分派
  到后台入口，源码态仍使用 `-m harness`；静态 Web 资产、keyring 元数据与
  Anaconda `Library/bin` 的 OpenSSL/SQLite/FFI 等 DLL 随包。冻结启动器派生后台时
  设置 `PYINSTALLER_RESET_ENVIRONMENT=1`，使后台独立解压，避免父进程清理
  `_MEI*` 后静态资源丢失。`build.ps1` 一条命令构建；`dist/`、`build/` 继续忽略。
- 新增 6 项 Python 测试（`desktop` 分派、冻结/源码命令、环境重置）、4 项通知
  测试（Windows 弹窗分派、user32 调用、无 user32 回退、非 Windows 不弹窗）与
  7 项停止入口测试（API 鉴权/回调/不可用、启动器 `--stop` 分派与保守停止、
  真实进程优雅停止）；Python 总数 **137 passed**；Ruff 全绿；mypy strict
  **21 source files**；前端 **28 passed**；构建 46 modules（JS 280.31 kB /
  CSS 17.49 kB）。用户 2026-12-02 验收后，`AGENTS.md` §6 基线更新为
  **137 passed / 28**；T-013 新增 Linux 通知测试后实际 **142 passed / 28**。
- 重复启动提示：复用健康后台时，Windows 启动器用 `MessageBoxW` 弹窗显示
  “Harness 已在运行”与基础 URL；弹窗实现隔离在 `src/harness/notify.py`，非
  Windows 保持控制台输出；`--no-browser` 不弹窗。启动器锁在打开浏览器与弹窗前
  释放，避免模态弹窗阻塞后续启动。弹窗、停止入口与双击流程已由用户验收。
- 后台停止入口：新增会话鉴权的 `POST /api/shutdown`，在响应发送后由 uvicorn
  `should_exit` 优雅退出（`timeout_graceful_shutdown=5`），lifespan 终止本进程
  动作并清理 `runtime.json`；Web 顶栏新增“停止后台”按钮（二次确认，停止后显示
  “Harness 已停止”页）；启动器新增 `--stop`，读取 `runtime.json`、校验 PID 与
  health 后经 Bearer 令牌请求停止，只等待不强制杀 PID，遇到无法解析/不健康但
  仍存活的进程时明确报错。停止后端口释放，可再次双击启动。
- Windows 打包自测（2026-12-02，临时 home `data/t008-live/final4-home`）：
  最终构建 `dist\Harness.exe` 21,559,902 字节，SHA-256
  `dbbf41063be8f52c56a687bf413146f6e22002a29c8e718358f1c6d72006cb05`；
  默认端口 4276。首次启动 PID **100428**，health/根页面/静态资源 200；
  `Harness.exe --stop` 退出码 0，进程退出、`runtime.json` 删除、端口无 LISTENING。
  再次启动 PID **101036**，应用内浏览器显示顶栏“停止后台”，触发后页面显示
  “Harness 已停止”，后台日志记录完整 graceful shutdown，进程/端口/运行时文件
  均已清理。第三次启动 PID **100780**，再次运行复用同一 PID，`--stop` 退出码 0。
  弹窗与实际按钮点击待用户复核。证据 `data/t008-live/final4-home`（仓库忽略），
  详见 `docs/WORKBOARD.md` 3.11。
- 新增 `docs/decisions/TDR-008-windows-packaging.md`：one-file、冻结态自派生、
  独立解压、DLL 白名单、console、重复启动弹窗、后台停止入口与未签名/无安装器/
  无更新边界；2026-12-02 用户验收后状态 `Accepted`（`281a003`）。
- 建立 M0 本机纵切：FastAPI 回环后台、bootstrap 会话、任务登记、状态流转、
  JSONL 事件日志、SSE、SQLite 索引与 SHA-256 内容寻址产物。
- 建立治理基线：`AGENTS.md`、`docs/COLLABORATION.md`、`docs/STATUS.md`、
  `docs/WORKBOARD.md`、TDR-001（技术栈）与 TDR-002（回环端口与会话）。
- 建立占位 Web UI：任务列表、创建、状态按钮、事件时间线与实时 SSE。
- 建立测试与质量基线：29 个测试；Ruff 全绿；mypy strict 无问题。
- 新增 T-001 Python CLI 启动器：复用健康后台；用 PID、端口、`started_at` 与
  `/api/health` 校验身份；清理过期/损坏 `runtime.json`；`launcher.lock` 与
  `backend.lock` 双层单实例保护；后台输出写入 `logs/backend.log`；超时清理。
  `harness-launcher` 控制台入口与 `python -m harness.launcher` 均可用。
  `.gitignore` 同步忽略 `backend.lock`、`launcher.lock` 与 `logs/`。
- 新增 16 个启动器、运行时与跨进程锁测试，测试总数 **45 passed**；真实进程冒烟
  覆盖启动、复用、强制终止后的过期恢复、并发启动与重复后台退出码 2。
- 新增 T-002 React 19 + TypeScript 5.9 + Vite 7 前端（`frontend/`），替换原生占位页；
  构建输出到 `src/harness/web`，资源带内容哈希；保留任务登记、状态更新、事件时间线、
  人工备注与 SSE 实时追加，新增 401 引导与详情失败重试。
- 新增前端 Vitest 测试 4 项（事件合并 2、主流程 2）；`npm run build` 通过
  （tsc --noEmit + Vite，37 modules）。应用内浏览器实测：表单创建任务（POST 201），
  UI 连续追加备注均经 SSE 实时出现，控制台无 error/warn；全页截图
  `data/evidence/t002-ui-verified.png`，AX/网络记录
  `data/evidence/t002-browser-2026-11-29.txt`。
- 2026-11-29 将 `AGENTS.md` 重写为 Harness 专属 0.2 契约，随后按用户确认升级到 0.3：
  产品边界、跨平台约束、Git 授权、密钥收口、GUI 开发纪律与完成定义均按本项目重写。
- 新增 `docs/decisions/TDR-003-credential-storage.md`：跨平台凭证存储方案 C 已获用户批准。
- 新增 T-009 跨平台凭证存储：`keyring>=25.0,<26.0`（Windows Credential Manager；
  Ubuntu Secret Service 留给后续验证）；`CredentialStore` 只把 provider、profile、
  显示名、掩码与 SHA-256 指纹写入 SQLite，密钥存入 OS 凭证库，凭证 ID 为
  `harness:<provider>:<profile>`；审计写入 `data/audit.jsonl`，不含密钥；凭证库
  不可用时 fail closed（503），不回退明文。
- 新增凭证 API `GET/PUT/DELETE /api/credentials` 与 React「模型凭证」面板：
  本机录入、轮换、删除；界面只显示掩码与指纹，任何 API 响应不回传完整密钥；
  422 校验错误移除 `input`/`ctx`，避免错误回显密钥。
- 新增 12 个 Python 凭证测试（假后端、API、fail closed、422 不回显、元数据无密钥列、
  metadata 写失败回滚、null backend 拒绝）与 2 个前端凭证面板测试；Python 总数
  **57 passed**，前端 **6 passed**。Windows 实机验收使用合成值完成保存/轮换/删除，真实
  `keyring.get_password` 删除后为 None；截图 `data/evidence/t009-credentials-verified.png`，
  记录 `data/evidence/t009-live-2026-11-29.txt`（仓库忽略）。
- T-009 于 2026-11-29 通过用户验收并提交为 `5d7c435`；`AGENTS.md` §6 测试基线按用户
  批准更新为 57 passed（前端 6 passed）。
- 新增 T-004 项目策略与数据出机收口：`src/harness/policy.py` 解析本机 `policies.toml`
  （默认拒绝；`local_only` 无条件禁止云模型；`cloud_allowed` 要求精确模型白名单、
  数据类别白名单与授权人/日期），未知字段、未知数据类别、损坏 TOML 均显式失败并按
  拒绝处理；`CloudEgressGate` 在发送前检查，允许与拒绝都写入 `data/audit.jsonl`，
  审计写失败按拒绝处理。
- 新增 `src/harness/audit.py` 通用 `AuditLog`（fsync、追加写），凭证与出机审计共用；
  凭证成功审计保持原有 `result`/`detail` 字段。
- 新增策略 API `GET /api/policies`、`POST /api/egress/check`（200 允许 / 403 拒绝），
  受会话与来源校验保护；新增只读「数据出机策略」React 面板与检查表单，检查不发送
  任何数据。
- 新增 16 个策略与出机测试、2 个前端策略面板测试；Python 总数 **73 passed**，前端
  **8 passed**。Windows 实机验收：`local_only` 项目检查返回 403 并写审计；允许项目
  返回 200、fingerprint `eb063f2e993f`；审计 3 条 blocked/allowed/blocked。截图
  `data/evidence/t004-policy-verified.png`、`data/evidence/t004-blocked-verified.png`，
  记录 `data/evidence/t004-live-2026-11-29.txt`（仓库忽略）。
- 新增 T-003 模型适配器：`src/harness/llm.py` 固定 `deepseek` / `openai` 供应商与
  base URL，支持 `GET /models` 探测和单轮 `POST /chat/completions`；新增
  `POST /api/models/probe` 与任务级 `POST /api/runs/{run_id}/model/chat`。
- 真实调用强制经过 T-004 的 `CloudEgressGate`：项目取自任务，提示词恒按 `prompt`
  检查；拒绝时返回 403，不读取密钥、不发请求；允许后先写 `egress.allowed` 审计，
  再读 OS 凭证并发请求。
- 新增 `model.requested` / `model.responded` / `model.failed` 事件，仅记录模型、
  参数、prompt 字符数、usage、延迟、request id、错误与策略指纹；不记录提示词、
  回复或密钥。探测写入 `model.probe` 审计。
- 新增前端「模型调用」面板：任务/项目、provider/profile、模型、提示词、数据类别、
  temperature/max_tokens、探测、发送、回复与 usage/延迟/request id/策略指纹/错误；
  新增共享数据类别标签模块；新增 3 个 ModelPanel 测试。
- 新增 14 个 Python 模型适配器测试（策略顺序、提示词强制检查、凭证缺失、上游
  401/超时、探测审计、会话/来源校验、422、未知任务/项目、畸形模型列表、NO_PROXY
  回归）；Python 总数 **87 passed**，前端 **11 passed**，mypy **15 source files**。
- Windows 真实 DeepSeek 验收（2026-11-29）：探测 200 / 162 ms，模型
  `deepseek-flash`、`deepseek-v4-pro`；真实对话 200 ×2（v4-pro usage 98/64/162、
  `finish_reason=length`、正文空；flash usage 45/114/159、`finish_reason=stop`，
  回复 25 字符）；真实错误模型 400 并写 `model.failed`（stage=request、
  error_type=invalid_request_error、137 ms）。真实 key 由用户本机 UI 输入，
  扫描 live 数据、证据与构建产物 0 命中。截图 `data/evidence/t003-live-chat.png`、
  `data/evidence/t003-live-error.png`，记录 `data/evidence/t003-live-2026-11-29.txt`。
- 新增 `docs/decisions/TDR-005-model-adapter.md`：固定供应商、策略前置、密钥顺序、
  元数据事件、直连与无重试边界；状态 Review，待用户复核。
- 完成 T-005 验收 A（2026-11-29 用户验收，记录提交 `378d120`）：真实实验作业2 的
  只读验证命令在同一 run 记录首次失败（Harness `.venv` 缺 numpy，exit 1）、
  `deepseek-flash` 失败分析、同命令换 Anaconda 解释器复跑成功（exit 0，37 项
  一致）与 `deepseek-v4-pro` 续跑摘要；首次 v4-pro 1024 tokens 空正文如实记录，
  4096 重试成功。24 条事件、3 条 `egress.allowed`、产物 SHA-256 校验、7 个关键
  输入哈希前后一致；外部命令由验收驱动执行，**未新增命令执行器**。证据见
  `data/evidence/t005-*`（仓库忽略）。
- 新增 T-006 长任务检查点与恢复语义：`RunStatus` 增加 `interrupted`；后台启动时
  把残留 `running` 任务先写 `run.interrupted` 再标为 `interrupted`，不探活外部
  进程、不重放、不重试。检查点存为 `run.checkpoint` 事件（随机 ID、label、note、
  external_state），读取时严格解析，坏事件显式失败。
- 新增检查点与恢复 API：`POST/GET /api/runs/{id}/checkpoints`；
  `POST /api/runs/{id}/resume` 只接受最新检查点、已核实外部状态（不允许
  `unknown`）与非空依据；`PATCH /api/runs/{id}` 从 `interrupted`/`unknown` 直接
  改 `running` 返回 409，必须走恢复接口。
- 新增前端检查点面板、恢复警告与确认表单、`?run=` 深链和“按任务 ID 接回”；
  关闭标签页不停后台，重新打开后按任务历史与最后 seq 重连 SSE。新增
  `docs/decisions/TDR-006-checkpoint-recovery.md`（状态 Review）。
- 新增 6 个 Python 恢复/存储测试与 5 个前端检查点/深链测试；Python 总数
  **93 passed**，前端 **16 passed**，mypy **16 source files**；构建更新为
  43 modules（JS 257.38 kB / CSS 12.42 kB）。Windows 实机完成两次验收：
  run `5857b34f…` 强制终止后台后 `interrupted`、直接 PATCH 409、恢复 200、
  最终 succeeded；run `47648fdf…` 在应用内浏览器按 `?run=` 接回，填写核实依据
  并恢复后标为成功。证据 `data/evidence/t006-live-2026-11-29.{json,txt}`、
  `data/evidence/t006-ui-2026-11-29.png`、`data/evidence/t006-ui-2026-11-29.txt`
  （仓库忽略）；未验证 Ubuntu、外部进程探活、自动重放/重试与检查点回滚。
- 新增 T-010 本机动作运行时 v0：`home/projects.json` 项目根登记（严格校验 32 位
  十六进制 id、绝对根路径、名称与根路径唯一、未知字段与损坏 JSON 显式失败）；
  仅 `run_command` 工具白名单；提议与审批/执行分离，未批准执行返回 409；cwd 与
  相对可执行文件限制在项目根，裸命令经 `shutil.which`；argv 中已知密钥形态拒绝；
  策略预检（未配置记 `unconfigured`）；超时/取消只终止直接子进程；stdout/stderr
  各 1 MiB 上限并保存为内容寻址产物；后台重启把残留 `running` 动作标为
  `interrupted`，不探活、不重放。
- 新增动作 API `GET /api/tools`、`GET/POST /api/projects`、
  `GET/POST /api/runs/{id}/actions`、`GET /api/actions/{id}` 与
  `POST /api/actions/{id}/{approve|reject|execute|cancel}`；新增 React「项目」
  与「本机动作」面板，`action.*` SSE 事件触发动作列表刷新。
- 新增 17 个 Python 项目/动作测试与 4 个前端动作面板测试；Python **110 passed**，
  前端 **20 passed**（7 文件），mypy strict **18 source files**，构建 45 modules
  （JS 269.45 kB / CSS 15.10 kB）。
- Windows 实机验收（2026-11-29）：临时 home `data/t010-live/home`、端口 4281。
  未批准执行 **409**；冒烟动作成功（exit 0、71 ms、stdout 40 / stderr 18 字节，
  产物 SHA-256 与下载字节一致）；超时 2 s 后 `timed_out`（2036 ms，部分 stdout
  21 字节）；取消保留取消说明；意外退出 3 → `failed`、期望退出码 3 → `succeeded`；
  cwd 越界与 argv 密钥形态 **400**。强制终止后台后重启，动作 `0ef92992…` 变为
  `interrupted`（`backend_restart`），`run.interrupted`/`action.interrupted`
  事件齐全，未重放。应用内浏览器完成提议 → 批准 → 执行，动作成功并显示产物链接，
  事件 #1–#6 经 SSE 实时出现，控制台 0 error/warn。证据
  `data/evidence/t010-live-2026-11-29.json`、`t010-ui-2026-11-29.{png,txt}`、
  `t010-backend*.log`（仓库忽略）。

### Changed（早期条目，2026-12-02 及更早）

- 2026-12-02 按 T-015A 源码重建三份分发包，修复此前只更新 `src/harness/web`
  而未更新 `.exe`/`.deb` 的遗漏：`dist/Harness.exe` **21,576,931 字节**
  SHA-256 `42db736a…`；`Harness-linux-x86_64` **23,787,992 字节**
  SHA-256 `dd2e77b7…`；`harness-workbench_0.0.1_amd64.deb`
  **23,450,530 字节** SHA-256 `c7dc0c3a…`。Windows 包复验 health/根页面 200、
  `index-CdwGci3f.js`/`index-5cHBhjYk.css` 200、JS 含 Gitea UI、未认证
  `/api/gitea/status` 401、bootstrap 后 200/`configured=false`，`--stop`
  清理 runtime 与 4278；Linux `verify.sh` 输出 `health=200 root=200 js=200
  css=200 runs=401 bootstrap=303 port=43707`，`.deb` 内二进制哈希与 one-file
  一致，解包二进制复验 Gitea UI/API 与停止，两份 Linux 产物已复制到
  Windows `dist/`。README 同时澄清 `python -m harness` 不支持 `--stop`，
  源码停止用 Ctrl+C 或 `harness-launcher.exe --stop`。真实 Gitea 令牌/隧道
  仍未验收。
- 默认端口选定 4276（HARN 九宫格映射），候选 4276–4279，用户已确认保持该范围；
  全部占用时回退到系统分配；实际端口与启动令牌写入 `runtime.json`。
- 任务排序改为 SQLite `rowid`，避免同一秒创建时排序不确定。
- README、STATUS、WORKBOARD 移除我方本机绝对路径；交接书与已提交历史中的路径待用户决定。
- 分支口径与当前仓库对齐：单人阶段在 `main` 小步提交，agent 默认不自动提交或推送。
- 用户确认 GUI 开发纪律采用 B 方案：允许回环 UI 的浏览器验收，OS 级自动化默认禁止、
  例外逐次批准；产品运行期桌面控制另立 TDR。
- 用户批准 TDR-003 方案 C：OS 凭证库抽象，允许 CI 临时环境变量与多 profile；
  无头 Ubuntu vault 暂不实现。
- 前端构建资源纳入包数据（`web/assets/*`）；Python 静态资源测试改为解析 Vite
  `index.html` 中的哈希 JS/CSS 并校验 MIME，不再依赖旧的 `/app.js`、`/styles.css`。
- `create_app` 支持注入凭证后端以便测试；`Settings` 增加 `audit_path`；
  `pyproject.toml` 声明 `keyring` 运行时依赖（本机安装 25.7.0）。
- 凭证轮换时若未提供新显示名，保留已有显示名，不再回退为 provider。
- `Settings` 增加 `policies_path`；`create_app` 创建并挂载 `CloudEgressGate`，允许测试
  注入；静态构建产物更新为 39 modules（JS 243.34 kB / CSS 9.29 kB）。
- `httpx` 从开发依赖移入运行时依赖；`create_app` 支持注入 `httpx.BaseTransport`，
  `ModelGateway` 挂载到 `app.state`；静态构建产物更新为 41 modules
  （JS 249.36 kB / CSS 10.57 kB）。
- T-006 前端构建产物更新为 43 modules（JS 257.38 kB / CSS 12.42 kB）；新增
  检查点面板、恢复确认、深链接回与按任务 ID 接回。
- T-010 前端构建产物更新为 45 modules（JS 269.45 kB / CSS 15.10 kB）；新增项目
  面板与本机动作面板，SSE `action.*` 事件触发动作刷新；`Settings` 增加
  `projects_path`，`create_app` 挂载项目注册表与动作运行时。
- `llm.py` 增加 OpenAI 兼容 `tools` / `tool_calls` 与 `complete` 入口；
  `ModelGateway.chat` 保留并委托 `complete`，原有单轮调用行为不变。
- `create_app` 挂载 Agent 循环运行时；T-011 前端构建产物更新为 46 modules
  （JS 279.25 kB / CSS 17.03 kB），新增 Agent 面板并调整动作面板容器。
- 2026-12-02 经用户批准更新 `AGENTS.md` §6 测试基线为 137 passed
  （前端 28 passed）；T-013 新增 Linux 通知测试后当前实际 142 passed。
- 新增 `docs/decisions/TDR-004-data-egress-policy.md`：本机策略文件、默认拒绝、
  发送前检查与审计；状态 Review，待用户复核。
- TDR-004 随 T-004 用户验收转为 Accepted；T-003 与 TDR-005 于 2026-11-29
  通过用户验收，TDR-005 转为 Accepted；T-005 记录由用户提交为 `378d120`。
  验收用真实 DeepSeek key 经用户确认保留在 Windows Credential Manager
  （`Harness-dev`）。T-006 已由用户验收关闭并提交为 `8a8a711`。T-010 已由用户
  验收并提交为 `6922979`，TDR-010 转为 Accepted；T-011 已由用户复核并提交为
  `b7c604e`，TDR-011 转为 Accepted；T-012 验收 B 已由用户验收通过。`AGENTS.md`
  §6 测试基线已按用户批准更新为 137 / 28；T-013 后实际 142 / 28。

### Fixed

- 同步 `dist/Harness-linux-x86_64` 为 T-019 one-file（**24,101,688 字节**，
  SHA-256 `8ff5dccd0f5bfafe04caebe99810ad8cd30855f3446e51acfe8f2abc07895c09`），
  此前副本仍为 T-018 产物；现与 `dist/Harness` 哈希一致。
- 修复 Gitea 仓库详情把慢响应误报为“隧道未连接”：`RZTL/RZTL` 的提交列表默认
  携带 diff 统计/验证/文件明细，响应约 965 KB、耗时约 9 秒，超过原 6 秒统一
  超时。现在 `/commits` 显式请求 `stat=false&verification=false&files=false`
  （约 12 KB、0.15 秒，真实详情约 0.54 秒）；连接超时仍映射
  `gitea_unreachable`，读取超时独立映射 **504 / `gitea_timeout`** 并明确隧道
  可达但响应过慢；连接/读取超时拆为 3 秒/10 秒。前端详情错误带仓库名，避免
  绿色连接状态与红色隧道提示并存。新增读超时映射与精简提交参数测试。
  当前 Python **164 passed**、前端 **45 passed**。
- 修复 `packaging/linux/build.sh` 在 WSL `/mnt/<drive>` 下构建 `.deb` 失败：
  `dpkg-deb` 拒绝 0777 的 `DEBIAN` 控制目录。现在在 `${TMPDIR:-/tmp}` 组装
  包树并用 `trap` 清理，避免依赖 Windows 盘权限语义。
- 固定 `.js/.mjs/.css/.json/.svg` 的 MIME 类型，修复 Windows 注册表将 `.js` 报为
  `text/plain`、导致 ES module 被浏览器拒绝、UI 无法加载的问题；新增对应测试。
- 浏览器实测确认任务详情、事件回放与 SSE 实时追加均正常（截图
  `data/evidence/m0-ui-verified.png`）。
- 凭证 API 的请求校验失败统一移除 `input`/`ctx`，防止 FastAPI 默认 422 响应把
  提交的密钥回显给客户端；新增回归测试。
- 模型适配器改为 `trust_env=False` 直连：httpx 0.29 会把 `NO_PROXY` 中的 `[::1]`
  解析为非法端口并在发请求前抛 `InvalidURL`（真实探测先返回 500）；新增
  `test_adapter_client_ignores_malformed_proxy_environment` 守护。
- 修复取消动作丢失取消元数据：执行监视线程原先用启动时的旧记录构造终态，导致
  `cancel_requested`/`cancel_note` 被覆盖；改为以存储中的最新记录为基础，并新增
  回归断言。
- 动作监视线程增加兜底失败记录：未预期异常不再让动作永久停留在 `running`，
  而是写入 `failed` / `monitor_error` 并打印 traceback。

### Known issues

- 强制终止后台仍会留下过期 `runtime.json`；Windows 启动器会校验 PID 与
  `/api/health` 并清理，直接运行后台不会。
- Windows 启动器自动打开系统浏览器、重复启动弹窗与停止入口已在打包版实测并由
  用户验收；Ubuntu 原生桌面的浏览器打开与桌面菜单仍未验证。
- 启动器超时清理依赖 `runtime.json` 中的真实 PID（Windows venv 的 `python.exe`
  是 redirector），该失败路径未构造独立回归测试。
- SSE 未处理 `Last-Event-ID`，客户端按 seq 去重。
- 前端真实浏览器 E2E 未自动化；当前为 Vitest + jsdom 组件测试与手工验收。
- 凭证存储仅在 Windows Credential Manager 上验证；Ubuntu Secret Service 未验证，
  CI 临时环境变量 key 路径未实现；同一 OS 用户下的其他进程仍可读取该用户凭证。
- 数据出机策略已接入真实模型调用：拒绝时 403 且不读密钥、不发请求；数据类别仍是
  调用方标签，不做内容扫描；无逐次发送确认；策略文件与审计依赖 OS 用户账户隔离；
  Ubuntu 未验证。
- 模型适配仅验证 DeepSeek；OpenAI 同协议未真测。无流式、工具、多轮上下文、响应
  持久化、自动重试、代理与成本/限流控制；回复只在当前 UI，刷新即失。
- 模型适配器不读取环境代理（`trust_env=False`）；需要代理时必须显式设计并纳入
  策略/审计。首次冷连接在本机曾接近连接超时并出现一次 502，需用户重试。
- 2026-11-29 DeepSeek `/models` 只返回 `deepseek-flash`、`deepseek-v4-pro`，
  `deepseek-chat` 不在列表；策略需使用实测 ID。`deepseek-v4-pro` + max_tokens 64
  会因推理预算耗尽返回空正文（`finish_reason=length`），UI 如实显示。
- 策略检查返回 403 时浏览器控制台会记录资源加载错误，属预期网络日志，不是 JS 异常。
- 交接书与初始提交 `a675fda` 仍含本机绝对路径；开源前需决定是否清理历史。
- T-006 恢复只支持最新检查点；不探活外部进程、不自动重放/重试、不校验产物；
  无检查点分支、回滚、删除或保留策略；损坏检查点事件显式失败（API 500），
  尚无隔离/修复工具。Ubuntu 未验证。
- 本机动作运行时不是沙箱：命令以当前 Windows 用户权限运行，可读写项目根以外的
  文件并自行联网；无网络/资源隔离；T-019 起超时/取消/后台关闭终止 Windows Job、
  POSIX 或 WSL2 进程组并确认时记 `process_tree_terminated`，但 Job 绑定竞态与
  `setsid` 逃逸不保证捕获，SSH 远端仍可能残留；强制杀死后台后不探活、不接管；
  argv 密钥检查只是形态启发，输出与环境不扫描；无自动重试、文件写入工具；
  Agent 循环为人工逐步推进（T-011），无自动继续、自动执行、多工具或并行工具。
- T-010 动作运行时已由用户验收并提交为 `6922979`；验收临时数据在
  `data/t010-live`（仓库忽略）。
- T-011 Agent 循环仍是人工逐步推进：无自动继续、自动执行、多工具/并行工具与
  文件写入工具（T-018 已补只读 `list_files`/`read_file`）；token 上限依赖供应商
  usage，未知时只按步数限制；transcript 存
  本机 SQLite（含提示词与有界工具输出），无保留策略或内容扫描；同任务只允许
  一个活动循环；Ubuntu 与 OpenAI 真实工具调用未验证。T-011 已于 2026-12-02
  通过用户复核。验收临时数据在 `data/t011-live`（仓库忽略）。
- T-012 验收 B 只验证标签级策略：不做内容扫描；跨项目记忆尚未实现，未来实现时
  必须复用同一策略门；BITONE 内容未读取；Ubuntu 未验证。该验收已于 2026-12-02
  通过用户验收。验收临时数据在 `data/t012-live`（仓库忽略）。
- Ubuntu T-013 仅在 WSL 26.04.1 完成构建、无头验收与 UI 停止冒烟；未执行
  `apt install`/卸载，桌面菜单、`/usr/bin/harness` 符号链接、系统浏览器、
  zenity 实际弹窗、Secret Service 凭证库与真实模型调用均未在原生 Ubuntu 验证。
  `.deb` 未签名，仅依赖 `libc6`，zenity 与 gnome-keyring 为 Recommends；
  WSL 证据不能替代原生双系统验收。
- 正式名称与许可证未定。
