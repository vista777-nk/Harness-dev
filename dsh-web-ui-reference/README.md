# DSH Web UI 源码参考包

DeepSeek Harness（DSH）Web 前端与配套 host 代码的**可读副本 + 中文设计分析**，用于自研 Harness 时参考其界面架构、组件体系与交互实现。

- **版本**：`0.2.2-rc.5`（npm `next` 标签对应的构建，2026-11-19 发布）
- **许可**：MIT（上游 `@deepseek-ai/dsh` 及其全部子包）
- **规模**：106 个包 / 2922 个文件 / 约 14.6 MB 源码文本
- **配套文档**：[界面地图](docs/00-ui-map.md) · [架构总览](docs/01-architecture.md) · [启动与插件](docs/02-boot-and-plugins.md) · [布局与外壳](docs/03-layout-and-shell.md) · [设计系统](docs/04-design-system.md) · [会话渲染](docs/05-chat-rendering.md) · [服务端与协议](docs/06-server-and-protocol.md) · [移植指南](docs/07-borrowing-guide.md) · [关键代码精读](docs/08-annotated-reading.md)

---

## 1. 这份副本从哪来

| 来源 | 取了什么 |
|---|---|
| 本机 npx 安装目录 `~/.npm/_npx/1e7f6d9597241db0/node_modules/@deepseek-ai/` | 运行时实际加载的全部包，**含 npm 包内随附的 `src/` 原始 TypeScript** |
| npm registry（`@deepseek-ai/*@0.2.2-rc.5` tarball） | 5 个仅作为 devDependency 存在、npx 安装里没有的包：`dsh-client-web`（启动内核）、`dsh-client-store`、`dsh-client-ui-primitives`（设计系统）、`dsh-client-ui-slots`（插槽核心）、`dsh-client-ui-dockkit`（停靠引擎） |
| GitHub `deepseek-ai/deepseek-harness`（master） | `apps/web` 的 `index.html`、`vite.config.ts`、`tsconfig.json` 等构建配置（npm 包只发 `dist` 和 `src`） |

也就是说：**你正在运行的那个 `dsh web`，它的前端源码基本都在这里**，而且不是反编译产物——是上游随包发布的原始 `.ts/.tsx/.module.css`。

> 唯一与运行版本不完全对齐的是 `apps/web` 下那 5 个构建配置文件：它们取自 GitHub master（比 0.2.2-rc.5 稍新），可能有个别选项差异。业务代码全部来自 0.2.2-rc.5 的包。

### 做了哪些处理

- 保持 monorepo 原始路径（取自各包 `package.json` 的 `repository.directory`），例如 `source/packages/client/ui-chat/`、`source/apps/web/`。
- 每个包保留 `src/`、`package.json`、`locale/`（8 种语言文案）、`README.md`、`LICENSE`。
- **未收录**：`lib/`（编译产物）、`dist/`、`.js.map`、单元测试、`tsdown`/`scripts` 构建脚本、GitHub workflows。
- **剔除了 9 个大体积二进制**（webp 引导图、woff2 字体等，单文件 > 64KB）；SVG 图标全部保留。需要的话可从上游包内自取。
- 源码内容**零改动**——没有插入注释或重排。所有讲解都在 `docs/` 里，用 `path:line` 指回原文，保证你随时能对照真实代码。

### 已知缺口

| 缺什么 | 为什么 | 影响 |
|---|---|---|
| `cordis.patch.yml`、profile 组合文件 | 不在 npm 包内，只存在于上游仓库的 bundle 目录 | 看不到"哪些插件被装进 web profile"的完整清单；[06-server-and-protocol.md](docs/06-server-and-protocol.md) 已标注这一点 |
| 各包 `lib/`、`dist/` | 是编译产物，体积大且不可读 | 不能直接运行/二次构建 |
| 测试、`tsdown` 与 `scripts/` | 不属于 npm `files` 字段 | 看不到构建管线与单测写法 |
| 9 个二进制资源 | 单文件 > 64KB | 引导图/字体缺失，不影响读代码 |

需要完整可构建版本时，请直接 clone 上游仓库（MIT，公开）。

---

## 2. 目录结构

```
dsh-web-ui-reference/
├── README.md                 # 本文件
├── MANIFEST.md               # 106 个包的清单、分组与一句话导读
├── NOTICE.md                 # 来源、许可与归属声明
├── docs/                     # 中文设计分析（本副本的主要增值）
│   ├── 00-ui-map.md              界面区域 → 源码位置 对照表 + 反查技巧
│   ├── 01-architecture.md        四层职责、启动时序、模块系统、插槽、数据流
│   ├── 02-boot-and-plugins.md    启动内核、dsh.client 元数据、激活审计、动态插件
│   ├── 03-layout-and-shell.md    三栏 Grid、列解算、拖拽、抽屉、dockkit
│   ├── 04-design-system.md       token 分层、组件 API、动效、图标与 i18n
│   ├── 05-chat-rendering.md      节点模型、渲染管线、滚动跟随、几何与性能
│   ├── 06-server-and-protocol.md dsh web 启动链、HTTP 路由、index 注入、鉴权
│   ├── 07-borrowing-guide.md     哪些该抄、哪些抄了会后悔、最小可行架构
│   └── 08-annotated-reading.md   9 处关键实现的逐段注释
└── source/                   # 106 个包的原始源码
    ├── apps/                     web（前端入口 + 构建配置）、cli
    └── packages/
        ├── client/               浏览器内核 + 61 个 ui-* 插件
        ├── api/                  RPC 控制面（client/contract 即协议类型）
        ├── host/                 webserver、frontend-static、目录选择器…
        ├── bundle/               web-app 胶水（token URL、浏览器拉起）
        ├── extensions/           cordis-client-runner（动态插件运行器）
        ├── web/                  搜索/抓取能力
        └── experimental/         实验性 UI 插件
```

