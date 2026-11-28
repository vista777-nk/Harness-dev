# Harness 当前状态（唯一事实源）

> **权威性**：本文件是仓库“当前能力、验证结果与工程债”的唯一事实源。
> 最近核实：2026-11-29（Qoder）。阶段：**M0 走通骨架**。
> 更新规则：任何能力声明必须附命令、日期与证据路径；没有当天运行就写“未验证”。
> 设计输入见 [交接书](../Harness项目搭建交接书.md)，它不是当前状态。

## 1. 当前结论

M0 已具备一条可运行的本机纵切：Windows 本机 Python 后台、回环 HTTP API、
bootstrap 会话、任务登记、状态更新、JSONL 事件日志、SSE 事件流、SQLite 索引、
内容寻址产物、静态占位 UI。**尚未接入任何模型，尚未实现 Agent 循环、工具权限、
数据出机策略、分层记忆、检查点恢复、React 前端和 `.exe` 启动器。**

仓库已由用户在 GitHub 初始化并推送：`main` 与 `origin/main` 同步。端口范围
`4276–4279` 已由用户确认（2026-11-29）。未来目标是 Windows 桌面应用与 Ubuntu；
当前只有 Windows 11 实机验证，Ubuntu 与桌面打包均未实现。

## 2. 当天验证事实

| 项目 | 结果 | 命令 / 证据 |
|---|---|---|
| 单元与集成测试 | **29 passed**，1 warning（Starlette TestClient 建议 httpx2） | `.\.venv\Scripts\python.exe -m pytest` |
| Ruff | **All checks passed** | `.\.venv\Scripts\ruff.exe check . --output-format concise` |
| mypy strict | **no issues found in 8 source files** | `.\.venv\Scripts\python.exe -m mypy` |
| 真实进程冒烟 | 后台监听 `127.0.0.1:4276`；`/api/health` 200；未认证 `/api/runs` 401；bootstrap 303；伪造 Origin 403 | 临时 home：`%TEMP%\harness-smoke\runtime.json`（仓库外） |
| 任务与事件 | 创建任务、写入 `note`，事件 seq 1/2；SSE `after=1` 只回放 seq 2 | 临时 home 下 `data/runs/<id>/events.jsonl` |
| 重启恢复 | 强制停止后重启同一 home，任务列表与事件仍在 | 同一临时 home；当次重启 PID 44392，仍为端口 4276 |
| 静态资源 MIME | `/app.js` 返回 `text/javascript`，`/styles.css` 返回 `text/css`；修复 Windows 注册表把 `.js` 猜成 `text/plain`、导致 ES module 被浏览器拒绝的问题 | 新增测试 `test_static_assets_have_javascript_mime_type`；浏览器强制无缓存重载 |
| 浏览器 UI | 通过 | UI 显示 `v0.0.1 · 4276 · pid 49496`；任务列表 2 条；选择任务后出现事件 #1；在 UI 提交备注后事件 #2 经 SSE 实时出现，无需刷新 | 应用内浏览器（Chromium）；截图 `data/evidence/m0-ui-verified.png` |
| UTF-8 | 中文标题/项目经 API 写入并用字节检查确认 UTF-8 正确 | Git Bash 控制台按 GBK 显示会乱码，属终端显示问题，不是数据问题 |
| 仓库复检 | `main...origin/main` 同步；1 个提交 `a675fda`；工作区在本次文档修改前干净；提交由用户手工完成，无 `Agent` trailer；未发现 API key/令牌模式；README/STATUS/WORKBOARD 含本机绝对路径（本轮已清理我方文档） | `git status --short --branch`、`git log -1`、`git ls-files`、模式扫描（2026-11-29） |

## 3. 环境事实（本机）

| 项目 | 值 |
|---|---|
| OS | Windows 11 10.0.26100，x64 |
| Shell | Git Bash |
| 系统 Python | 3.14.7 |
| Anaconda | 26.10.0，base Python 3.13.18 |
| 项目环境 | `.venv`，由 Anaconda base 创建，Python 3.13.18 |
| Node / npm | 20.20.2 / 10.8.2 |
| Git | 2.50.1.windows.1 |
| GitHub | `origin` 指向 `Harness-dev`；工作分支 `main` |
| uv / Ollama | 均未安装（用户暂不使用 uv；Ollama 尚未安装） |
| 磁盘 | 开发盘剩余约 638 GB |
| TCP 动态端口 | **1024–59999**（启动端口 1024，端口数 58977） |
| 排除端口段 | 10323–10922、25876–25975、50000–50059 |

## 4. 能力矩阵

