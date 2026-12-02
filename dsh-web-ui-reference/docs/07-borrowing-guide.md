# 移植指南：哪些该抄，哪些抄了会后悔

这份文档假定你要做一个**自己的 Harness 前端**，而不是给 DSH 写插件。DSH 的代码是一个成熟产品在特定约束下的解，不是通用最佳实践。下面按"收益/成本"给结论。

---

## 1. 先定位你的规模

| 画像 | 团队 | 页面量 | 插件需求 | 建议 |
|---|---|---|---|---|
| A. 内部工具 | 1–3 人 | < 10 | 无 | 只抄 UI 细节，别碰插件化 |
| B. 产品雏形 | 3–8 人 | 10–30 | 功能模块并行开发 | 抄插槽 + 布局 + 会话渲染，插件化用轻量版 |
| C. 平台 | 8+ 人 | 30+ | 第三方扩展 | 可以参考 DSH 全套，但要接受 3 个月基建期 |

DSH 属于 C。它为了"任意功能可独立装卸、失败可降级、Electron/Web/Worker 三端复用"付出了巨大的抽象成本——1748 行的插槽核心、1130 行的滚动几何、自建的模块系统。**A/B 规模照搬会死在基建上。**

---

## 2. 最小可行架构（B 规模，2–3 周）

如果重来一遍，我会先只做这四件事：

```
src/
  app/
    App.tsx            # 三栏 grid + 两个拖拽手柄
    layout-store.ts    # 面板宽度、折叠状态（一个 store 就够）
  features/
    conversation/      # 会话流：order + nodes + 每节点订阅
    composer/          # 输入框 + 等待态（问题/审批）接管
    sidebar/           # 会话列表 + 文件树
  ui/                  # 设计系统：Button/Modal/Menu/Tooltip 四个起步
  protocol/            # SSE/WS 客户端 + 事件类型
```

对应到 DSH 的概念：

| 你的模块 | DSH 对应 | 说明 |
|---|---|---|
| `app/App.tsx` | `ui-layout/src/client/AppFrame.tsx` | 只抄 grid 与手柄，删掉 dockkit |
| `layout-store.ts` | `ui-layout/src/client/stores.ts` | 一个 observable store，不需要插槽座位 |
| `conversation/` | `ui-chat` + `ui-conversation` | 只保留 node/order 模型与滚动跟随 |
| `composer/` | `ui-chat` 的 pendingInputs + `ui-user-questions` | 等待态接管输入框这个模式值得抄 |
| `protocol/` | `api-session-controller/client/contract/*` | 直接借它们的 TypeScript 类型当协议草稿 |

**先不要做**：插件容器、模块表、动态加载、主题市场、多语言框架（先写死中文/英文两份字典）。

---

## 3. 分层清单

### 直接抄（改动 < 20%）

| 东西 | 位置 | 为什么 |
|---|---|---|
| 三栏 grid 解算 | `ui-layout/src/client/columns.ts` + `AppFrame.tsx:288-306` | 让浏览器原生参与挤压，避免 JS 求解滞后两帧的抖动 |
| 拖拽手柄 | `AppFrame.tsx:62-126` | pointer capture + rAF 节流 + 拖拽基准冻结，30 行解决 90% 的手柄问题 |
| token 分层 | `ui-theme/src/styles/design-platform.css` | `--dsw-static-*` 原始色板 → 语义别名，暗色只切一层 |
| 主题投影器 | `ui-layout/src/client/theme-presenter.ts` | 纯 DOM 写入、只回收自己写的东西，可与任意框架共存 |
| 滚动跟随阈值 | `ui-chat/.../use-chat-reading.ts`（`FOLLOW_THRESHOLD = 24`） | 24px 是"到底部"的合理判定，采样 500ms 足够 |
| 待提交输入去重 | `ui-chat/.../ChatView.tsx:36-52` | 用 rpcId 对齐本地乐观消息与后端持久节点 |
| 代码围栏按语言分发 | `ChatView.tsx:114-119` | keyed 插槽的最小用法，换成你自己的 registry 也成立 |

### 改写后抄（保留思想，换实现）

| 思想 | DSH 实现 | 你的轻量版 |
|---|---|---|
| 插槽组合 | declaration merging + `register()` | 一个 `registry.register(name, component, priority?)` + 字符串常量表 |
| 每节点订阅 | observable snapshot + `use<Xxx>` props | `useSyncExternalStore` + `Map<key, store>`，或直接订阅单节点 |
| 失败分级 | 7 个 required 条目 + 审计 | 一个 `criticalPlugins: string[]` 数组 + `Promise.allSettled` |
| index 注入 | 结构化行表 + 双渲染器 | 一个 `window.__BOOT__ = {...}` 模板变量，别做双渲染器 |
| 状态投影 | projection store | 服务端直接推 `{order, nodes}` 增量 |

### 别抄（除非你确定要做平台）

