# Harness

> 本机优先的个人 Agent 工作台。工作名 **Harness**；正式名称与许可证待定。

目标：隔天换一个模型，仍能找到昨天用的工程、数据、参数、工具版本和验证结果，
并从合适的位置继续。当前只在 Windows 11 上验证，后台只监听回环地址。
未来计划扩展到 Windows 桌面应用与 Ubuntu；在真实验证前不宣称已支持。

当前阶段：**M0 走通骨架**。尚未接入模型，尚未实现 Agent 循环、工具权限、
数据出机策略、分层记忆、检查点恢复和 `.exe` 启动器。

## 当前可用

- `127.0.0.1` 本机后台，优先端口 `4276`，占用时自动回退。
- 启动令牌 + bootstrap 会话 + Host/Origin 校验。
- 任务登记、状态流转、事件时间线。
- 每任务一份 append-only JSONL 事件日志（fsync，行号即 seq）。
- SQLite（WAL）索引；内容寻址产物（SHA-256）。
- SSE 实时事件流。
- 占位 Web UI（原生 HTML/JS，M1 迁移到 React + TypeScript）。

## 快速开始

前置：Python 3.11+（本机用 Anaconda base 3.13.18）。M0 不需要 Node。

```powershell
# 在 Harness 仓库根目录执行
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m harness
```

启动后会自动打开系统浏览器；也可以手动读取
`%LOCALAPPDATA%\Harness\runtime.json` 中的 `port` 与 `token`，
访问 `http://127.0.0.1:<port>/bootstrap?token=<token>`。

无浏览器启动：

```powershell
.\.venv\Scripts\python.exe -m harness --no-browser
```

环境变量：`HARNESS_HOME` 覆盖状态目录（测试用）。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m mypy
```

2026-11-29 基线：**29 passed**；Ruff 全绿；mypy strict 无问题。
真实进程冒烟与重启恢复证据见 [docs/STATUS.md](docs/STATUS.md)。

## 架构

```text
Windows 启动器（后续）
        │  读取 runtime.json / 健康检查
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
- [TDR-003 跨平台凭证存储（提案）](docs/decisions/TDR-003-credential-storage.md)
- [交接书](Harness项目搭建交接书.md)（设计输入，不是当前状态）

## 目录

```text
src/harness/          后台、存储、事件、产物、占位 UI
tests/                单元与集成测试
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
