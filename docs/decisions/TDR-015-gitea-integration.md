# TDR-015 实验室 Gitea 集成：回环只读浏览到完整 Git 协作

- 状态：Accepted（2026-12-02；T-015A 只读连接与浏览、T-015B 克隆与本机工作区
  已由用户验收；T-015C 分支/提交/推送/PR 已实现并通过本机 UI 冒烟，2026-12-05
  完成真实远端 push 与 PR #2 创建，待用户验收）
- 日期：2026-12-02
- 决策人：用户（产品负责人；2026-12-02 选择“完整 Git 协作”与“我手动开隧道，
  Harness 检测”）；实现：Qoder
- 关联：T-015；复用 T-009 凭证存储、T-010 动作审批与 T-004 数据出机策略
- 输入：`F:\linux\Documents\gitea-test` 部署记录与成员手册（Gitea 28.4.0，
  仅 `127.0.0.1:13000`，HTTP，禁用 SSH，`main` 受保护）

## 1. 问题

实验室 Gitea 只监听服务器回环地址，成员必须自行建立 SSH 本地端口转发；
它没有公网入口、没有内置 SSH、也不允许匿名 API。Harness 需要一个不接管
隧道、不把令牌写入仓库、又能逐步完成克隆、分支、提交、推送与 PR 的协作面。
直接调用 `git` 或把 Gitea 令牌交给通用命令执行器都会扩大密钥暴露面，不能接受。

## 2. 决定

### 2.1 连接边界

- Gitea 基址固定为 **`http://127.0.0.1:13000`**。不提供可配置的远程地址，
  不访问局域网或公网地址，不跟随重定向。
- **隧道由用户手动建立和关闭**；Harness 只在请求失败时提示“先建立 SSH 本地
  转发”，不启动 SSH、不保存 SSH 密码/私钥、不管理 known_hosts。
- 服务端使用 HTTP 是实验室回环隧道的既有事实；Harness 不尝试 TLS 或证书例外。
- Gitea 的 branch protection、团队权限、PR 审批与合并规则是外部事实；Harness
  不绕过、不模拟审批，也不把“推送成功”等同于“已合并”。

### 2.2 凭证

- 访问令牌由用户在 Harness「凭证」面板输入，provider 固定为 `gitea`，默认
  profile 为 `lab`；存入现有操作系统凭证库
  （Windows Credential Manager / Ubuntu Secret Service），键名
  `harness:gitea:lab`。
- 只保存别名、掩码与指纹；令牌不得进入源码、配置样例、SQLite、JSONL 事件、
  审计日志、截图、前端存储、URL、argv 或 Git 配置文件。
- API 请求只把令牌放在 `Authorization` 头；前端永远收不到令牌，只能看到
  “已配置/未配置”和连接状态。
- 只读阶段建议单独创建 `read:repository`（必要时加 `read:user`）的最小权限
  令牌。写入阶段另建具备仓库写权限的令牌，并按实测收敛 scope；不使用
  `all` 作为长期方案。
- 操作系统凭证库不可用、令牌缺失或 Gitea 返回 401/403 时 fail closed，
  不自动回退到明文文件、命令行参数或匿名访问。

### 2.3 分阶段能力

**T-015A 连接与只读浏览（本次实现）**

- `GET /api/gitea/status`：检测凭证、隧道、版本、令牌身份；失败返回结构化状态，
  不抛未处理异常，不回传令牌。
- `GET /api/gitea/repos`：读取当前令牌可见仓库（最多 50 个，按更新时间排序）。
- `GET /api/gitea/repos/{owner}/{repo}`：读取仓库概要、分支、最近提交、开放 PR
  与开放 Issue；只发 GET。
- 前端在右侧“运行控制”新增 `Gitea` 标签：显示连接状态、仓库列表与只读详情；
  无令牌时引导到「凭证」面板。
- 只读阶段不克隆、不写本地文件、不改 Git 配置。

**T-015B 克隆与本机工作区（已实现，待用户 UI 验收）**

- 用户显式选择父目录与目标目录，Harness 执行 `git clone`，目标已存在则拒绝；
  成功后登记为 Harness 项目，记录仓库 full name、默认分支、远端 URL 与本地根。
- 只在 clone/fetch/pull 子进程环境中注入一次性 HTTP 认证头；不写入
  `.git/config`、不写全局凭证助手、不把令牌拼进 URL。
- 提供工作区状态（当前分支、ahead/behind、未提交变更）与显式 fetch/pull；
  pull 前必须检查未提交变更，失败不自动重置、不丢弃本地改动。
- 读到的代码只有在用户通过既有数据出机策略授权后才能进入模型上下文。

