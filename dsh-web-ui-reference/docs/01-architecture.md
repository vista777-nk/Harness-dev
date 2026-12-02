# 架构总览：一个可插件化的 Agent Web 前端

这份目录里的代码是 DeepSeek Harness（下称 DSH）0.2.2-rc.5 的 Web 前端与配套 host 代码。它不是"一个 React 应用"，而是**一个宿主内核 + 一百多个可独立装卸的客户端插件**。理解这一点，后面所有设计才有解释力。

阅读本文前先看 [README](../README.md) 的目录导航；文中所有 `path:line` 都相对于 `source/`。

---

## 1. 四层职责

| 层 | 运行位置 | 代表包 | 职责 |
|---|---|---|---|
| CLI / 宿主引导 | Node | `apps/cli`、`packages/bundle/web-app` | 启动 Cordis 容器、按 profile 装载插件、监听端口、打印带 token 的 URL |
| Host 服务 | Node | `packages/host/*`、`packages/api/*` | HTTP 路由、静态资源、会话/工作区/终端的 RPC 与事件流 |
| 浏览器内核 | 浏览器 | `packages/client/web`、`packages/client/modules`、`packages/client/ui-renderer`、`packages/client/ui-slots` | 引导页、模块表、Cordis loader、插槽渲染器、React 挂载 |
| 客户端插件 | 浏览器 | `packages/client/ui-*`（61 个）、`packages/client/connection` | 每个功能面：布局、会话流、侧栏、设置、工具卡片…… |

关键点：**UI 不是被 import 进来的，是被 Cordis 容器"激活"进来的**。`ui-chat` 不知道自己会被谁渲染，它只声明"我贡献一个组件到 `conversation.chat` 这个插槽"。

---

## 2. 一次页面加载发生了什么

```mermaid
sequenceDiagram
    participant B as 浏览器
    participant S as AppWebEntry (client/web)
    participant M as ClientModuleSystem
    participant L as Cordis Loader
    participant R as ui-renderer
    B->>S: new AppWebEntry(#root) → run()
    S->>S: 等 __DSH_BOOT_READY__（index 注入表就绪）
    S->>M: __ModuleLoader__.create({ boot, staticModules })
    M-->>S: manifest（插件行清单）
    S->>M: prefetch(immediately 层)
    S->>L: ctx.plugin(Loader); loader.internal = modules
    loop manifest.plugins 每一行
        L->>M: import bundle → 执行插件 apply()
        M-->>L: 导出插件对象
    end
    S->>L: loader.await() + assertEntriesActive()
    S->>R: mountClient() → uiRenderer.mount(#root)
    R->>R: createRoot 渲染 root 插槽 → AppFrame
```

对应代码在 `packages/client/web/src/boot.ts:51-107`。注意它刻意"只做四件事"：等注入、建模块系统、跑 loader、交挂载点。文件头注释写得很直白：

> Web boot kernel. It owns only the module system, Cordis loader, and a framework-free boot page; plugin composition and the renderer handoff are `bootClient` and `mountClient`.
> —— `packages/client/web/src/boot.ts:1-7`

**为什么引导页不用 React？** 因为 React 本身是由 `ui-renderer` 插件带进来的。如果插件加载失败，引导页还得能显示错误。`boot-page.ts` 是纯 DOM 实现，这是"最小内核"原则的直接体现。

引导阶段的进度是订阅出来的，而不是轮询：`boot-client.ts:63-67` 监听 Cordis 的 `internal/status` 事件，把 fiber 状态投影成 `loading/active/failed` 交给引导页。这是一个值得抄的小设计——**进度条不应该由插件自己上报**。

---

## 3. 模块系统：为什么自己造一个 lazy CJS 表

浏览器端要动态加载几十个插件的 bundle，同时保证 React、Cordis、zod 这些单例只有一份。DSH 的做法是：

1. 内核启动前，先由 `seed.ts` 把 11 个"平台单例"塞进一张冻结的静态表；
2. 之后每个插件 bundle 里的 `import 'react'` 都会被解析到这张表的同一个实例上。

```ts
// packages/client/web/src/seed.ts:26-42
return {
  'react': React,
  'react/jsx-runtime': ReactJsxRuntime,
  'react-dom': ReactDom,
  'react-dom/client': ReactDomClient,
  '@deepseek-ai/cordis': Cordis,
  'zod': Zod,
  '@tanstack/react-virtual': ReactVirtual,
  '@deepseek-ai/dsh-client-store': ClientStore,
  '@deepseek-ai/dsh-client-ui-slots': UiSlots,
  '@deepseek-ai/dsh-client-ui-primitives': UiPrimitives,
  '@deepseek-ai/dsh-client-ui-dockkit': UiDockkit,
} satisfies Record<PlatformModule, unknown>
```

