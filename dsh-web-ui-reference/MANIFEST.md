# 包清单与导读

共 **106** 个包 / **2922** 个文件 / 约 **14.6 MB** 源码文本（已剔除 node_modules、source map 与大体积二进制）。

> 路径与 DSH monorepo 原始布局一致（取自各包 `package.json` 的 `repository.directory`），可直接对照上游仓库。

## 核心包速查（先读这些）

| 路径 | 一句话 | 文件 |
|---|---|---|
| `packages/client/web` | 浏览器启动内核：引导页、种子模块表、注入表执行、挂载交接 | 17 |
| `packages/client/modules` | 客户端模块系统：lazy CJS 表、boot manifest 图、bundle 加载与缓存 | 20 |
| `packages/client/ui-renderer` | React 渲染器：插槽宿主、createRoot 挂载、标准源绑定 | 20 |
| `packages/client/ui-slots` | 插槽注册表（全前端最核心抽象，1748 行）：契约合并、register、四种 kind | 6 |
| `packages/client/store` | 极薄状态契约：observable snapshot（getSnapshot + subscribe） | 5 |
| `packages/client/ui-primitives` | 设计系统组件库：Button/Modal/Menu/CodeCard/DiffBlock 等约 55 个 | 161 |
| `packages/client/ui-theme` | 设计 token（--dsw-static-*）、字体、滚动条、焦点环、shiki 主题 | 41 |
| `packages/client/ui-layout` | 三栏外壳：Grid 列解算、拖拽手柄、抽屉、主题投影 | 22 |
| `packages/client/ui-dockkit` | 停靠面板引擎：pane tree、geometry、spring、planner | 28 |
| `packages/client/ui-conversation` | 会话节点模型：NodeKey、分组投影、turn 结构 | 107 |
| `packages/client/ui-chat` | 聊天视图：ChatView、滚动跟随三层、回合导航、待提交输入 | 137 |
| `packages/client/ui-tool` | 工具调用卡片：按工具名分发渲染器 | 63 |
| `packages/client/ui-sidebar` | 左栏容器与折叠/抽屉表现 | 23 |
| `packages/client/ui-sidebar-files` | 文件树、文件操作、图标与类型映射 | 33 |
| `packages/client/ui-settings` | 设置页外壳与分区路由 | 21 |
| `packages/client/connection` | 浏览器与 host 的传输层（事件流/RPC 通道） | 29 |
| `packages/api/session-controller` | 会话 RPC 与事件流；client/contract 即协议类型定义 | 51 |
| `packages/host/webserver` | node:http 路由、gzip、结构化 index 注入、fallback | 13 |
| `packages/host/frontend-static` | 前端 dist 静态托管（唯一 serve 文件的地方） | 12 |
| `packages/bundle/web-app` | dsh web 胶水：解析 dist、打印带 token 的 URL、拉起浏览器 | 22 |
| `packages/extensions/cordis-client-runner` | 动态插件运行器：闭包求值 + guard 白名单 + loader entry | 21 |
| `apps/web` | 前端入口 main.ts 与 vite/tsconfig 构建配置 | 11 |
| `apps/cli` | dsh 命令行（dsh web 即 --profile web） | 13 |

