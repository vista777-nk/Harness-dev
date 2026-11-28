# TDR-001：技术栈基线

> **状态**：已接受（试运行）
> **日期**：2026-11-29
> **决策者**：用户授权 Qoder 按建议执行；正式名称与许可证待定

## 背景

交接书确定产品形态为 Windows 启动器 + 本机 Python 后台 + 系统浏览器 Web UI，
要求任务身份、证据留存、跨模型续跑、数据出机控制与开源准备。M0 需要先选一套
可替换、可验证、不过度膨胀的技术基线。

## 决策

1. **Python 核心**：`requires-python = ">=3.11"`；本机使用 Anaconda base（3.13.18）
   创建项目级 `.venv`，不使用 uv。每个适配器保留独立解释器与 venv；
   涉及 32 位 COM 的适配器单独建 32 位环境。
2. **后台**：FastAPI + uvicorn，只绑定 `127.0.0.1`；前端资源由同一进程托管。
3. **持久化**：SQLite（WAL）只做索引；每个任务一份 append-only JSONL 事件日志；
   产物按 SHA-256 内容寻址存文件。恢复以事件日志与产物为准，不以数据库为准。
4. **事件协议**：M0 用 SSE 单向推送；写操作走普通 HTTP。暂不引入 WebSocket。
5. **前端**：M0 使用原生 HTML/JS 占位页；M1 迁移到 Vite + React + TypeScript，
   构建产物由后台托管。占位页是明确的技术债，不是最终形态。
6. **启动器**：后续用 PyInstaller 或 Nuitka 做薄 `.exe`，只负责拉起后台、
   探测健康、打开系统浏览器；业务不进入启动器。
7. **桌面壳**：首版不引入 Electron；只有出现专用窗口、托盘或全局快捷键需求时再评估。

## 备选与取舍

| 选择 | 结论 | 理由 |
|---|---|---|
| uv 管理环境 | 不采用 | 用户明确不喜欢；Anaconda 已可用 |
| 纯 SQLite 存全部事件 | 不采用 | 日志可读性、追加写与独立取证不如 JSONL；数据库损坏时风险集中 |
| Node/TypeScript 后台 | 不采用 | 工业软件、COM、MATLAB、Python 生态与现有 Bifrost 复用都在 Python |
| Electron 首版 | 不采用 | 体积与更新成本高；系统浏览器已满足 M0 |
| WebSocket 首版 | 不采用 | M0 只需要服务器到 UI 的单向事件流 |

## 后果

- 正面：依赖少、启动快、事件可读、产物可独立校验；Python 与未来适配器一致。
- 负面：M0 UI 是占位实现，M1 需要重写；SSE 的重连语义需要后续补 `Last-Event-ID`；
  单进程事件写入限制多进程扩展。
- 迁移条件：若日志规模或多进程写入成为瓶颈，另立 TDR 评估数据库事件表或消息总线。

## 证据

- `.\.venv\Scripts\python.exe -m pytest` → 29 passed（2026-11-29 复检；新增 MIME 回归测试）。
- `.\.venv\Scripts\ruff.exe check .` → All checks passed。
- `.\.venv\Scripts\python.exe -m mypy` → no issues found in 8 source files。
- 真实进程冒烟与重启恢复结果见 [STATUS.md](../STATUS.md) 第 2 节。