`platform.ts:8-15` 是同一份清单的常量形式，被 seed、构建期 externals、Vite alias 三处共用——注释说得很清楚：**"so their module identities cannot drift"**（让三处的模块身份不会漂移）。这是典型的"单一事实来源 + 编译期钉死"手法：`satisfies Record<PlatformModule, unknown>` 会让"加了词条但没加静态 import"直接编译失败。

浏览器侧的实现见 `packages/client/modules/src/client/manifest.ts:1-6`，自述为"browser peer of Node's internal ESM loader, built as a lazy CJS table"，并通过 Loader 的 `internal` 契约被消费。也就是说：**他们让 Cordis 的 loader 以为自己在 Node 里 require，其实背后是一个按需 fetch 的模块表**。

`PRELOADED_CLIENT_EXTERNALS` 目前是空数组（`platform.ts:18-19`），说明这条"预加载外部依赖"的通道留着但当前未用——是个可以扩展的位置。

---

## 4. 插件清单从哪来

每个客户端包的 `package.json` 里有一段 `dsh.client` 元数据。以会话流插件为例（`packages/client/ui-chat/package.json`）：

```json
"dsh": {
  "client": {
    "inject": ["@deepseek-ai/dsh-api-session-controller", "..."],
    "platform": "web"
  }
}
```

`inject` 不是依赖声明，而是**激活顺序与就绪条件**：列出的条目必须先 active，本插件才会被创建。Host 侧（`packages/client/modules/src/index.ts:1-6`）扫描 loader 里所有声明了 `dsh.client` 的包，合成 `window.__DSH_BOOT__` 的入口图；浏览器侧把它变成 Loader 的多行 entry。

这带来一个很实际的收益：**插件的加载顺序不写在代码里，而写在元数据里**。你删掉一个 UI 包，其余包不会因为 import 失败而崩，只会少一个插槽的贡献者。

---

## 5. 激活审计：哪些插件挂了必须报错

不是所有插件都同权。`boot-client.ts:25-33` 定义了 7 个"缺了就不可用"的条目：

```ts
const requiredClientEntryNames = new Set<string>([
  '@deepseek-ai/dsh-client-modules',
  '@deepseek-ai/dsh-api-session-controller',
  '@deepseek-ai/dsh-client-ui-renderer',
  '@deepseek-ai/dsh-client-ui-layout',
  '@deepseek-ai/dsh-client-ui-session',
  '@deepseek-ai/dsh-client-ui-chat',
  '@deepseek-ai/dsh-client-ui-sidebar',
])
```

审计逻辑（`boot-client.ts:96-134`）会把未激活的条目分类：import 失败、pending（等某个服务）、failed（apply 抛错）。**required 失败 → 启动失败并把每条原因列出来；optional 失败 → 一条 warning，其余照常挂载。**

这个分级非常重要。自研 Harness 很容易写成"任何一个插件失败就白屏"，而 DSH 的选择是：**能降级的功能降级，降不了的核心大声报错**。引导页永远可见就是这个策略的产物。

---

## 6. 插槽：组件树即架构

`ui-slots` 是整个前端最核心的抽象。它只有 1748 行，零运行时依赖（只 import React 类型），却定义了所有插件如何组合。

核心机制是 TypeScript 的 **declaration merging**：包作者在自己的模块里 `declare module '@deepseek-ai/dsh-client-ui-slots' { interface SlotMap { 'sidebar': ... } }`，把插槽契约合并进全局表。`index.ts:1-8` 解释了为什么这些接口必须定义在入口模块里——"consumer `declare module` augmentation merges with declarations lexically in the augmented module, not with re-exports"。

一次 `register()` 同时完成四件事（`index.ts:1200-1231` 的 JSDoc）：

1. 贡献一个组件到目标插槽；
2. 声明它的子插槽（**声明即独占渲染权**）；
3. 占用一个 store 座位；
4. 提供"业务 face"（inject 工厂的返回值，会作为 prop 注入组件）。

插槽有四种 kind：`single`（一个坑位一个组件）、`keyed`（按 key 多实例，如代码围栏按语言）、`list`（按 id 排序的多条目）、`hoc`。同一坑位同 priority 重复注册会**直接抛错**，并在错误信息里点名占位者（`index.ts:1257-1272`）；想覆盖就注册到不同 priority。这是"fail loud"而不是"后者静默覆盖"——对插件生态是更健康的选择。

组件拿到的 props 是一套固定"五件套"（`AppFrameProps` 是典型例子，`AppFrame.tsx:32-38`）：

