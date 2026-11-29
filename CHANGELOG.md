# Changelog

All notable changes to Harness are documented in this file.

## Unreleased

### Added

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

### Changed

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
- 新增 `docs/decisions/TDR-004-data-egress-policy.md`：本机策略文件、默认拒绝、
  发送前检查与审计；状态 Review，待用户复核。

### Fixed

- 固定 `.js/.mjs/.css/.json/.svg` 的 MIME 类型，修复 Windows 注册表将 `.js` 报为
  `text/plain`、导致 ES module 被浏览器拒绝、UI 无法加载的问题；新增对应测试。
- 浏览器实测确认任务详情、事件回放与 SSE 实时追加均正常（截图
  `data/evidence/m0-ui-verified.png`）。
- 凭证 API 的请求校验失败统一移除 `input`/`ctx`，防止 FastAPI 默认 422 响应把
  提交的密钥回显给客户端；新增回归测试。

### Known issues

- 强制终止后台仍会留下过期 `runtime.json`；Python 启动器会校验 PID 与 `/api/health`
  并清理，直接运行后台不会；桌面 `.exe` 启动器尚未实现。
- 启动器自动打开系统浏览器只有单元测试，未做实机点击验收。
- 启动器超时清理依赖 `runtime.json` 中的真实 PID（Windows venv 的 `python.exe`
  是 redirector），该失败路径未构造独立回归测试。
- SSE 未处理 `Last-Event-ID`，客户端按 seq 去重。
- 前端真实浏览器 E2E 未自动化；当前为 Vitest + jsdom 组件测试与手工验收。
- 凭证存储仅在 Windows Credential Manager 上验证；Ubuntu Secret Service 未验证，
  CI 临时环境变量 key 路径未实现；同一 OS 用户下的其他进程仍可读取该用户凭证。
- 数据出机策略尚无模型适配器实际调用；数据类别是调用方声明的标签，不做内容扫描；
  无逐次发送确认；策略文件与审计依赖 OS 用户账户隔离；Ubuntu 未验证。
- 策略检查返回 403 时浏览器控制台会记录资源加载错误，属预期网络日志，不是 JS 异常。
- 交接书与初始提交 `a675fda` 仍含本机绝对路径；开源前需决定是否清理历史。
- `docs/COLLABORATION.md` 仍保留 `dev/main` 旧分支口径，与当前单人 `main` 模式待收敛。
- 正式名称与许可证未定。