## 入口与构建（3 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| ★ `dsh` | `apps/cli` | 13 | dsh CLI: profile launch, plugin management, and configuration inspection |
| ★ `dsh-web-frontend` | `apps/web` | 11 | Web application entry: vite build over the @deepseek-ai/dsh-client-web shell library（另含 GitHub 构建配置） |
| ★ `dsh-web-app` | `packages/bundle/web-app` | 22 | The dsh browser-surface bundle: the web patch layer over dsh-base plus the runtime glue plugin (frontend dist serving… |

## 浏览器内核（10 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| ★ `dsh-client-connection` | `packages/client/connection` | 29 | Authenticated RPC transport and generation lifecycle |
| `dsh-client-file-upload` | `packages/client/file-upload` | 18 | Agent-scoped browser file upload, streaming intake, and staged receipt service |
| `dsh-client-hmr` | `packages/client/hmr` | 14 | Web client graph synchronization and rebuilt-bundle reload transport |
| `dsh-client-locale` | `packages/client/locale` | 29 | Locale plugin: Host-backed preference, extensible language catalog, browser fallback, and typed built-in dictionaries |
| ★ `dsh-client-modules` | `packages/client/modules` | 20 | Client module system, dual-face: node half composes the __DSH_BOOT__ entry graph (incremental dsh.client scan, bundle… |
| `dsh-client-product-analytics` | `packages/client/product-analytics` | 16 | Desktop product event collection and authenticated Host reporting |
| `dsh-client-resources` | `packages/client/resources` | 15 | Unified client resource model: protocol-registered providers turn URL addresses into live values, consumed through th… |
| `dsh-client-shortcuts` | `packages/client/shortcuts` | 24 | Application keyboard command registry and physical-key routing |
| ★ `dsh-client-store` | `packages/client/store` | 5 | React-free observable and snapshot-store contracts with the shared Zustand/Immer engine |
| ★ `dsh-client-web` | `packages/client/web` | 17 | Web boot kernel: static module table, Cordis loader, framework-free boot page, and UI-renderer handoff |

## 外壳·布局·设计系统（16 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-client-ui-brand-official` | `packages/client/ui-brand-official` | 20 | Official DeepSeek Harness brand artwork and click-triggered home background |
| `dsh-client-ui-context-menu` | `packages/client/ui-context-menu` | 22 | Typed, plugin-extensible context menus with captured targets and shared Web presentation |
| `dsh-client-ui-entry-customization` | `packages/client/ui-entry-customization` | 17 | Customize plugin entries in the left sidebar, conversation views, and right sidebar, and quickly create new plugins. |
| `dsh-client-ui-file-actions` | `packages/client/ui-file-actions` | 17 | Original-file saving and image clipboard actions for Web and Desktop |
| `dsh-client-ui-file-drag` | `packages/client/ui-file-drag` | 16 | Application-owned file drag transfers and localized failure feedback |
| ★ `dsh-client-ui-layout` | `packages/client/ui-layout` | 22 | Shell plugin: three-column AppFrame with drag handles, ctx.layout viewing-state service (navigation + panels) |
| `dsh-client-ui-open-in-app` | `packages/client/ui-open-in-app` | 29 | Session application submenus and native opening controls for directories and previewed files |
| ★ `dsh-client-ui-primitives` | `packages/client/ui-primitives` | 161 | Pure React atoms for the dsh web UI: controls, icons, markdown, and JSON inspectors (zero cordis) |
| ★ `dsh-client-ui-sidebar` | `packages/client/ui-sidebar` | 23 | Sidebar plugin: session multi-level tree, search, grouping, state dots |
| `dsh-client-ui-sidebar-browser` | `packages/client/ui-sidebar-browser` | 35 | Sandboxed Web browser tabs for the right Sidebar |
| `dsh-client-ui-sidebar-documentpreview` | `packages/client/ui-sidebar-documentpreview` | 105 | Extensible Sidebar previews for Office documents, spreadsheets, Markdown, code, images, PDF, HTML, and plain text |
| ★ `dsh-client-ui-sidebar-files` | `packages/client/ui-sidebar-files` | 33 | The workspace files page and one workspace directory tree per pane beside docked and floating file previews, listed l… |
| `dsh-client-ui-sidebar-right` | `packages/client/ui-sidebar-right` | 44 | Right Sidebar: the docking surface's session-bound state, its panel and header expand control, and the navigation ser… |
| `dsh-client-ui-sidebar-terminal` | `packages/client/ui-sidebar-terminal` | 30 | Interactive shell tabs for the right Sidebar |
| ★ `dsh-client-ui-theme` | `packages/client/ui-theme` | 41 | Theme plugin: Host bootstrap for the pre-plugin palette; ThemeRuntime for light/dark/system state and icon replacemen… |
| `dsh-client-ui-workspace` | `packages/client/ui-workspace` | 39 | Workspace picker plugin: one WorkspacePicker registered into the sidebar and empty-state workspace slots |

## 会话·消息·工具（27 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-client-ui-approval` | `packages/client/ui-approval` | 20 | Approval composer takeover over the scoped Remote Event waterfall |
| `dsh-client-ui-attachment` | `packages/client/ui-attachment` | 27 | Dynamic attachment presentation plugin for conversation input, message-image, and trajectory image slots |
| ★ `dsh-client-ui-chat` | `packages/client/ui-chat` | 137 | Chat Conversation target, node definitions, renderers, and details surface |
| `dsh-client-ui-commands` | `packages/client/ui-commands` | 24 | Client command surface: global directory cache, '/' source, three command UI kinds, popupSelect registry |
| ★ `dsh-client-ui-conversation` | `packages/client/ui-conversation` | 107 | Target-neutral Conversation assembly, shell, composer, queue, and view navigation |
| `dsh-client-ui-deliverables` | `packages/client/ui-deliverables` | 37 | Changed-files card with per-file comparison tabs, delivery cards, and clickable final-response file references for Web |
| `dsh-client-ui-directory-picker-browse` | `packages/client/ui-directory-picker-browse` | 17 | In-app directory browsing surface: the workspace directory-flow owner rendering the host's listing and creation primi… |
| `dsh-client-ui-directory-picker-native` | `packages/client/ui-directory-picker-native` | 14 | Native directory-picker surface: the renderless workspace directory-flow occupant driving the local Desktop or Host O… |
| ★ `dsh-client-ui-dockkit` | `packages/client/ui-dockkit` | 28 | Docking layout kit: split-tree engine with invertible operations, and the React components that render and drive it (… |
| `dsh-client-ui-goal` | `packages/client/ui-goal` | 24 | Session goal surface: GoalBar docked above the composer, read from the goal session projection |
| `dsh-client-ui-input-trigger` | `packages/client/ui-input-trigger` | 25 | Input trigger pipeline: '/' and '@' detection, candidate menu, pick routing to registered sources |
| `dsh-client-ui-jobs` | `packages/client/ui-jobs` | 17 | Session-header background-job list with on-demand streaming record panels |
| `dsh-client-ui-message-feedback` | `packages/client/ui-message-feedback` | 23 | The Web feedback surface: per-message Like/Dislike in the assistant-message action strip and the feedback dialog behi… |
| `dsh-client-ui-model-selection` | `packages/client/ui-model-selection` | 22 | Model selection over the shared model catalog, Session projection, and session.selectModel |
| `dsh-client-ui-permission-presets` | `packages/client/ui-permission-presets` | 22 | Permission surfaces: a new-session default in General settings and a current-session /permission popup over the permi… |
| `dsh-client-ui-plan` | `packages/client/ui-plan` | 26 | Plan mode controls, persistent transcript plan cards, and sidebar Markdown previews |
| ★ `dsh-client-ui-renderer` | `packages/client/ui-renderer` | 20 | Browser UI renderer: React slot bindings, ctx.uiRenderer, and the assembled application root |
| `dsh-client-ui-schedule` | `packages/client/ui-schedule` | 65 | Host task management page and Session reminder catalog |
| `dsh-client-ui-secret-mask` | `packages/client/ui-secret-mask` | 22 | Web display masking for recognized credentials in sent user text |
| `dsh-client-ui-session` | `packages/client/ui-session` | 14 | Session Controller adapter for React and session-scoped slots |
| `dsh-client-ui-skill` | `packages/client/ui-skill` | 19 | Web skill references and the dedicated skill tool row |
| ★ `dsh-client-ui-slots` | `packages/client/ui-slots` | 6 | Slot registry pure core: typed ordinary Slots and reusable Component Factories, derived props, Store seats, and rende… |
| `dsh-client-ui-subagent` | `packages/client/ui-subagent` | 22 | Subagent conversation catalog, continuation routing UI, and '@' reference source |
| ★ `dsh-client-ui-tool` | `packages/client/ui-tool` | 63 | Client Tool call-tree renderer and keyed per-tool presentation slot |
| `dsh-client-ui-trajectory` | `packages/client/ui-trajectory` | 52 | Trajectory event ledger and timing overview with live tool-result inspection |
| `dsh-client-ui-user-questions` | `packages/client/ui-user-questions` | 24 | Web ask_user_question composer takeover and plan-review presentation UI |
| `dsh-client-ui-workflow-run` | `packages/client/ui-workflow-run` | 18 | Durable workflow-run Conversation Node and nested member disclosure for dsh web |

## 设置页族（11 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| ★ `dsh-client-ui-settings` | `packages/client/ui-settings` | 21 | Settings domain base plugin: shared configuration forms and the canonical settings slot-type contract |
| `dsh-client-ui-settings-account` | `packages/client/ui-settings-account` | 64 | Manage DeepSeek login and open Platform billing pages |
| `dsh-client-ui-settings-agent-loop` | `packages/client/ui-settings-agent-loop` | 17 | Settings page of the agent loop on the dsh web client's Plugins page: the parallel tool-call cap of the agent-loop na… |
| `dsh-client-ui-settings-general` | `packages/client/ui-settings-general` | 39 | Settings ownerless-copy and product onboarding plugin: the General section, shell trigger/header chrome content, sett… |
| `dsh-client-ui-settings-models` | `packages/client/ui-settings-models` | 44 | Models settings and shared product-onboarding dialogs over existing settings and credential joins |
| `dsh-client-ui-settings-plugin-inventory` | `packages/client/ui-settings-plugin-inventory` | 17 | Read-only Cordis Loader inventory tab in Web Plugins settings |
| `dsh-client-ui-settings-plugins` | `packages/client/ui-settings-plugins` | 17 | Built-in plugins settings section for the dsh web client: the Settings navigation entry and the tab chrome feature-ow… |
| `dsh-client-ui-settings-session-log` | `packages/client/ui-settings-session-log` | 18 | General settings control for Session-log upload with DeepSeek API requests |
| `dsh-client-ui-settings-shell` | `packages/client/ui-settings-shell` | 17 | Settings page of the shell executor on the dsh web client's Plugins page: the command timeout and the per-stream outp… |
| `dsh-client-ui-settings-subagent` | `packages/client/ui-settings-subagent` | 24 | Settings page of Subagent delegation on the dsh web client's Plugins page: recursion depth, parallel capacity, and th… |
| `dsh-client-ui-settings-web-search` | `packages/client/ui-settings-web-search` | 18 | Settings page for web search and fetch on the dsh web client's Plugins page: the Search and Fetch provider menus, the… |

## 插件管理与元功能（7 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-client-ui-account-notifications` | `packages/client/ui-account-notifications` | 20 | Display account notifications and refresh localized content |
| `dsh-client-ui-agent-preset` | `packages/client/ui-agent-preset` | 30 | Agent-preset surfaces: the default for later sessions, this session's seat, and the composition editor |
| `dsh-client-ui-agent-team` | `packages/client/ui-agent-team` | 24 | Web shared task board for a subagent tree |
| `dsh-client-ui-plugin-manager` | `packages/client/ui-plugin-manager` | 30 | Plugin management for the dsh web client: the sidebar Plugins panel installs, enables, disables, retries, and compose… |
| `dsh-client-ui-plugin-market` | `packages/client/ui-plugin-market` | 20 | Discover tab of the dsh web Plugins page: browse configured plugin market indexes and install their bundles |
| `dsh-client-ui-reference` | `packages/client/ui-reference` | 16 | Unified Web @file and @session reference source |
| `dsh-client-ui-shortcuts` | `packages/client/ui-shortcuts` | 22 | Keyboard shortcut reference, recording, and local preference editing |

## 扩展与运行器（3 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| ★ `dsh-cordis-client-runner` | `packages/extensions/cordis-client-runner` | 21 | Browser half of dynamic dual-half plugin packages: event subscription, closure evaluation, guard facade, and loader e… |
| `dsh-cordis-host-runner` | `packages/extensions/cordis-host-runner` | 18 | Dynamic package definition registry, host-half sandbox lifecycle, and invoke handler table for model-mounted dual-hal… |
| `dsh-client-ui-cordis` | `packages/extensions/ui-cordis` | 30 | Cordis dynamic-plugin definition card: the keyed cordis_define tool row with its run/stop switch |

## Host 服务与协议（18 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-api-gateway` | `packages/api/gateway` | 23 | Typert Remote Host dispatcher and Client API endpoint |
| `dsh-api-job-controller` | `packages/api/job-controller` | 19 | Job Remote observation stream and the reference-counted client job-output service |
| `dsh-api-remote-access` | `packages/api/remote-access` | 18 | Method-level Remote access control for non-owner Peers and the per-Peer access snapshot |
| `dsh-api-remotes` | `packages/api/remotes` | 15 | Remote BFF assembly for application-selected Host capabilities |
| ★ `dsh-api-session-controller` | `packages/api/session-controller` | 51 | Session Remote commands, cold reads, and live control transport |
| `dsh-api-settings-controller` | `packages/api/settings-controller` | 14 | Remote owner for the configuration surfaces over the settings-domain seams |
| `dsh-api-terminal-controller` | `packages/api/terminal-controller` | 27 | Session-owned interactive terminals with shell discovery, screen recovery and typed Remote control |
| `dsh-api-workspace-controller` | `packages/api/workspace-controller` | 21 | Workspace Remote commands and reconnect-safe state transport |
| `dsh-api-workspace-files` | `packages/api/workspace-files` | 20 | Workspace file service and Client resource provider: bounded reads, directory listing, and live metadata over the wor… |
| `dsh-host-directory-picker` | `packages/host/directory-picker` | 5 | Abstract workspace-directory picking seam (ctx.directoryPicker) for the DeepSeek Harness web GUI host |
| `dsh-host-directory-picker-auto` | `packages/host/directory-picker-auto` | 14 | Adaptive chooser of the directory-picker seam: resolves the host situation at boot and mounts the native or browse ba… |
| `dsh-host-directory-picker-browse` | `packages/host/directory-picker-browse` | 12 | In-app browsing backend of the directory-picker seam (listing/creation primitives over the host filesystem) |
| `dsh-host-directory-picker-native` | `packages/host/directory-picker-native` | 18 | Native-OS-chooser backend of the directory-picker seam for the DeepSeek Harness web GUI host |
| ★ `dsh-host-frontend-static` | `packages/host/frontend-static` | 12 | SPA dist server for the Web shell: owns the webserver fallback seat, serving explicit index entries and static assets… |
| `dsh-host-open-in-app` | `packages/host/open-in-app` | 17 | Host half of open-in-app: resolved application catalog, icons, and the launch endpoint as three webServer routes |
| `dsh-host-plugin-inventory` | `packages/host/plugin-inventory` | 13 | Read-only Remote projection of current Cordis Loader plugin state |
| `dsh-host-product-telemetry-otel` | `packages/host/product-telemetry-otel` | 12 | Explicit product usage events exported through OpenTelemetry HTTP logs |
| ★ `dsh-host-webserver` | `packages/host/webserver` | 13 | Web route-registration plugin: HTTP and upgrade routes, per-Peer index transform taps, and static dist fallback |

## Web 能力（搜索/抓取）（4 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-web` | `packages/web/web` | 13 | Abstract web access capability seam (ctx.web) for the DeepSeek Harness — search/fetch provider registry, registration… |
| `dsh-web-deepseek-api` | `packages/web/web-deepseek-api` | 15 | DeepSeek Search and Fetch API providers for the DeepSeek Harness web capability seam (ctx.web) |
| `dsh-web-fetch-http` | `packages/web/web-fetch-http` | 14 | Anonymous HTTP(S) fetch provider for the DeepSeek Harness web capability seam (ctx.web) |
| `dsh-web-search-deepseek` | `packages/web/web-search-deepseek` | 14 | DeepSeek-backed search provider (native web_search via the Anthropic-compatible API) for the DeepSeek Harness web cap… |

## 实验性插件（7 个包）

| 包 | 路径 | 文件 | 说明（包自述） |
|---|---|---|---|
| `dsh-client-ui-action-cards` | `packages/experimental/client-ui-action-cards` | 21 | Action cards below completed answers: the shared card frame, kind bodies and the compact tool row |
| `dsh-experimental-client-ui-cot-translation` | `packages/experimental/client-ui-cot-translation` | 23 | Optional machine translation of expanded reasoning, preserving original Session text |
| `dsh-client-ui-creation-recommendations` | `packages/experimental/client-ui-creation-recommendations` | 19 | Body of the personalized page card: location choice, creation progress, Undo and Restore |
| `dsh-experimental-client-ui-forge` | `packages/experimental/client-ui-forge` | 97 | Sidebar panel for a Session's change requests, with a worktree option for new Sessions and its Host Remote |
| `dsh-client-ui-plugin-recommendations` | `packages/experimental/client-ui-plugin-recommendations` | 18 | Official plugin card body with catalog text and enabling |
| `dsh-experimental-client-ui-stats` | `packages/experimental/client-ui-stats` | 28 | Per-turn and per-step context, timing, cache, and tool-cost table contributed as an experimental conversation View |
| `dsh-experimental-client-ui-voice-input` | `packages/experimental/client-ui-voice-input` | 27 | Record speech and insert editable text into the conversation draft |

## 怎么用这份清单

- 找某个 UI 元素对应哪个包：先看 `packages/client/ui-primitives/src/`（基础组件），再看 `packages/client/ui-<功能>/src/client/`。
- 找"这个位置可以被谁替换"：看 `packages/extensions/cordis-client-runner/src/client/slot-catalog.ts`（5870 行，自动生成的插槽总目录）。
- 找后端接口：`packages/api/*/src/client/contract/*.ts` 就是协议类型定义。
- 界面文案在 `src/client/locale.ts`（8 种语言同一文件分区），`locale/*.json` 只有插件标题/描述；想快速了解一个包做什么，读 `package.json` 的 `description` 与 `src/client/locale.ts` 的 key 列表。
