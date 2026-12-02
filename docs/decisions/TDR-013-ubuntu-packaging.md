# TDR-013 Ubuntu 26.04 分发构建

- 状态：Accepted（2026-12-02 用户整体验收：反馈“Ubuntu测试非常良好”）
- 验收边界：用户未逐项提供安装命令、桌面截图或 Secret Service 结果，代理未复跑
  原生验收；WSL 证据仍只作构建/冒烟证据，不升级为原生逐项证据。
- 日期：2026-12-02
- 决策人：用户（产品负责人，指定 Ubuntu 26.04、本机双系统）；实现：Qoder
- 关联：T-013；复用 T-001 启动器、T-008 冻结态进程模型与 TDR-003 凭证边界

## 1. 问题

Harness 目前只有 Windows one-file 启动器。用户的本机是 Windows 11 与
Ubuntu 26.04 双系统，需要在 Ubuntu 上获得可分发、可双击启动、可停止的
Harness，而不是要求用户先激活 Python 虚拟环境再运行源码。Windows 的
PyInstaller 产物不能跨平台运行，PyInstaller 也不支持从 Windows 交叉编译
Linux 可执行文件，因此构建必须在 Ubuntu 26.04 上完成。

## 2. 决定

### 2.1 目标平台

- 只承诺 **Ubuntu 26.04 LTS x86_64**（本机实测 WSL 为 26.04.1 LTS，
  Python 3.14.4）。产物与打包元数据按 `amd64` 生成。
- 不承诺 Ubuntu 24.04 及更早版本、其他发行版、ARM64 或 musl 环境；
  这些组合未构建、未运行，不得据本 TDR 宣称支持。
- 仍然只监听 `127.0.0.1`，端口优先 `4276–4279`；Linux 包不改变回环与会话边界。

### 2.2 构建方式

- 使用 **PyInstaller one-file** 构建 `dist/Harness`，由
  `packaging/linux/Harness.spec` 描述，`packaging/linux/build.sh` 执行。
- 入口 `packaging/linux/entry.py` → `harness.desktop.main`；冻结态仍以
  `sys.executable --backend` 复用同一可执行文件启动后台，源码态使用
  `-m harness`。后台派生时设置 `PYINSTALLER_RESET_ENVIRONMENT=1`，让后台
  独立解压，父启动器退出后不丢失静态资源。
- 静态 Web 资产随包打入；`keyring`、`secretstorage`、`jeepney` 的模块与
  元数据一并收集，确保冻结后能选择 Linux Secret Service 后端。
- 构建脚本先创建/复用 Linux 虚拟环境，安装项目与 `packaging` 可选依赖，
  再运行 PyInstaller。系统缺少 `python3-venv` 时，脚本回退到
  `venv --without-pip` 并从 `bootstrap.pypa.io` 引导 pip；构建仍需要网络。
- 构建必须在 Linux 上执行；Windows 只能审阅源码与文档，不能替代构建。

### 2.3 分发形态

- 生成 Debian 包 **`harness-workbench_<version>_amd64.deb`**，安装布局：
  - `/opt/harness/Harness`：one-file 可执行文件；
  - `/usr/bin/harness`：指向该文件的符号链接，支持 `harness --stop`；
  - `/usr/share/applications/harness.desktop`：应用菜单入口；
  - `/usr/share/icons/hicolor/scalable/apps/harness.svg`：图标；
  - `/usr/share/doc/harness-workbench/README`：启动、停止、数据目录与卸载说明。
- 包不安装 systemd 服务、不注册开机自启、不创建托盘、不修改系统策略；
  运行数据仍在用户目录 `~/.harness`，卸载包不删除该目录。
- 安装：`sudo apt install ./harness-workbench_<version>_amd64.deb`；
  卸载：`sudo apt remove harness-workbench`。
- 包未签名、无 APT 仓库、无自动更新；这些不在 v0 范围。

### 2.4 启动、提示与停止

- `.desktop` 入口执行 `/opt/harness/Harness`，由启动器启动后台并打开系统
  浏览器；不新开终端窗口。
- 复用健康后台时，若系统有 `zenity`，用 `zenity --info` 显示“Harness 已在
  运行”和基础 URL；没有 `zenity` 时保留控制台输出。Linux 适配仍隔离在
  `src/harness/notify.py`，核心不直接依赖桌面工具。
- 停止沿用 T-008：工作台顶栏“停止后台”经会话鉴权的
  `POST /api/shutdown` 优雅退出；`harness --stop` 读取 `runtime.json`、
  校验 PID 与 health 后请求停止，不强制杀 PID。停止后端口释放。
