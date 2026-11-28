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

### Changed

- 默认端口选定 4276（HARN 九宫格映射），候选 4276–4279，全部占用时回退到系统分配；
  实际端口与启动令牌写入 `runtime.json`。
- 任务排序改为 SQLite `rowid`，避免同一秒创建时排序不确定。

### Fixed

- 固定 `.js/.mjs/.css/.json/.svg` 的 MIME 类型，修复 Windows 注册表将 `.js` 报为
  `text/plain`、导致 ES module 被浏览器拒绝、UI 无法加载的问题；新增对应测试。
- 浏览器实测确认任务详情、事件回放与 SSE 实时追加均正常（截图
  `data/evidence/m0-ui-verified.png`）。

### Known issues

- 强制终止后台会留下过期 `runtime.json`；启动器必须校验 PID 与 `/api/health`。
- SSE 未处理 `Last-Event-ID`，客户端按 seq 去重。
- Web UI 为原生 HTML/JS 占位实现，M1 迁移到 React + TypeScript。
- 正式名称与许可证未定。