```ts
export type AppFrameProps =
  & PropsRuntime<'root'>
  & PropsRenderSlots<'sidebar' | 'main' | 'rightbar' | 'shell.bottom' | 'shell.overlay' | 'shell.leading'>
  & PropsStore<ReturnType<typeof createLayoutStore>>
  & PropsLocale<'common'>
  & InjectFace<AppFrameInjected>
```

运行时 / 子插槽 / store / i18n / 注入面。**没有全局单例，没有 context provider 树**——所有依赖都从 props 进来，所以组件可以在测试里单独渲染。

---

## 7. 渲染与挂载

`ui-renderer` 的 host 半边是空的（`packages/client/ui-renderer/src/index.ts:1-4`：`export function apply(): void {}`），它只在浏览器半边安装插槽渲染器并暴露 `mount`。

挂载走的是 Cordis 的依赖 fiber（`packages/client/web/src/mount.ts:21-24`）：

```ts
const mounted = ctx.inject(['uiRenderer'], (scope) => {
  scope.effect(() => scope.uiRenderer.mount(container), 'web boot: application mount')
})
```

这意味着 `uiRenderer` 服务被替换时，应用会**自动卸载并重挂**——热更新和测试替身都靠这一条。自研时如果用一个全局 `ReactDOM.createRoot`，就丢掉了这个能力。

---

## 8. 状态与数据流

DSH 没有用 Redux/Zustand，而是自己定了一层极薄的 observable snapshot 契约（`dsh-client-store`）：`getSnapshot() + subscribe()`。插槽渲染器把它绑定成 `useXxx` hook 传给组件。

于是每个会话节点视图只订阅自己那一个 key：

```ts
// packages/client/ui-chat/src/client/chat/ChatView.tsx:81-84
const order = useChat(s => s.order)
const groupedEntries = useConversation(snapshot => snapshot.views.grouped('chat')?.entries)
const entries = useMemo<readonly RenderEntry[]>(() => groupedEntries
  ?? order.map(key => ({ kind: 'node', key: key as NodeKey })), [groupedEntries, order])
```

`order` 是稳定的 key 序列，真正的节点内容在 `nodes` 表里按 key 取。**流式输出时只有正在变化的那个节点重渲染**，而不是整棵树。这是长会话不卡的根本原因，比虚拟列表更重要（DSH 两个都用：`@tanstack/react-virtual` 在平台单例表里）。

数据源头是 host 侧的 session projection（`packages/api/session-controller`），通过事件流增量推送到浏览器，再投影成 `order + nodes + views`。

---

## 9. 服务端与协议

`host-webserver`（`packages/host/webserver/src/index.ts:1-12`）只做路由注册，**不 serve 任何文件**：

> It serves no files; the composing application owns dist serving.

静态资源由 `host-frontend-static` 提供，`web-app` 负责把 dist 挂上去。这种"路由归路由、静态归静态"的拆分让 Electron 版可以走 `file://` + IPC 而不复用 HTTP 服务器（同一段注释里写明了）。

一个有意思的设计是 **index 注入表**（`webserver/index-inject` 事件 + `injections.ts`）：插件不直接改 HTML 字符串，而是向一张结构化表里 push 行，服务端渲染时把行写进 `index.html`，worker 模式则直接把同一张表当指令执行。**一份数据，两个渲染器**——避免了"开发环境能跑、worker 里跑不了"的分裂。

---

## 10. 取舍总结

| 决策 | 收益 | 代价 |
|---|---|---|
| Cordis 插件容器 + 元数据驱动清单 | 功能可独立装卸；失败可降级 | 心智负担高；调试要跨 fiber |
| 自建 lazy CJS 模块表 | 插件 bundle 共享单例，可热替换 | 需要自己实现解析与缓存，生态工具不认 |
| 插槽 + declaration merging | 编译期契约，零运行时依赖 | 类型体操重；报错信息对新手不友好 |
| 每节点独立订阅 | 长会话流式渲染稳定 | 订阅管理分散，难做全局时间旅行调试 |
| 布局交给 CSS Grid 原生求解 | 拖拽/缩放无 JS 抖动 | 需要精确理解 `minmax` 与轨道过渡 |
| 引导页框架无关 | 插件全挂也能显示原因 | 多写一套 DOM 渲染 |

如果你的 Harness 只有十几个页面、一个团队维护，**不建议照搬插件容器和模块表**——收益兑现不了，成本却是实打实的。值得直接抄的是：插槽化的组件组合、每节点订阅、CSS Grid 布局解算、失败分级审计。具体见 [07-borrowing-guide.md](07-borrowing-guide.md)。