**T-015C 分支、提交、推送与 PR（已实现；2026-12-05 真实远端 push 与 PR #2 创建成功，待用户验收）**

- 新建分支只能从显式选择的基线创建；默认禁止直接在受保护 `main` 提交或推送。
- 提交前显示待提交文件与 diff 摘要；提交作者身份使用用户本机 Git 配置，
  Harness 不修改全局 Git 身份。
- 每次远程写操作（push、创建 PR）都需要单独确认，并在本地审计中记录
  action、仓库、分支、结果与时间；不自动 push、不自动重试。
- 创建 PR 后只展示编号与链接；不自动合并、不自动批准、不删除分支。
- 禁止 force push、禁止改写已推送历史、禁止绕过分支保护。

### 2.4 UI 与交互

- T-015A 使用右侧 Gitea 标签，保持现有三栏工作台不变。
- 进入 T-015B/C 后，diff、提交表单与 PR 预览改用独立的全宽“代码工作区”，
  不再塞进 360px 抽屉；T-015B 已按此实现，待用户视觉与交互复核。
- 所有连接失败都显示具体阶段：凭证缺失、隧道未连接、令牌被拒、仓库无权访问，
  不把不同失败混成“网络错误”。

### 2.5 审计与错误

- 只读 API 调用不写运行事件；状态和错误只返回给本机 UI。
- 写入阶段每次远程写操作写本地审计，字段至少包含：
  `gitea.push` / `gitea.pull_request`、仓库、分支、base、结果、时间；
  不记录令牌或完整请求头。
- Gitea 返回结构缺字段、非 JSON 或未知版本时显式报错并保留上游 HTTP 状态，
  不静默猜测字段；未知附加字段按前向兼容忽略，不作为能力依据。

## 3. 备选方案

1. **把 Gitea 地址做成任意 URL 配置**：方便其他实例，但会扩大 SSRF/误连范围，
   当前只有一台实验室实例，拒绝。
2. **把令牌交给通用 `run_command`**：任何获批命令都能读取环境变量，泄漏面过大，
   拒绝。
3. **依赖 Git Credential Manager 保存令牌**：可减少 Harness 的密钥路径，但无法
   保证跨平台一致，也无法让 API 浏览使用同一令牌；保留为未来可选，不作为默认。
4. **只做只读浏览**：不能满足用户选择的“完整 Git 协作”，只作为第一阶段。
5. **Harness 管理 SSH 隧道**：需要保存 SSH 凭据、处理 known_hosts 与进程生命周期，
   与用户明确选择冲突，拒绝。

## 4. 后果

- Gitea 不可达是常态（隧道未开），UI 必须把“未连接”当作正常状态而不是故障。
- 令牌 scope 需要按阶段拆分；只读令牌不能用于推送，写入令牌不应长期保留。
- 写入阶段需要新增 Git 子进程层、diff 展示、提交身份检查与逐次审批；不能复用
  通用动作的“一次批准后任意 argv”语义。
- 实验室 Gitea 的 HTTP、单实例、SQLite 与分支保护是外部约束；Harness 不承诺
  高可用、备份或服务端修复。
- 只读阶段不改变任务、事件、产物与数据出机语义；Gitea 仓库内容不会自动进入
  模型上下文。

## 5. 验收

1. 未保存令牌时，`/api/gitea/status` 返回 200 且 `configured=false`，不访问网络；
   UI 显示“未配置令牌”并引导到凭证面板。
2. 隧道未开时，状态返回 `reachable=false`，提示 13000 端口与 SSH 转发；
   令牌不出现在响应、日志或页面。
3. 用户保存 `gitea:lab` 令牌并打开隧道后，状态显示版本与登录名；仓库列表可加载；
   仓库详情显示分支、提交、开放 PR 与 Issue。
4. 只读阶段无任何写请求；后端测试覆盖无凭证、不可达、401/403、404、畸形响应、
   路径注入与令牌不回显。
5. 全量 `pytest`、`ruff check .`、`mypy`、前端 `npm run test` 与 `npm run build`
   通过。
6. T-015A 由用户用真实令牌与真实隧道验收后，才进入 T-015B；写入能力另需在
   一次性功能分支上取得用户当次授权，不以只读验收代替。

## 6. 实现记录（2026-12-02，T-015A）

- 新增 `src/harness/gitea.py`：固定回环基址、令牌从凭证库读取、只读状态/仓库/
  分支/提交/PR/Issue，`trust_env=False`、禁止重定向、错误分级；
  新增 `/api/gitea/status`、`/api/gitea/repos`、`/api/gitea/repos/{owner}/{repo}`。
- 新增前端 `GiteaPanel` 与「Gitea」标签；无令牌、隧道失败、令牌被拒、正常连接
  四种状态；仓库详情只读，不提供任何写入按钮。
