# TDR-008 Windows 启动器打包

- 状态：Accepted（2026-12-02 用户验收通过，`281a003`）
- 日期：2026-12-02
- 决策人：用户（产品负责人）；实现：Qoder
- 关联：T-008；复用 T-001 启动器逻辑

## 1. 问题

源码方式需要用户先激活 `.venv` 再运行 `python -m harness`，不满足“双击启动”。
需要一个 Windows 可执行文件：双击后启动本机后台（`127.0.0.1`）、打开系统浏览器；
再次双击应复用已运行的后台，而不是重复启动。后台必须仍然只监听回环地址，
不引入安装器、服务、托盘或自动更新。构建产物不得进入仓库。

## 2. 决定

### 2.1 构建方式

- 使用 **PyInstaller one-file** 构建 `dist\Harness.exe`，由
  `packaging/windows/Harness.spec` 描述，`packaging/windows/build.ps1` 执行；
  `pyinstaller` 作为可选依赖 `packaging` 固定在 `>=6.16,<7`。
- 入口为 `packaging/windows/entry.py` → `harness.desktop.main`。
- `console=True`：保留标准输出便于诊断；双击时控制台窗口在启动器退出后关闭。
- 静态 Web 资产以 `datas=[(src/harness/web, "harness/web")]` 打入包内；
  `keyring` 的包元数据一并打入，避免运行时读取发行版信息失败。
- Anaconda 基础环境把 OpenSSL、SQLite、FFI、压缩库等 DLL 放在
  `Library/bin`。spec 显式收集必需 DLL 到包根目录，否则冻结后导入
  `_ssl` 等模块会报 `DLL load failed`。
- `dist/`、`build/` 与运行数据目录由 `.gitignore` 忽略；仓库只保留 spec、
  入口与构建脚本。

### 2.2 冻结态进程模型

- 冻结后的启动器无法再用 `sys.executable -m harness` 启动后台，因此复用
  `sys.executable` 并追加内部开关 `--backend`；`harness.desktop.main` 把
  `--backend` 分派到后台入口，其余参数分派到启动器。源码方式仍使用
  `-m harness`，两种方式共享同一启动逻辑。
- 后台以 `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW` 脱离启动器，
  标准输出与错误重定向到 `logs/backend.log`；启动器等待 `runtime.json`
  就绪后打开系统浏览器并退出。
- one-file 启动器会把自身解压到 `%TEMP%\_MEI*`。子进程若继承父进程的
  PyInstaller 环境，会复用同一解压目录；父进程退出时清理该目录，
  后台随即丢失 `harness/web`，根路径返回 500。因此冻结态在子进程环境中
  设置 `PYINSTALLER_RESET_ENVIRONMENT=1`（PyInstaller ≥ 6.13 官方机制），
  让后台解压独立副本，生命周期互不影响。
- 启动器成功打开浏览器时只打印基础 URL，不回显带 bootstrap token 的完整地址。

### 2.3 重复启动提示

- 双击运行时控制台会立即关闭，仅靠标准输出无法让用户看到“已在运行”的结果，
  因此复用健康后台时改为显示 Windows 模态对话框：
  标题“Harness 已在运行”，正文包含后台基础 URL 与浏览器打开结果。
- 对话框通过 `MessageBoxW`（`MB_ICONINFORMATION | MB_SETFOREGROUND`）显示，
  隔离在 `src/harness/notify.py`；核心与启动器不直接依赖 Win32。非 Windows
  平台返回 `False`，保留控制台输出；`windll` 可注入以便单测。
- 仅当复用**健康**后台、且未指定 `--no-browser` 时弹窗；首次启动、清理过期
  runtime 后重启、`--no-browser` 均不弹窗。
- 启动器在打开浏览器和弹窗前释放 `launcher.lock`，避免用户未关闭模态框时
  阻塞后续启动；弹窗只阻塞当前启动器进程，不阻塞后台。
- 弹窗只显示基础 URL，不显示 bootstrap token；不读取凭证，不扩大数据边界。

### 2.4 停止后台

- 用户用完必须能停止后台、释放端口，不能要求长期挂在 `4276` 或被动作业
  管理器结束。新增 `POST /api/shutdown`，与现有受保护 API 一样要求会话
  cookie；浏览器 POST 继续受 Origin 校验，不新增监听地址。
- 路由不直接终止进程：它通过 `BackgroundTasks` 在响应发送后调用
  `uvicorn.Server.should_exit = True`，并设置 `timeout_graceful_shutdown=5`。
  lifespan 关闭阶段终止本进程启动的直接子动作、把 `requesting/running` 的
  Agent 循环标为 `interrupted`，最后清理 `runtime.json`，端口随之释放。
- 工作台顶栏提供“停止后台”按钮，点击后二次确认，明确告知正在运行的动作会被
  终止并标记为中断、未完成的 Agent 循环会中断；成功后关闭 SSE、停止健康轮询，
  显示“Harness 已停止”，可关闭页面，下次双击 `.exe` 重新启动。