1. **Cordis 容器**。它解决的是"插件间服务依赖 + 生命周期 + 热替换"，代价是每个功能都要理解 fiber 状态机。B 规模用不着。
2. **自建 lazy CJS 模块表**（`packages/client/modules`）。1300 行起步，还要自己处理 sourcemap、缓存、版本对账。现代构建器（Vite/Rspack）的动态 import + `manualChunks` 够用。
3. **declaration merging 的类型体操**。`ui-slots/index.ts` 里大量 `const K extends keyof SlotMap` 的泛型是为了"插槽契约编译期可查"。团队里没有 2 个 TS 高级工程师就别碰，用运行时校验 + 文档更划算。
4. **dockkit 停靠引擎**。`ui-dockkit` 的 pane tree + 弹簧 + 规划器能做出 IDE 级停靠，但那是另一个产品级投入。三栏 + 浮层足够。
5. **1130 行的滚动几何**。里面大量分支是为"折叠动画期间的历史前插"服务的。先做"跟随尾部 + 上滚脱离 + 回到底部"，遇到真实 bug 再补。

---

## 4. 如果一定要插件化：轻量替代

DSH 的插件化有三个支柱：**清单发现、依赖注入、插槽贡献**。你可以只保留后两个的半成品：

```ts
// 极简 registry：没有类型体操，没有优先级冲突检测（先到先得 + 显式覆盖）
type SlotName = 'root' | 'sidebar' | 'main' | 'rightbar' | 'shell.overlay'
const registry = new Map<SlotName, ComponentType<any>[]>()

export function contribute(slot: SlotName, component: ComponentType<any>) {
  const list = registry.get(slot) ?? []
  list.push(component)
  registry.set(slot, list)
}

// 插件模块在 import 时自注册
export default { name: 'chat', activate: () => contribute('main', ChatView) }
```

再配一个 `plugins.ts` 里的 `definePlugin({ name, inject: ['session'], activate })`，用 `Promise.allSettled` 做启动审计——这就拿到了 DSH 80% 的插件收益，代码量不到它的 5%。

**关键差异**：DSH 的插槽支持"独占渲染权"（父组件声明子插槽，别人才能注册），这让布局可以完全由插件决定。轻量版用固定 slot 名 + 数组，牺牲了这种灵活性，但足够产品化。

---

## 5. 跨框架注意

如果你不用 React：

- **`inert` 属性**：DSH 用 `inert` 让抽屉打开时中心列不可聚焦（`AppFrame.tsx:316-325`）。Vue 里写 `:inert="cond ? '' : undefined"` 而不是布尔值——浏览器按属性存在与否判定。
- **Pointer capture**：手柄逻辑依赖 `setPointerCapture` + `pointercancel`，与框架无关，可以直接移植。
- **ResizeObserver + rAF**：DSH 统一用"observer 里只记请求、rAF 里读几何"（`AppFrame.tsx:144-168`），避免 layout thrash。
- **CSS Modules**：DSH 每个组件一个 `.module.css`，类名语义化（`.frame/.sidebarCol/.mainPanel`）。Svelte 用 scoped style 等价。
- **useSyncExternalStore**：Vue 里对应 `shallowRef` + `triggerRef`，Svelte 里是 store contract，思路一致。

---

## 6. 十个具体的坑

1. **React 双实例**：动态加载的插件 bundle 若各自打包 React，hooks 会直接报错。要么 external + 全局表（DSH 做法），要么保证只有一个入口 chunk。
2. **grid 过渡与拖拽打架**：拖动时给容器加 `data-dragging` 并禁用 `transition`，否则轨道缓动会追着手柄跑（`AppFrame.tsx:206-209` 的注释）。
3. **`minmax(0, 1fr)` vs `1fr`**：右栏需要 `minmax(0px, Xpx)` 才能收缩到 0；中心列用 `minmax(CENTER_MIN, 1fr)` 保住最小可读宽度。
4. **历史消息前插导致跳动**：必须在 DOM 变更后立刻按 `scrollHeight` 差值补偿，且要在同一个 layout pass 内（DSH 用 `useLayoutEffect` + `preservePosition`）。
5. **流式输出把滚动条顶飞**：判断"用户是否在底部"要用阈值（24px），且用户主动上滚后要立刻**取消**自动跟随，而不是每帧重新判断。
6. **折叠动画期间测量**：动画中的 `getBoundingClientRect` 是中间态。DSH 用 `data-animating` 标记并让测量走"折叠空闲回调"。
7. **`prefers-reduced-motion`**：所有 `transition/animation` 都要有降级路径，DSH 在 `ui-theme/styles/base.css` 里统一处理。
8. **暗色不是反色**：`--dsw-static-*` 是原始色板，语义 token 才随主题切换；直接反色会得到脏灰。
9. **i18n 键名拼错不会报错**：DSH 用 declaration merging 让 `t()` 的 key 有类型；轻量版至少写个脚本校验 JSON 键的一致性。
10. **SSE 断线重连后的事件空洞**：DSH 的会话事件带 `seq`，重连时走"快照 + 增量"。自己实现时别只做增量。

---

## 7. 落地节奏

**第 1 周**：三栏 grid + 手柄 + token 骨架 + 会话列表/详情两栏打通（假数据）。
**第 2–3 周**：会话流（order + nodes + 每节点订阅）、输入框、等待态接管、SSE 接入。
**第 4 周**：工具卡片（先做 3 种：命令、文件读写、搜索结果）、Markdown + 代码高亮、错误与重试。
**之后**：主题切换、快捷键、右键菜单、多语言、插件 registry。

验收标准不用看功能数，看三个体感指标：

1. 200 轮会话滚动是否掉帧（每节点订阅 + 虚拟列表）；
2. 流式输出时用户上滚，视图是否纹丝不动；
3. 任何一个工具卡片崩了，会话流是否还能继续。

这三条过了，再谈插件化。