| 范围 | 状态 | 已验证内容 | 边界 / 未验证 |
|---|---|---|---|
| 回环后台 | ✅ | 绑定 127.0.0.1；4276 优先，占用时回退；运行时文件 | 强制杀进程会留下过期 `runtime.json`，启动器必须验 PID/健康 |
| 会话安全 | ✅ 基础 | 启动令牌、HttpOnly/SameSite=Strict cookie、bootstrap、Host/Origin 校验 | 无 CSRF token 轮换；无 TLS（回环 HTTP） |
| 任务登记 | ✅ | 创建、列出、读取、状态流转 | 无取消/恢复语义；无检查点 |
| 事件日志 | ✅ | 每任务 JSONL、fsync、行号即 seq、损坏行显式报错 | 单进程写入；无跨进程锁；无日志轮转 |
| SSE | ✅ 基础 | `after` 回放、断线自动重连 | 未处理 `Last-Event-ID`；客户端按 seq 去重 |
| 产物 | ✅ 基础 | SHA-256 内容寻址、去重、base64 上传、下载 | 无大文件流式上传；无保留策略 |
| Web UI | ✅ 基础 | 浏览器实测任务列表、任务详情、事件时间线、UI 提交备注经 SSE 实时追加；截图留证 | 原生 HTML/JS 占位，非 TypeScript/React；浏览器行为未自动化 |
| 模型适配 | ❌ | — | 尚未接入 DeepSeek 或任何模型 |
| Agent 循环 / 工具 | ❌ | — | 无上下文组装、工具调度、权限与审计 |
| 数据出机策略 | ❌ | — | 无项目策略文件与出机收口 |
| 分层记忆 | ❌ | — | 无偏好、项目事实、运行记录、经验晋升 |
| 启动器 / 打包 | ❌ | — | 无 `.exe`、无托盘、无更新 |
| Bifrost 桥接 | ❌ | — | 未接 stdio MCP |
| Windows 桌面 / Ubuntu | ❌ | — | 仅为设计约束；无桌面打包、无 Ubuntu 实机运行 |

## 5. 已知工程债

1. **过期运行时文件**：强制终止不会清理 `runtime.json`；开发启动器必须先读 PID 并探测
   `/api/health`，不能只凭文件存在启动或复用。
2. **SSE 重连语义**：服务端未读取 `Last-Event-ID`；当前依赖 URL 的 `after` 与客户端去重。
3. **事件日志单进程假设**：seq 缓存在进程内；将来多进程或外部写入需要改造。
4. **UI 技术债**：M0 占位页用原生 HTML/JS，未使用 TypeScript；M1 迁移到 Vite + React + TS。
   浏览器级交互验证已于 2026-11-29 手工完成，但未自动化。
5. **测试覆盖缺口**：SSE、bootstrap cookie 的浏览器行为、端口回退的真实占用竞争、
   强制终止后的恢复均未自动化；目前只有进程冒烟与手工浏览器验收。
6. **依赖提示**：Starlette 1.10 对 `httpx` 的 TestClient 给出 httpx2 迁移警告；测试通过。
7. **Windows MIME 注册表**：`.js` 可能被系统猜成 `text/plain`；应用启动时已显式固定
   `.js/.mjs/.css/.json/.svg` 的媒体类型，并由测试守护。
8. **本机路径与历史**：README/STATUS/WORKBOARD 中的我方本机路径已改为占位符；
   交接书与已提交历史仍含本机路径。开源前需用户决定是否改写历史。
9. **凭证存储未实现**：TDR-003 仅完成方案提案；`keyring` 未加入依赖，未做真实读写。
   UI、日志与配置不得提前宣称已支持密钥管理。
10. **跨平台未验证**：核心虽按跨平台约束编写，但 Ubuntu 与 Windows 桌面打包均未运行。
11. **未决纪律**：GUI 自动化条款仍按默认口径试运行，待用户确认后定稿。
12. **控制台编码**：Git Bash 以 GBK 显示中文；API 与文件为 UTF-8。不得据此误判数据损坏。

## 6. 下一步优先级

1. M0.1：启动器 + 过期 runtime 检测 + 单实例保护；验收：杀进程后重启不误接旧端口。
2. M0.2：React + TypeScript UI 替换占位页；验收：浏览器创建任务并实时看到事件。
3. M1 前置：TDR-003 凭证存储 + 项目策略文件与数据出机收口；验收：真实 OS 凭证库
   可写入/轮换/删除，禁止出机项目被拦截并留下审计事件。
4. M1：DeepSeek / OpenAI 兼容适配器与能力探测；验收：一次真实调用，记录模型标识、
   参数、用量与错误（密钥不进入日志）。
5. M2：验收 A（实验作业2 跨模型续跑）与验收 B（BITONE 数据边界）。

## 7. 已确认与待用户决策

已确认（2026-11-29）：端口保持 `4276–4279`；仓库使用 `main`。

待用户决策：

1. 正式名称与许可证（开源前必须确定）。
2. TDR-003 凭证方案：是否批准方案 C（OS 凭证库抽象，推荐）；是否允许 CI 用环境变量；
   是否需要无头 Ubuntu 的口令加密 vault；是否允许多 profile。
3. GUI 自动化纪律：`AGENTS.md` 第 3 节第 7 条的默认口径是否确认（详见本轮说明）。
4. 是否清理交接书与已提交历史中的本机路径（改写历史需单独授权）。
5. 是否把 `docs/COLLABORATION.md` 的 `dev/main` 旧分支条款一并收敛到当前单人 `main` 模式。