- 启动器新增 `--stop`：读取并校验 `runtime.json`，确认 PID 与 `/api/health`
  一致后，用运行时文件中的 Bearer 令牌请求停止，等待 PID 退出并清理清单。
  清单损坏、或 PID 存活但健康检查失败时拒绝处理并显式报错；**不按 PID 强制
  结束进程**，避免误杀其他程序。令牌不打印、不落盘到仓库。
- 该入口只保证优雅停止；后台若已无响应或挂起，`--stop` 会报告超时而不强杀，
  用户仍可用任务管理器处理。停止不是“取消并保留现场”：活动动作会被终止并
  标记中断，未完成循环不可自动恢复。

### 2.5 范围外

- 不做安装器、代码签名、自动更新、托盘、开机自启与 Windows 服务。
- 不改变后台绑定：仍只监听 `127.0.0.1`，端口优先 `4276–4279`。
- Ubuntu 打包与运行未验证；不得据本 TDR 宣称跨平台桌面能力。

## 3. 备选方案

1. **one-directory（`COLLECT`）**：`_MEIPASS` 稳定、无解压清理问题，但交付物是
   整个目录而不是单个 `.exe`，用户双击路径更脆弱；one-file 在设置
   `PYINSTALLER_RESET_ENVIRONMENT` 后已满足需求，拒绝。
2. **独立后台可执行文件**（两个 exe）：能彻底分离生命周期，但打包两份 Python
   运行时、体积与维护成本更高；v0 不需要，拒绝。
3. **Nuitka / 其他打包器**：同样能满足，但当前只验证了 PyInstaller；不为换工具
   增加未验证面，拒绝。
4. **安装器或 Windows 服务**：超出“双击本机运行”的范围，且服务化会扩大权限与
   自启边界，拒绝。
5. **`console=False`**：双击无控制台闪现，但启动失败时用户看不到任何诊断，
   与“失败必须可见”冲突，拒绝。

## 4. 后果

- 用户获得单文件 `dist\Harness.exe`；首次启动会解压到临时目录，有一定延迟。
- 后台在运行期间占用一个 `_MEI*` 临时目录；正常退出后由 PyInstaller 清理。
- 可执行文件未签名，首次运行可能触发 SmartScreen 提示；这是当前接受的限制。
- Anaconda 环境的 DLL 清单是显式白名单；更换 Python 发行版或升级依赖后必须
  重新构建并实测，缺失 DLL 会在启动或首个请求时显式失败。
- 控制台窗口在双击启动期间短暂出现；日志仍写入运行目录的 `backend.log`。
- 重复双击已有后台时会出现模态对话框，需用户点击“确定”关闭；这是让复用结果
  可见的当前方案，尚未提供托盘。
- 停止后台是优雅退出：响应先返回，再置 `should_exit`；活动动作会被终止并标记
  中断，未完成循环不可自动恢复。后台挂起时 `--stop` 只报超时，不强杀进程。
- 弹窗外观、重复双击、停止按钮的物理点击与 `--stop` 仍需用户实机验收；
  单元测试只证明调用了正确的 API 与流程，不能替代可见结果。
- 打包版的 keyring 元数据与依赖已打入，后台可启动；但打包版的凭证保存/读取与
  真实模型调用尚未实测，不能据构建成功宣称这些路径已验证。
- 仍然只支持 Windows 11 本机；Ubuntu 打包与 Linux 桌面入口未验证。

## 5. 验收

1. `packaging\windows\build.ps1`（或等价的 `pyinstaller` 命令）成功产出
   `dist\Harness.exe`。
2. 运行 `.exe` 启动本机后台：`/api/health` 200，`/` 200，静态 JS/CSS 200，
   应用内浏览器可渲染工作台。
3. bootstrap URL 设置会话 cookie 后，受保护 API 可访问。
4. 再次运行 `.exe` 复用同一后台 PID，不产生第二个后台；无 `--no-browser` 时
   出现“Harness 已在运行”对话框。
5. 工作台顶栏“停止后台”经二次确认后返回成功，页面显示“Harness 已停止”；
   后台进程退出、`runtime.json` 删除、端口无 LISTENING，可再次双击启动。
6. 运行 `Harness.exe --stop` 退出码 0，进程退出、端口释放；清单损坏或健康
   失败时不强杀，并给出明确错误。
7. 强制终止后台后再次运行 `.exe`：识别过期 `runtime.json`、清理并启动新后台。
8. 不带 `--no-browser` 运行时启动器报告已在系统浏览器打开；双击行为、重复启动
   对话框外观与“确定”关闭由用户复核。`--no-browser` 不弹窗。
9. 全量 `pytest`、`ruff`、`mypy`、前端测试与构建通过；证据写入
   `docs/WORKBOARD.md`。