---

## 3. 两条阅读路线

### 5 分钟：先建立整体感

1. 本文件的下一节「一张图看懂」；
2. [docs/01-architecture.md](docs/01-architecture.md) 的第 1–2 节（四层职责 + 启动时序图）；
3. 打开 `source/packages/client/web/src/boot.ts`（127 行），对照 [docs/08-annotated-reading.md](docs/08-annotated-reading.md) 第 1 节读一遍；
4. 打开 `source/packages/client/ui-layout/src/client/AppFrame.tsx` 的 288–306 行，看三栏 Grid 那一行样式。

### 半天：按主题深挖

| 你想解决的问题 | 去读 |
|---|---|
| 界面上某块区域对应哪个包 | [00-ui-map.md](docs/00-ui-map.md) |
| 页面怎么启动、插件怎么被发现和加载 | [02-boot-and-plugins.md](docs/02-boot-and-plugins.md) |
| 三栏布局、拖拽调宽、窄屏抽屉怎么做 | [03-layout-and-shell.md](docs/03-layout-and-shell.md) |
| 配色/字号/圆角/暗色主题怎么组织 | [04-design-system.md](docs/04-design-system.md) |
| 流式对话、长会话滚动、历史加载怎么做 | [05-chat-rendering.md](docs/05-chat-rendering.md) |
| `dsh web` 背后起了什么服务、token 怎么校验 | [06-server-and-protocol.md](docs/06-server-and-protocol.md) |
| 我要自己做一个，该怎么取舍 | [07-borrowing-guide.md](docs/07-borrowing-guide.md) |

### 想直接抄某个组件

- 基础组件（按钮/弹窗/菜单/代码块/差异块…）：`source/packages/client/ui-primitives/src/`，每个 `.tsx` 配一个同名 `.module.css`。
- 工具调用卡片：`source/packages/client/ui-tool/src/`（按工具名分发）。
- 设置页的分区骨架：`source/packages/client/ui-settings/src/` + 各 `ui-settings-*`。
- 想知道“某个位置能被谁替换”：`source/packages/extensions/cordis-client-runner/src/client/slot-catalog.ts` 是自动生成的**插槽总目录**（5870 行），grep 插槽名最快。

---

## 4. 一张图看懂

```
┌──────────────────────── 浏览器 ────────────────────────┐
│ index.html  ──►  src/main.ts  ──►  AppWebEntry          │
│                                      │                  │
│                    ┌─────────────────┴──────────────┐   │
│                    │ ClientModuleSystem（lazy CJS 表）│   │
│                    │  externals = 11 个平台单例       │   │
│                    └─────────────────┬──────────────┘   │
│                                      │ manifest          │
│                    ┌─────────────────┴──────────────┐   │
│                    │ Cordis Loader（逐行创建插件）    │   │
│                    │  失败分级：required / optional   │   │
│                    └─────────────────┬──────────────┘   │
│                                      │ uiRenderer         │
│   ┌──────────────────────────────────┴───────────────┐  │
│   │ AppFrame（root 插槽）                             │  │
│   │  sidebar │ main（会话流） │ rightbar              │  │
│   │  每个区域都是插槽，由插件注册组件                  │  │
│   └──────────────────────────────────────────────────┘  │
└───────────────────────────┬────────────────────────────┘
                            │ WebSocket / HTTP（RPC + 事件流）
┌───────────────────────────┴────────────────────────────┐
│ Host（Node + Cordis）                                   │
│  web-app ─► host-webserver（路由 / index 注入 / gzip）  │
│           └► frontend-static（dist 托管）               │
│  api-session-controller 等：会话投影 → 增量事件          │
└─────────────────────────────────────────────────────────┘
```

---

## 5. 与运行实例的对应关系

你当前运行的命令是 `npx @deepseek-ai/dsh web`，它等价于 `dsh --profile web`：

- CLI 入口：`source/apps/cli/src/`（`dsh web` 的参数解析与 profile 引导）；
- Web 组合：`source/packages/bundle/web-app/`（bundle patch + 胶水插件：解析 dist、监听端口、打印带 token 的 URL、可选拉起浏览器）；
- 前端产物：npm 包 `dsh-web-frontend/dist/`（本副本未收录构建产物，只有其 `src/`）；
- 浏览器里加载的每个面板、每个工具卡片，都能在 `source/packages/client/ui-*/` 找到对应实现。

想验证“代码 ↔ 界面”的对应关系，最直接的办法：在界面上找到一句文案（比如"回到底部"），在源码里 grep 这句中文，命中 `locale.ts` 里的 key 后再 grep `t('key')`，就能定位到组件文件。具体步骤见 [docs/00-ui-map.md](docs/00-ui-map.md) 末尾。

---

## 6. 使用边界

- 代码版权归 DeepSeek 所有，以 MIT 协议发布；本副本保留原始 `LICENSE` 并在 [NOTICE.md](NOTICE.md) 中声明来源。**再分发时请保留许可与版权声明。**
- 文档部分（`docs/`、`README.md`、`MANIFEST.md`）是基于源码的分析，按同样许可使用即可。
- 这是**学习参考副本**，不是可独立构建的仓库：缺少 `lib/`、构建脚本与 workspace 配置，直接 `pnpm install && build` 是跑不起来的。要构建请用上游仓库。
