# TDR-003：跨平台凭证存储

> **状态**：已接受（2026-11-29 用户确认方案 C）
> **日期**：2026-11-29
> **提案**：Qoder
> **决策者**：用户

## 背景

Harness 现在运行在 Windows 11，未来计划扩展到 Windows 桌面应用与 Ubuntu。
云模型 API key 必须在本机长期保存，但不能进入仓库、日志、事件、截图或前端存储。
原先建议的“Windows Credential Manager”只解决 Windows，会把核心耦合到单一 OS，
因此需要重新选择跨平台方案。

要求：

- Windows 与 Ubuntu 桌面都能用同一套产品逻辑；
- 不需要管理员权限；
- 密钥可新增、轮换、删除，界面只显示掩码与指纹；
- 凭证库不可用时显式失败，不得静默退回明文文件；
- 单元测试不依赖真实密钥；live 验收必须使用真实 OS 凭证库。

## 候选方案

| 方案 | 做法 | 优点 | 问题 |
|---|---|---|---|
| A. 明文配置 / `.env` | 把 key 写进文件 | 简单 | 易被提交、备份、截图泄露；拒绝 |
| B. 直接调用 Windows Credential Manager | `win32cred` / DPAPI | Windows 原生 | Ubuntu 不可用；核心耦合 Windows |
| C. OS 凭证库抽象（`keyring`） | Windows Credential Manager；Linux Secret Service（GNOME Keyring / KWallet） | 跨平台、无明文、无需自管主密钥 | Linux 依赖桌面会话与 `libsecret`；无头环境不可用 |
| D. 应用自管加密库 | 用户口令派生主密钥，加密本地 vault | 可离线、可移植 | 主密钥恢复与加密实现负担；口令丢失即不可恢复 |
| E. 环境变量 | 启动时注入 | 适合 CI | 不适合日常持久化；易泄漏到进程环境 |

## 决策（2026-11-29 用户批准）

用户表示“API key 提案完全同意”。据此确定：

1. 采用 **方案 C：OS 凭证库抽象（Python `keyring`）**。Windows 使用
   Credential Manager；Ubuntu 使用 Secret Service（GNOME Keyring / KWallet）。
2. 定义 `CredentialStore` 接口，核心业务不直接调用 Windows API。
3. 凭证 ID 采用 `harness:<provider>:<profile>`，例如 `harness:deepseek:default`。
   项目配置只保存 provider、profile、显示名与指纹，不保存密钥本身。
4. 密钥通过本机回环 UI 录入、轮换、删除；后端写入凭证库后只返回掩码（末四位）
   与 SHA-256 指纹前缀，任何 API 都不回传完整密钥。
5. 凭证库不可用时 **fail closed**：明确提示缺少的 OS 组件与修复方式，不自动写明文文件。
6. 允许 CI/自动化通过显式环境变量注入临时 key；该路径不持久化，并在事件中
   记录“ephemeral credential”，不记录值。
7. 日志、事件与错误信息只记录 provider、profile、指纹、操作与结果；异常文本需过滤。
8. 允许数据模型保存多个 profile；首版 UI 可先暴露 `default`，多 profile 管理随 T-009 实现。
9. 无头 Ubuntu 的口令加密 vault 暂不实现；未来确有需要时另立 TDR。
10. Ubuntu 支持以真实 Secret Service 后端验收为准；未验证前只写“未验证”。
11. 单元测试使用假后端；live 验收在 Windows 与 Ubuntu 上分别执行。

## 后果

- 正面：同一套代码覆盖 Windows 与 Ubuntu 桌面；密钥不落仓库；轮换与删除有明确入口。
- 负面：Ubuntu 需要已解锁的桌面钥匙环（`libsecret` / `gnome-keyring` 或 KWallet）；
  SSH/无头环境默认不可用。凭证库内容通常不随 Harness 数据目录备份，换机后需重新录入。
- 安全边界：同一 OS 用户下的进程仍可读取该用户的凭证；这不等于“防本机恶意软件”。
  产品只能保证不主动泄漏、不写入低安全位置。
- 运行方式：不要以管理员/root 运行 Harness，否则可能看到不同的凭证库作用域。

## 决策状态

方案 C 已获批准并已实现于 Windows；Ubuntu 仍属未验证。实施阶段的密钥录入由用户
在本机 UI 完成，密钥不进入聊天。

## 证据状态

- 2026-11-29：用户批准方案 C。
- 2026-11-29：加入 `keyring>=25.0,<26.0`（本机 25.7.0），实现
  `CredentialBackend` 协议、`KeyringBackend`、`CredentialStore`、SQLite 元数据表、
  `data/audit.jsonl` 审计、掩码与 SHA-256 指纹、凭证 API 与 Web UI 面板。
- Windows 11 实机（2026-11-29）：真实后端 `keyring.backends.Windows.WinVaultKeyring`；
  合成凭证 `harness:t009:live` 通过本机 UI 完成保存、轮换、删除；删除前
  `keyring.get_password` 与最新值一致，删除后为 None；审计记录
  create/rotate/delete；合成值未出现在审计、后台日志或 SQLite；422 校验错误不回显
  密钥。截图 `data/evidence/t009-credentials-verified.png`，记录
  `data/evidence/t009-live-2026-11-29.txt`（仓库忽略）。
- 安全边界：API 任何响应不返回完整密钥；SQLite 无密钥列；凭证库不可用时 503，
  不回退明文；同一 OS 用户下的其他进程仍可读取该用户凭证。
- 未实现/未验证：Ubuntu Secret Service 未运行；CI 临时环境变量 key 路径未实现，
  留待模型适配器任务；无凭证使用历史或轮换记录。因此 Ubuntu 能力只能写“未验证”。
