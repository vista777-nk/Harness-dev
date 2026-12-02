# 关键代码精读（带注释）

本文挑 9 处最能体现设计意图的实现，逐段引用并加解读。所有引用都是原文摘录，行号对应 `source/` 下的文件；我的注释以 `// 💬` 或表格形式给出，**不会混进代码块**，方便你和原文件对照。

---

## 1. 启动内核：只做四件事

`packages/client/web/src/boot.ts:51-107`

```ts
async run(onFailure?: (reason: unknown) => void): Promise<void> {
  try {
    await (globalThis as { __DSH_BOOT_READY__?: { promise: Promise<void> } }).__DSH_BOOT_READY__?.promise
    const win = globalThis as DshWindow
    const moduleLoader = win.__ModuleLoader__
    if (moduleLoader === undefined) {
      throw new Error('web boot: window.__ModuleLoader__ bootstrap facade is missing')
    }
```

**逐行解读**

| 行 | 在做什么 | 为什么这样做 |
|---|---|---|
| 59 | 等一个页面级 Promise | 服务端渲染 index 时会注入脚本，`__DSH_BOOT_READY__` 保证"注入表执行完"再启动。`?.` 让"没有 bootstrap 的静态页"也能跑 |
| 61-64 | 从 window 拿模块工厂 | 模块系统由 index 内联脚本先建好，内核**不能** import 它——否则又回到静态依赖 |
| 65-79 | `create({ boot, staticModules, ...transport })` | `staticModules` 是种子表；`transport` 允许 worker/Electron 替换 bundle 与资源的读取方式（依赖倒置） |

下面这段是启动顺序的关键，注意 `prefetching` 与 `bootClient` 的并发关系：

```ts
const prefetching = this.prefetchImmediateTier()
const ctx = new Context()
this.ctx = ctx
this.page.setTotal(this.manifest.plugins.length)
await prefetching
await bootClient({ ctx, modules: this.modules, manifest: this.manifest, onEntryState: ... })
```

- 先发起预取（网络请求），**不 await**；同时建 Cordis 根容器、把总数告诉引导页。
- 再 `await prefetching`——此时网络已经在跑，等待期间没有浪费。
- 最后 `bootClient` 逐行创建插件。预取失败被吞掉（`prefetch` 的 catch 是空的），因为 loader 的 import 会重试并报真正的错。

> 这是一个常用模式：**预取只负责提前启动 I/O，错误处理归真正的消费者**。预取阶段报错只会制造重复错误。

挂载点交接只有一行（`boot.ts:100-101`）：

```ts
this.stopDragRecall = installWindowDragRecall({ document: this.container.ownerDocument })
await mountClient(ctx, this.container)
```

拖动区域修复（Electron 的 `-webkit-app-region` 在 DOM 变化后不重算）放在 mount 之前，注释解释了原因：*"so the surface the renderer draws is the one the first frame measures"*——让首帧测量到的就是最终表面。

---

## 2. 种子表：11 个平台单例

`packages/client/web/src/seed.ts:26-42`

```ts
export function getStaticModules(): Record<string, unknown> {
  // The satisfies pin is the projection contract: a word added to
  // PLATFORM_MODULES without a static import here (or vice versa) fails to
  // compile instead of drifting into a runtime require miss.
  return {
    'react': React,
    ...
  } satisfies Record<PlatformModule, unknown>
}
```

**注释里的 `satisfies` 是全篇最值得学的一行。** `Record<string, unknown>` 作为返回类型毫无约束力；但 `satisfies Record<PlatformModule, unknown>` 要求对象的键**恰好覆盖** `PLATFORM_MODULES` 联合类型：

- 少一个 → 编译失败（"property missing"）
- 多一个 → 编译失败（"not in type"）
- 拼错 → 编译失败

于是"平台模块清单"这个事实只有一处（`platform.ts`），seed 表、构建期 externals、Vite alias 三处用同一个常量，**漂移在编译期就被拦住**。

---

## 3. 激活审计：required 与 optional 的分野

`packages/client/web/src/boot-client.ts:25-33`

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

七个条目覆盖：模块系统、会话控制、渲染器、布局、会话视图、聊天、侧栏。**没有一个业务插件在列**——工具卡片、设置页、插件市场挂了都不影响启动。

审计的失败分类值得注意（`boot-client.ts:102-124`）：

```ts
const state = STATE_LABELS[entry.fiber.state]
if (state === 'active') continue
if (state === 'pending') {
  const missing = Object.keys(entry.fiber.inject).filter(service => ctx.get(service) === undefined)
  failures.push({ name, reason: `pending (waiting for service${missing.length === 1 ? '' : 's'}: ${missing.join(', ') || 'unknown'})` })
} else if (state === 'failed') {
  failures.push({ name, reason: await activationFailure(entry.fiber) })
}
```

