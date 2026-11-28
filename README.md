# Harness

> 本机优先的个人 Agent 工作台。工作名 **Harness**；正式名称与许可证待定。

目标：隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本和验证结果，
并从合适的位置继续。当前只在 Windows 11 上验证，后台只监听回环地址。
未来计划扩展到 Windows 桌面应用与 Ubuntu；在真实验证前不宣称已支持。

当前阶段：**M0.2**。已有 Python CLI 启动器与 React + TypeScript Web UI；尚未接入
模型，尚未实现 Agent 循环、工具权限、数据出机策略、分层记忆、检查点恢复和
桌面 `.exe` 启动器。

## 当前可用

- `127.0.0.1` 本机后台，优先端口 `4276`，占用时自动回退。
- Python CLI 启动器：复用健康后台；校验 PID 与 `/api/health`；清理过期
  `runtime.json`；同一状态目录只允许一个后台。
- 启动令牌 + bootstrap 会话 + Host/Origin 校验。
- 任务登记、状态流转、事件时间线。
- 每任务一份 append-only JSONL 事件日志（fsync，行号即 seq）。
- SQLite（WAL）索引；内容寻址产物（SHA-256）。
- SSE 实时事件流。
- React 19 + TypeScript 5.9 + Vite 7 Web UI：任务登记、状态更新、事件时间线、
  人工备注与 SSE 实时追加；构建产物随包分发，运行时不依赖 Node。

## 快速开始

前置：Python 3.11+（本机用 Anaconda base 3.13.18）。运行产品不需要 Node；
只有修改 `frontend/` 并重新构建静态资源时才需要 Node 20.19+。

```powershell
# 在 Harness 仓库根目录执行
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 推荐：启动器；已在运行时复用后台并打开浏览器
.\.venv\Scripts\harness-launcher.exe

# 仅启动后台（在前台控制台运行）
.\.venv\Scripts\python.exe -m harness
```

启动器在后台拉起 Python 后台，日志写入 `%LOCALAPPDATA%\Harness\logs\backend.log`；
强制终止后留下的过期 `runtime.json` 会在下次启动时校验并清理。启动后会自动打开
系统浏览器；也可以手动读取 `%LOCALAPPDATA%\Harness\runtime.json` 中的 `port` 与
`token`，访问 `http://127.0.0.1:<port>/bootstrap?token=<token>`。

无浏览器启动：

```powershell
.\.venv\Scripts\harness-launcher.exe --no-browser
.\.venv\Scripts\python.exe -m harness --no-browser
```

环境变量：`HARNESS_HOME` 覆盖状态目录（测试用）。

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

2026-11-29 基线：Python **45 passed**；前端 **4 passed**；Ruff 全绿；mypy strict
无问题。真实进程、启动器、过期 runtime 恢复与浏览器交互证据见
[docs/STATUS.md](docs/STATUS.md)。

## 架构

```text
Python CLI 启动器（桌面 .exe 后续）
        │  锁 / 读取 runtime.json / PID + 健康检查
        ▼
Python 后台（FastAPI，127.0.0.1）
   ├── 会话与来源校验
   ├── 任务索引（SQLite WAL）
   ├── 事件日志（每任务 JSONL，append-only）
   ├── 产物（SHA-256 内容寻址）
   └── SSE ──► 系统浏览器 Web UI
```

设计取舍见：

- [TDR-001 技术栈](docs/decisions/TDR-001-tech-stack.md)
- [TDR-002 回环端口与会话](docs/decisions/TDR-002-loopback-port.md)
- [TDR-003 跨平台凭证存储](docs/decisions/TDR-003-credential-storage.md)
- [交接书](Harness项目搭建交接书.md)（设计输入，不是当前状态）

## 目录

```text
src/harness/          后台、存储、事件、产物
src/harness/web/      Vite 构建后的静态资源（由前端构建生成）
frontend/             React + TypeScript UI 源码
tests/                Python 单元与集成测试
docs/                 STATUS、WORKBOARD、协作纪律、TDR
AGENTS.md             agent 强制入口
CHANGELOG.md          变更记录
```

## 边界

- 不做远程指挥、局域网服务、即时通讯网关或云控制台。
- 云模型只由本机后台在项目策略允许时主动调用；仅本地项目禁止自动回退到云模型。
- 密钥、运行时数据、本机路径不进入 Git。
- 开发期不使用鼠标/键盘/UIA 自动化绕过 API 或测试；产品级桌面控制是未来的显式授权能力。

## 许可证

待定。开源前必须补齐 LICENSE、SECURITY.md、第三方声明与名称确认。