- 鼠标/键盘/GUI 自动化纪律不变；Linux 桌面点击与浏览器打开由用户手工验收。

### 2.5 凭证与数据边界

- Linux 凭证使用 **Secret Service**（通常由已解锁的 gnome-keyring 提供），
  继续只把 provider/profile、掩码与指纹写入 SQLite；密钥不落盘到仓库、
  SQLite、事件、审计或日志。
- Secret Service 缺失或锁定时 fail closed：凭证 API 返回不可用，不写明文。
- WSL 通常没有桌面 Secret Service；WSL 中的凭证路径不能作为原生验收，
  必须标注“未验证”，由用户在 Ubuntu 26.04 桌面复核。

### 2.6 构建与验收环境

- 允许在 **WSL Ubuntu 26.04.1** 中执行构建、生成 `.deb` 与运行
  `packaging/linux/verify.sh` 无头冒烟；WSL 证据必须标注环境。
- WSL 不能替代原生双系统验收：桌面菜单、系统浏览器打开、zenity 弹窗、
  Secret Service、真实模型调用仍需在原生 Ubuntu 26.04 上由用户完成。
- 原生验收前，`docs/STATUS.md` 只记录 WSL 构建/冒烟结果与未验证项。

## 3. 备选方案

1. **AppImage**：单文件、无需 root，但需要额外运行时与桌面集成，当前未验证；
   `.deb` 已能满足本机双系统，拒绝。
2. **Snap / Flatpak**：需要商店/运行时与额外权限模型，超出个人本机 v0 范围，
   拒绝。
3. **只发 one-file 二进制、不做 `.deb`**：可行但缺少应用菜单、图标与卸载
   路径；`.deb` 成本低且可审计，选择同时产出二者。
4. **在 Windows 交叉编译**：PyInstaller 不支持，且会掩盖 Linux 运行时差异，
   拒绝。
5. **在 Ubuntu 24.04 构建以兼容更老系统**：用户明确目标 26.04；跨版本 glibc
   兼容未验证，拒绝作出未经验证的兼容承诺。

## 4. 后果

- 产物绑定 Ubuntu 26.04 x86_64 的 glibc 与 Python 运行时；换发行版/架构必须
  重新构建与验收。
- one-file 首次启动会解压到临时目录，启动略慢；后台运行期间保留自己的
  `_MEI*` 目录，正常停止后清理。
- `.deb` 未签名，安装时 apt 可能提示本地包；这是当前接受的限制。
- `zenity` 是可选依赖；缺失时复用提示退回控制台，双击场景可能看不到提示，
  但不影响后台复用。
- Secret Service 未解锁时凭证功能不可用；这是 fail closed 的预期结果，不是
  静默回退。
- WSL 构建成功不等于原生桌面验收通过；文档与状态必须区分两类证据。
- 正式名称与许可证仍未确定；包元数据暂用 `harness-workbench` 与 TBD 许可证，
  开源前需用户决定。

## 5. 验收

1. 在 Ubuntu 26.04 x86_64 执行 `bash packaging/linux/build.sh`，成功产出
   `dist/Harness` 与 `dist/harness-workbench_<version>_amd64.deb`。
2. `bash packaging/linux/verify.sh dist/Harness` 通过：临时 home、临时端口，
   health/根页面/静态 JS/CSS/bootstrap 正常，未认证 `/api/runs` 401，
   `--stop` 后进程退出、`runtime.json` 删除、端口拒绝连接；不打印 bootstrap
   token。
3. `sudo apt install ./dist/harness-workbench_<version>_amd64.deb` 成功；
   应用菜单出现 Harness，图标正常；从菜单启动后系统浏览器打开工作台。
4. 再次从菜单启动复用同一后台并出现 zenity“Harness 已在运行”（安装 zenity
   时）；关闭弹窗后不影响后台。
5. 工作台“停止后台”与 `harness --stop` 均能优雅停止并释放端口。
6. 原生 Ubuntu 26.04 桌面复核 Secret Service 凭证保存/轮换/删除与 fail closed；
   WSL 结果只作辅助证据。
7. 全量 `pytest`、`ruff`、`mypy`、前端测试与构建通过；证据写入
   `docs/WORKBOARD.md` 3.12。
8. 2026-12-02 用户在本机双系统 Ubuntu 26.04 测试后整体验收通过；由于用户未
   提供逐项命令/截图，第 3–6 项的关键细节（`apt install`、桌面菜单、zenity、
   Secret Service）仍按“用户未逐项书面确认”记录，不伪造代理复验证据。