`pending` 状态会**列出缺失的服务名**。这比"插件未激活"有用一个数量级——95% 的插件加载问题都是"它等的那个服务没人提供"。自研时如果只打印 `failed`，你会花很多时间在错误的层找问题。

最终的错误信息（`boot-client.ts:128-133`）：

```ts
if (required > 0) {
  const lines = failures.map(({ name, reason }) => `${name}${isRequired(name) ? ' (required)' : ''}: ${reason}`)
  throw new Error(`web boot: ${String(required)} required ${entryNoun(required)} did not activate\n${lines.join('\n')}`)
}
```

一次列出**所有**失败项，而不是遇到第一个就抛。启动失败时用户能一次看全病因。

---

## 4. 插槽注册：三种 kind 与优先级

`packages/client/ui-slots/src/index.ts:1257-1275`

```ts
const priority = options.priority ?? 0
const occupantHint = (occupant: StoredEntry) =>
  `at priority ${priority}${occupant.registrant !== undefined ? ` (registered by ${occupant.registrant})` : ''} — register at a different priority to shadow it (lowest renders)`
switch (spec.kind) {
  case 'single': {
    const occupant = rec.entries.find(e => (e.options.priority ?? 0) === priority)
    if (occupant) throw new Error(`single slot "${options.name}" already has a registration ${occupantHint(occupant)}`)
    break
  }
  case 'keyed': {
    if (options.key === undefined) throw new Error(`keyed slot "${options.name}" requires options.key`)
    ...
```

三个设计点：

1. **同优先级冲突 = 抛错**，不静默覆盖。错误信息里带"谁占的、怎么改"。
2. **不同优先级 = 遮蔽**，lowest 渲染。这让"默认实现 + 品牌定制"可以在不改默认代码的情况下共存。
3. **keyed 槽必须给 key**（例如代码围栏的语言），list 槽必须给 id + order。

`register` 的两个重载（`index.ts:1217-1250`）区别只在于是否带 `inject` 工厂；注释说得很诚实：

> `the two register overloads are deliberately parallel declarations differing only in the inject share; folding them would lose the per-overload inference of I.`

**为类型推断牺牲代码重复，并显式标注。** 这是大型 TS 项目里常见但很少被写进注释的取舍。

---

## 5. 布局：让浏览器算，而不是 JS 算

`packages/client/ui-layout/src/client/AppFrame.tsx:288-306`

```tsx
<div
  ref={frameRef}
  className={css.frame}
  style={{
    ...(windowsTitlebar ? { '--dsh-windows-sidebar-width': `${cols.sidebar}px` } : {}),
    gridTemplateColumns:
      `${cols.sidebar}px minmax(${cols.rightbar === 0 ? 0 : CENTER_MIN}px, 1fr) minmax(0px, ${rightbarMax}px)`,
  }}
  data-sidebar-collapsed={sidebarCollapsed || undefined}
  ...
```

这段样式背后的思考在 `AppFrame.tsx:262-268` 的注释里：

> The rendered template lets the grid solve the squeeze natively: the centre declares its protected minimum and the right column bids up to the clamped preference, so a window resize lands in the same layout pass as the frame edge. The JS solve lags the viewport by a ResizeObserver + rAF frame; when it priced the squeeze itself, the centre column absorbed each width change whole and was corrected two frames later — visible jitter.

翻译成人话：

- **错误做法**：JS 监听 resize → 计算三栏宽度 → setState → 重渲染。中间有 2 帧延迟，窗口拖边缘时中间列会先"吃掉"全部变化再被纠正，肉眼可见抖动。
- **DSH 做法**：把"中心列最小宽度"和"右栏最大宽度"写进 `minmax()`，让**浏览器布局引擎**在同一个 layout pass 里求解。JS 只决定**离散状态**（轨道在不在、折叠与否）和拖拽基准。

这是 CSS Grid 的一个高级用法：`minmax(320px, 1fr)` 表示"至少 320，剩余空间全给我"；右栏 `minmax(0px, 420px)` 表示"最多 420，可以从 0 开始收缩"。浏览器会按 fr 分配规则自动完成挤压顺序。

**可迁移结论**：能用 CSS 表达的约束，不要用 JS 表达。特别是窗口尺寸相关的。

---

## 6. 拖拽手柄：30 行解决 90% 的问题

`packages/client/ui-layout/src/client/AppFrame.tsx:86-103`