- 测试：Python 新增 10 项 Gitea 测试；前端新增 4 项面板测试与 1 项 App 标签加载
  测试。全量结果与真实隧道/令牌验收记录见 `docs/WORKBOARD.md` 3.14。
- 本阶段没有克隆、分支、提交、推送、PR 创建或 SSH 隧道管理代码；这些仍按
  2.3 的 B/C 阶段执行。真实 Gitea 令牌与隧道验收完成前，不宣称端到端可用。

## 7. 实现记录（2026-12-02，T-015B）

- T-015A 验收：用户提供真实工作台截图，显示“已连接 · v28.4.0”、登录名
  `@vista777-nk` 与四个可见仓库；只读连接、令牌读取与手动隧道由用户实机确认。
- 新增 `src/harness/gitea_workspace.py`：仅在用户显式目标路径克隆；登记为
  Harness 项目；本机状态、变更列表、diffstat 与按需 diff；显式 fetch 与
  `pull --ff-only`。脏工作区、detached HEAD 与非快进 pull 一律拒绝，不自动
  stash/reset。
- 令牌仍只存 OS 凭证库。Git 子进程只在环境变量
  `GIT_CONFIG_COUNT/KEY_0/VALUE_0` 中携带 `http.extraHeader`，不进入 argv、
  URL、`.git/config`、响应或日志；system/global 配置、代理、重定向、凭证助手
  与 hooks 被禁用或清空，本地不安全配置在网络操作前拒绝。
- 新增会话保护 API：`GET /api/gitea/workspaces`、`POST /api/gitea/repos/{owner}/{repo}/clone`、
  `GET /api/gitea/workspaces/{project_id}`、`GET .../diff`、`POST .../fetch`、
  `POST .../pull`。
- 前端按 2.4 实现全宽“代码工作区”，包含摘要、显式 fetch、带确认的 pull、
  变更列表、diffstat、完整 diff 与错误/成功反馈；Gitea 面板增加本机工作区
  与克隆表单，克隆成功后自动进入代码工作区。
- 真实验证（2026-12-02）：克隆 `RZTL/pilot-sandbox` 成功，fetch 与干净工作区
  pull 成功；本地脏文件使 pull 返回 409；令牌不出现于 `.git/config`、argv、
  响应、SQLite、项目登记或后续 argv。Gitea 28.4.0 的 Git HTTP 接受
  `Authorization: token <PAT>`。18/18 检查通过。
- UI 冒烟（2026-12-02，headless Edge CDP）：从 Gitea 标签选择仓库、填写唯一
  项目名与绝对目标路径并克隆，成功后进入全宽代码工作区；1440/390 视口无横向
  溢出。冒烟发现克隆成功提示误用红色错误横幅，已新增成功样式与 `role=status`，
  并补 1 项 App 测试。三份分发包已按最终源码重建并完成包内冒烟。
- 详情超时修复（2026-12-02）：`RZTL/RZTL` 的 `/commits` 默认携带 diff 统计、
  验证与文件明细，响应约 965 KB、耗时约 9 秒，超过原 6 秒统一超时；原实现把
  读超时归入“隧道不可达”，造成绿色连接与红色隧道提示并存。现在提交请求显式
  使用 `stat=false&verification=false&files=false`（约 12 KB、0.15 秒），连接与
  读取超时分开（3 秒 / 10 秒），读超时返回 504 / `gitea_timeout` 并说明隧道
  可达但响应过慢；前端错误带仓库名。真实详情复测约 0.54 秒。
- 仍未实现：分支创建、提交、推送、PR 创建/审批/合并；这些属于 T-015C，需用户
  当次授权并只使用一次性功能分支。（当时状态；T-015C 后来实现，见 §8。）

## 8. 实现记录（2026-12-02，T-015C）

- T-015A/T-015B 验收：用户 2026-12-02 确认 T-015B 与详情超时修复通过，并批准
  进入 T-015C。TDR-015 转 `Accepted`；T-015C 的真实远端写入仍需逐次确认。
- 提交：T-015C 实现、分发包重建与测试基线更新已由用户 2026-12-02 手工提交为
  `c1dd6b8`；当次未执行真实远端 push/PR，后由 2026-12-05 补验完成。
- 后端扩展 `src/harness/gitea.py`：新增仓库概要、分支列表/单分支、创建 PR
  的最小写接口；仅 `POST /api/v1/repos/{owner}/{repo}/pulls`，不实现合并、
  批准或删除分支。409/422 映射为 `gitea_request_rejected`，401/403/404 保持
  既有分级；所有字段与路径继续校验。