```tsx
const onPointerDown = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
  if (e.button !== 0 || capture.current !== null) return
  e.preventDefault()
  e.currentTarget.setPointerCapture(e.pointerId)
  capture.current = { element: e.currentTarget, id: e.pointerId }
  origin.current = e.clientX
  latest.current = e.clientX
  callbacks.current.onStart()
  setDragging(true)
}, [])
const onPointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
  if (capture.current?.id !== e.pointerId) return
  latest.current = e.clientX
  frame.current ??= requestAnimationFrame(() => {
    frame.current = null
    callbacks.current.onDrag(latest.current - origin.current)
  })
}, [])
```

四个细节，每一个都对应一类真实 bug：

| 细节 | 防的是什么 |
|---|---|
| `e.button !== 0` | 右键/中键误触发 |
| `setPointerCapture` | 鼠标移出手柄（甚至移出窗口）后事件丢失 |
| `onPointerCancel` + `onLostPointerCapture` | 系统手势、触摸中断后的状态残留 |
| `frame.current ??= rAF(...)` | 一次拖动触发上百次 `pointermove`，直接 setState 会掉帧；rAF 合并成每帧一次 |

拖拽基准的冻结在 `AppFrame.tsx:202-206`：

```ts
// The drag base is the rendered width captured at drag start (grabbing a
// concession-clamped panel must not jump back to the stored preference);
// it stays frozen for the whole gesture so dx deltas do not compound.
const sidebarBase = useRef(0)
```

**为什么必须冻结**：面板可能因为空间不足被"让步"压窄（比如存的是 320，实际渲染 280）。如果拖拽时用 `stored + dx`，第一次移动就会跳到 320——手感是"跳一下"。正确做法是 `renderedAtDragStart + dx`，整个手势期间基准不变。

另外注意 `data-dragging`（`AppFrame.tsx:304`）会暂停轨道过渡：拖动时若 grid 有 `transition`，列边缘会追着指针缓动，产生"拖不动"的错觉。

---

## 7. 主题投影：只回收自己写的东西

`packages/client/ui-layout/src/client/theme-presenter.ts:85-93`

```ts
for (const name of this.appliedTokens) body.style.removeProperty(name)
this.appliedTokens = []
for (const [name, value] of Object.entries(snapshot.active.tokens)) {
  body.style.setProperty(name, value)
  this.appliedTokens.push(name)
}
this.themeColorMeta.content = getComputedStyle(body).backgroundColor
if (!this.themeColorMeta.isConnected) document.head.append(this.themeColorMeta)
```

这个类的全部复杂度就在 `appliedTokens` 这个数组：

- 每次 apply 前，**先撤销上一次自己写的变量**，再写新的；
- 只撤销自己写过的名字，**外来的 inline style / 其他插件写的变量不受影响**；
- `dispose()` 时把写过的全部撤回，文档恢复到接手前的样子。

模块注释把这条原则写在第一段（`theme-presenter.ts:10-12`）：

> Pure DOM writes, no React involvement; the presenter only ever retracts what it wrote itself, so foreign attributes, metadata, and inline styles survive.

**为什么值得抄**：任何"全局副作用"组件（主题、字体、滚动锁、焦点陷阱）都应该遵循"只回收自己写的"，否则多实例或热重载时会互相踩踏。

`meta[name=theme-color]` 的处理也很细：先写 token，再用 `getComputedStyle(body).backgroundColor` 读回**实际计算颜色**，保证浏览器地址栏颜色与页面一致，而不是相信快照里的值。

---

## 8. 会话视图的组装点

`packages/client/ui-chat/src/client/chat/ChatView.tsx:215-225`

```ts
const scroll = useChatScroll({
  isOpen: openState === 'open',
  order, firstSeq, lastKey, running, loadingOlder, historyLoadStatus, hasMore, chatScroll,
  loadOlder, consumeOlder, loadThrough, deferCompletedTurns,
  lastIsUser: lastKey !== null && nodeStore.get(lastKey)?.kind === 'user',
  steeringId,
  submissionId: visibleSubmissions.at(-1)?.requestId ?? null,
  submissionSteers: visibleSubmissions.at(-1)?.placement === 'steering',
  loadedTurns: turnNavigationItems,
  transcriptView,
})
```

`ChatView` 本身几乎没有状态，它是一个**装配车间**：从 5 个 store 里取切片，喂给 `useChatScroll`，把返回的 ref 和回调接到 DOM 上。

注意传给滚动器的不是"节点数组"，而是**足够判断意图的元信息**：`lastKey` 是不是 user、有没有新提交、是不是 steering。滚动策略不该知道消息内容，只需要知道"用户刚发了东西"还是"服务端在流式追加"。

渲染主体（`ChatView.tsx:281-285`）：

```tsx
{renderSlot('conversation.chat.flow', {
  entries, pendingInputs, lastInputTurn, deferCollapse,
  cwd, openFile: requestOpenFile, inspectCall, forkAt, loadImage,
}, { hookContext: flowContext })}
```

`conversation.chat.flow` 是一个插槽，不是 `<ChatFlow/>`。这意味着"另一种 transcript 视图"（比如时间线、diff 视图）可以注册到同一个位置而不改这段代码。`hookContext` 是给插槽组件的额外运行时上下文（这里是动画句柄）。

---

## 9. 滚动策略的决策树

`packages/client/ui-chat/src/client/chat/use-chat-scroll.ts:70-109` 是整个聊天体验的心脏，建议对照原文件读。核心分支：

```ts
const ownInput = (current.lastIsUser && current.lastKey !== previous?.lastKey) || steeringInput || submissionInput
if (reading.pending && !ownInput) return
content.current.applied = current
if (current.isOpen && !content.current.opened) {
  content.current.opened = true
  navigation.reset()
  reading.restore()
  return
}
if (ownInput) {
  navigation.cancel()
  if (current.deferCompletedTurns && reading.followInputFold(true)) return
  const steering = steeringInput || (submissionInput && current.submissionSteers)
  reading.followTail(current.deferCompletedTurns && !steering ? 'smooth' : 'instant')
  return
}
if (navigation.contentCommitted()) {
  navigation.reconcile()
  return
}
```

把它画成决策树：

```
内容变化
├─ 首次打开？
│   ├─ 恢复上次阅读位置（reading.restore）→ 结束
├─ 是"自己刚发的输入"？
│   ├─ 取消历史导航
│   ├─ 若开启延迟折叠且能折叠 → 走折叠跟随
│   └─ 否则直接贴底（平滑或瞬时：steering 用瞬时）
├─ 历史加载刚落地？（contentCommitted）
│   └─ reconcile：按锚点对齐，不贴底
└─ 其他（流式追加）
    ├─ 之前就在跟随 → 继续贴底（可能走折叠跟随）
    └─ 否则 → reconcile（保持当前视口）
```

三个关键判断：

1. **`reading.pending && !ownInput` 直接 return**：读者正在阅读时，后台的流式追加**不触发任何滚动**。用户上滚一次，视图就纹丝不动。
2. **steering 用 `'instant'`**：用户"插话"时消息会落在运行中回合的上方，平滑滚动会让回显从动画中间穿过，看起来像错位。
3. **历史前插走 `reconcile` 而非 `followTail`**：加载更早的消息后，要按锚点补偿 `scrollTop`，绝不能跳到底部。

具体阈值在 `use-chat-reading.ts:7-8`：

```ts
const FOLLOW_THRESHOLD = 24
const SCROLL_SAMPLE_INTERVAL_MS = 500
```

24px 判定"是否在底部"，500ms 采样一次阅读位置。这两个数字没有魔法，但**必须存在**——没有阈值就会在像素级抖动，没有采样就会每个滚动事件都算一遍。

---

## 10. 服务端：一份注入表，两个渲染器

`packages/host/webserver/src/index.ts:3-9` 的模块注释：

> node:http route registration ... with optional gzip, index injection for the Peer a page speaks for, and one fallback seat. It serves no files; the composing application owns dist serving. Electron uses file:// plus IPC instead, and this package never prints the URL.

三句话定义了边界：**路由归我，静态归你，Electron 走别的路，我不打印 URL**。`web-app` 插件才负责打印带 token 的地址（`packages/bundle/web-app/src/index.ts:1-13`）。

注入表的设计（`injections.ts`）值得单独说：插件通过 `webserver/index-inject` 事件向一张 `IndexInjection[]` 表 push 行，行是**纯 JSON 可序列化数据**。服务端渲染时把行写进 HTML；worker 模式没有 HTML，就由 `apply-injections.ts` 直接执行同一张表。

> Rows execute strictly in table order, so a global row lands ...
> —— `packages/client/web/src/apply-injections.ts:1-5`

**一份数据两种消费方式**，避免了"浏览器能跑、worker 里缺东西"的经典分裂。代价是要为每种注入定义一个类型（`placement` 等），不能直接塞任意 HTML 字符串。

---

## 附：这份代码的注释风格

浏览源码时你会发现一个稳定习惯：

- 每个模块顶部一段 JSDoc，第一句说"它是什么"，第二句说"它不是什么 / 边界在哪"；
- 每个非显然的决策都有一句 `//` 解释**为什么**，而不是**是什么**（例如 `AppFrame.tsx:202-205` 解释拖拽基准）；
- 关键取舍会直接写出代价（例如 `ui-slots/index.ts` 里"两个重载是故意的重复"）。

这套注释本身就是可以借鉴的工程习惯：**代码里留"为什么"，文档里留"怎么用"。**