- 后端新增 `src/harness/gitea_workspace.py` 写操作：
  - `write-context` 汇总当前/默认/受保护分支、本地/远端分支、身份与 ahead/behind；
  - 创建分支只允许从显式本地基线、干净工作区、非 detached HEAD，且名称经
    `git check-ref-format --branch`；
  - 提交前再次检查分支保护与默认分支；只提交用户勾选且在变更列表中的路径，
    拒绝 ignored/unmerged、未知路径与预暂存索引；作者身份从用户本机 Git 配置
    读取并通过 `GIT_AUTHOR_*`/`GIT_COMMITTER_*` 注入，不修改全局身份；
  - push 必须 `confirm=true`，只推送当前分支，`--porcelain --no-tags`，不使用
    force、不推标签；推送前审计 `gitea.push` attempt，结束后记录 ok/failed；
    审计写失败则取消远程写；
  - PR 必须 `confirm=true`，head 必须已存在于远端、base 必须存在于远端且不同于
    head；标题/描述有长度与控制字符校验；创建前审计 `gitea.pull_request`；
    成功后只返回编号、标题与链接，不自动合并、批准或删除分支。
- 新增会话保护 API：`GET .../write-context`、`POST .../branches`（201）、
  `POST .../commit`、`POST .../push`、`POST .../pull-requests`（201）；错误统一
  经 `GiteaError` 映射，不返回令牌。
- 前端 `CodeWorkspace`：写操作上下文、创建功能分支、逐文件勾选提交、推送确认、
  PR 表单与成功链接；受保护分支、身份缺失、未推送分支分别禁用对应按钮并显示
  原因；所有远程写继续使用 `window.confirm`。
- 测试（2026-12-02）：Python **176 passed**（T-015C 新增 12 项，覆盖会话、
  write-context、分支基线/脏工作区、提交保护与身份、预暂存索引、push 确认与
  审计、拒绝不泄漏令牌、PR 需先推送与只创建 PR）；前端 **51 passed / 10 文件**
  （代码工作区增至 11 项）；Ruff 全绿；mypy 23 源文件；`npm run build`
  **49 modules**（JS 310.05 kB / gzip 93.37；CSS 35.82 kB / gzip 6.94；
  `index-vNhdSs0u.js` / `index-kNO_3O6R.css`）。
- UI 冒烟（headless Edge CDP，临时 home `build/ui-smoke-t015c/home`，真实回环
  Gitea 与真实身份）：初始 `main` 显示受保护且提交/推送禁用；创建
  `feature/ui-smoke-1796224633402` 后显示可写；写入临时未跟踪文件并提交成功
  （`06e75a1`），无 inline error/warning；推送按钮可用、PR 因未推送而禁用；
  1440/390 视口无横向溢出。**未点击 push 或创建 PR**，未向远端写入。截图
  `build/ui-smoke-t015c/shots/`（仓库忽略）。
- 真实远端写（2026-12-05，打包 exe、临时 home `build/live-t015c-20261205/home`、
  真实手动隧道、Qoder 应用内浏览器）：首次推送因 `gitea:lab` PAT 缺少写作用域
  被 Gitea 403 拒绝，隔离 dry-run 复现 `remote: Forbidden`；账号级
  `admin/push/pull=true`、仓库非镜像/归档、仅 `main` 受保护。用户更新令牌后
  重试成功：`feature/t015c-live-20261205`（提交 `42aee23`）推送返回
  `[new branch]`，远端提交 `42aee2312d0164d4d147bebb9a8eff6b2f2ba232`；随后
  创建 PR #2（open，base `main`，head 同分支，`mergeable=true`）。未合并、
  批准或删除分支；审计无令牌。证据 `build/t015c-push-success.png`、
  `build/t015c-pr-success.png`、`build/t015c-live-verify.log`。首次 403 被 UI
  误报“无法连接”的 `_failure` 匹配顺序缺陷待修。
- 分发包（2026-12-02，文档收口后按当前 T-015C 源码再次重建）：Windows
  `dist/Harness.exe`（21,615,591 字节，SHA-256 `8e3dc366…`）、Linux one-file
  `Harness-linux-x86_64`（23,828,152 字节，SHA-256 `1ff92c66…`）与 `.deb`
  （23,488,612 字节，SHA-256 `1857e95b…`）；one-file 与 `.deb` 内二进制哈希一致。
  Windows 与 Linux one-file 均复验新静态资源、显式 `/api/health`（Windows）、
  Gitea 401/bootstrap 与 `--stop`；未在原生 Ubuntu 桌面复验。
- 未验证：受保护分支拒绝的真实远端行为；Gitea 端 PR 字段与审批规则；原生
  Ubuntu 包内写操作；T-015C 新包未在原生 Ubuntu 桌面复验；最小权限令牌与轮换
  流程。
