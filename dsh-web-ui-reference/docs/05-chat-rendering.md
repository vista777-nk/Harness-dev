# 会话流渲染与滚动跟随：Turn、NodeKey 与尾部跟随

DSH 的对话流不是"一个大组件重渲染整段消息"。它先把 Session 事件折叠成**有序的稳定 key 列表**，再让每一行**只订阅自己那个 key**；滚动则是一个独立于 React 的像素状态机，用阈值和采样窗口判断"读者是否还在跟随尾部"。本文按数据模型 → 渲染管线 → 流式折叠 → 滚动 → 几何性能 → 待提交输入 → 交互细节 → 最小实现路线展开，目标是让读者能自己写出等价机制。

文中所有 `path:line` 相对 `source/`，源码版本 0.2.2-rc.5。

---

## 1. 数据模型：一个 Turn 里有什么，key 为什么稳定

### 1.1 三层结构

输入是 Session 事件窗口；中间是引擎维护的 Turn/Step 位置索引（`TurnLocation` / `StepLocation`，带 `status: 'open' | 'closed' | 'unknown'`，见 `packages/client/ui-conversation/src/client/contract/conversation.ts:104-113`）；输出是每个 target 自己的快照。

**Definition** 是每个业务节点一个小状态机：`match(event) → { id, role }`，`start/update → State`，`buildViewNode(context) → ConversationViewNode | null`（`packages/client/ui-conversation/src/client/contract/conversation.ts:213-273`）。引擎只做三件事：按 `(kind, id)` 归并事件、按 seq 升序喂给 Definition、把最终 Node 交给 target builder。

**Node** 是 target 无关的渲染单元：`{ key, kind, id, target, data }`（`packages/client/ui-conversation/src/client/contract/conversation.ts:140-146`）。Chat 的 Node 再加四个字段（`packages/client/ui-chat/src/client/contract/chat-nodes.ts:9-20`）：`anchorSeq` 是排序与历史前插的锚，`location` 让渲染层直接读到所属 Turn 的开关状态，`visibility` 允许"隐藏但保留 key"，`groupTree` 决定它落在 input/process/exchange 哪一层。

### 1.2 NodeKey 的稳定性

`NodeKey` 只是 branded string（`packages/client/ui-conversation/src/client/contract/groups.ts:7`）。真正的生成规则：

`packages/client/ui-conversation/src/client/contract/conversation.ts:341-343`
```ts
export function conversationContextKey(kind: string, id: string): string {
  return `${kind.length}:${kind}${id}`
}
```

两点：**key 由 (kind, 业务 id) 决定，不含数组下标、不含渲染顺序、不含 seq**；kind 长度前缀让不同 kind 的拼接不产生歧义（`a`+`bc` 与 `ab`+`c` 不会撞）。id 由 Definition 自己给，assistant 用 `${turn}:${step}`（`packages/client/ui-chat/src/client/conversation-nodes/assistant.ts:308`），于是同一 Step 的流式增量、终态消息、重试后重新出版都落在同一个 key 上。这就是 seat 的 React key 能稳定的原因（`packages/client/ui-chat/src/client/chat/render-entry.ts:10-16`）：流式增量、终态替换、同一 Step 内重试都复用同一个 key，React 不会重挂载这一行。

反例代价很直接：用 `seq` 或 index 做 key，一次 token 追加就会让 key 变化 → 整行重挂载 → 代码块高亮、折叠状态、选中文本全部丢失。

### 1.3 RenderEntry 与 grouped 视图

root 渲染序列不是 `NodeKey[]`，而是 `RenderEntry[]`：

`packages/client/ui-conversation/src/client/contract/groups.ts:12-26`
```ts
/** One whole Node or a renderer-owned part of that Node. */
export interface NodeReference {
  readonly kind: 'node'
  readonly key: NodeKey
  readonly groupPart?: string
}

/** Root-list reference to a separately observed group. */
export interface GroupReference {
  readonly kind: 'group'
  readonly key: GroupKey
}

/** The two supported root rendering positions. */
export type RenderEntry = NodeReference | GroupReference
```

- `node` 可带 `groupPart`：同一个 Assistant Node 拆成 reasoning 与 response 两半，各有独立 DOM 锚点。
- `group` 指向 `GroupSnapshot`，成员顺序在 group 里（`packages/client/ui-conversation/src/client/contract/groups.ts:29-33`）；`groupSource(key)` 让 group header 只订阅自己的数据（`packages/client/ui-conversation/src/client/contract/groups.ts:126-133`）。
- Group Store 安装时校验三件事：group 记录与 root 引用一一对应、被引用的 Node 必须存在、同一 Node 的渲染位置不能重叠（`packages/client/ui-conversation/src/client/conversation/group-store.ts:89`、`packages/client/ui-conversation/src/client/conversation/group-store.ts:119`、`packages/client/ui-conversation/src/client/conversation/group-store.ts:125`）。"一个 Node 渲染两次"是**会抛错的编程错误**，不是约定。

ChatView 的取法：有分组读分组，否则退回 `order`（`packages/client/ui-chat/src/client/chat/ChatView.tsx:82-84`）——分组是可选优化，不是渲染前提。

### 1.4 为什么渲染层只吃"有序 key + 按 key 订阅"

`ChatSnapshot` 的形状就是答案：`order: readonly string[]` 加 `nodes: ChatNodeStore`（`packages/client/ui-chat/src/client/contract/snapshot.ts:111-118`），而 store 的读法是 `source(key)`（`packages/client/ui-chat/src/client/contract/snapshot.ts:37`）。

- **source 身份稳定**：同一 key 返回 identity-stable observable（`packages/client/ui-chat/src/client/contract/snapshot.ts:33-39`），所以 hook 可以无条件订阅、不需要"订阅前先比较"。
- **发布按 key 增量**：builder 只把本事务变更过的 key 收进 `dirtyKeys`，提交时逐个 `source.publish()`（`packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts:249-260`）。一个 token 只唤醒一行。
- **快照引用可复用**：设计前提写在 records 文件头——每次发布替换顶层快照但保留未变子树，旧快照里的 stable store 仍是"活读者"（`packages/client/ui-conversation/src/client/contract/records.ts:1-3`）。

于是 seat 的写法极简（`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:55-59`）：`useChatNodeBottom(nodeKey)`、`useChatNode(nodeKey)`、`useChatNodeProcess(nodeKey)`，一个 seat 只碰 `nodeKey` 这一个 key。没有 context、没有全局选择器。

---

## 2. 渲染管线

```mermaid
flowchart TD
    A["Session 事件窗口"] --> B["Assembler: Definition.match/start/update"]
    B --> C["buildViewNode → ConversationViewNode"]
    C --> D["ChatSnapshotBuilder.replace/apply"]
    D --> E["ChatSnapshot: order + nodes.source(key)"]
    E --> F["GroupStore: entries(RenderEntry[])"]
    F --> G["ChatView.renderSlot('conversation.chat.flow')"]
    G --> H["ChatFlow: entry.kind 分发"]
    H --> I["ChatNodeSeat: renderSlot('conversation.chat.node', entryKey=kind)"]
    I --> J["NodeView → MarkdownText → renderCode"]
    J --> K["renderSlot('conversation.chat.markdown.fence', entryKey=lang)"]
```

### 2.1 入口：ChatView 只做组装

351 行的 `ChatView` 里真正"渲染"的东西屈指可数：TurnNavigator、滚动容器、history 控件、Markdown delegate provider、flow 插槽、text-interaction surface、turn spacer、回到底部按钮（`packages/client/ui-chat/src/client/chat/ChatView.tsx:231-323`）。

flow 插槽用 `hookContext` 传 motion 而不是 props：

`packages/client/ui-chat/src/client/chat/ChatView.tsx:281-284`
```tsx
              {renderSlot('conversation.chat.flow', {
                entries, pendingInputs, lastInputTurn, deferCollapse,
                cwd, openFile: requestOpenFile, inspectCall, forkAt, loadImage,
              }, { hookContext: flowContext })}
```

因为需要 motion 的不是行组件，而是插槽里的 hook 工厂（`CHAT_FLOW_INJECT`，`packages/client/ui-chat/src/client/apply.ts:56-65`）。`flowContext` 只是 `{ motion: scroll.motion }`（`packages/client/ui-chat/src/client/chat/ChatView.tsx:229`）。

### 2.2 ChatFlow：按 entry.kind 分发，且不产生 DOM 父节点

`packages/client/ui-chat/src/client/chat/ChatFlow.tsx:52-63`
```tsx
  const rows = entries.map((entry) => {
    switch (entry.kind) {
      case 'node':
        return <ChatNodeSeat {...seatProps} key={chatRenderKey(entry)} nodeKey={entry.key}
          {...entry.groupPart === undefined ? {} : { groupPart: entry.groupPart }} />
      case 'group':
        return <ChatGroupSeat {...seatProps} key={chatRenderKey(entry)} groupKey={entry.key}
          useChatGroup={useChatGroup} useGroupHeaderAction={useGroupHeaderAction} />
      default:
        return assertNever(entry)
    }
  })
```

返回值是一个数组（`[...rows, ...leadingRows, ...openingRows, ...status, ...pendingRows]`，`packages/client/ui-chat/src/client/chat/ChatFlow.tsx:94-99`），注释明确写 "without adding a DOM parent or changing keyed row positions"（`packages/client/ui-chat/src/client/chat/ChatFlow.tsx:25`）。原因在滚动层：几何测量用 `column > :scope > 行` 的直接子元素（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:466`、`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:509`、`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:743`），多包一层 div 会让所有 `:scope >` 选择器失效。

### 2.3 ChatNodeSeat：keyed 分发与 DOM 契约

seat 是一个带 `data-chat-*` 的 div，并把 node 交给 keyed 插槽 `conversation.chat.node`，`entryKey` 就是 `node.kind`，无注册项时渲染 JsonBlock fallback（`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:152-177`）。kind 注册表集中在 `register-node-renderers.ts`（user/steering/context/turn-trigger/system-prompt/assistant-step/command/manual-compaction/compaction/model-retry/turn-error/turn-max-tokens/turn-process/turn-tail/unknown），且任何插件都能扩展：ui-user-questions 注册 `question-reply`，ui-workflow-run 注册 `workflow-run`（`packages/client/ui-user-questions/src/client/question-reply.ts:37-40`；`packages/client/ui-workflow-run/src/client/workflow-definition.ts:37-42`）。

这些 data 属性是跨层契约，改动前必须知道谁在读：

| 属性 | 读取方 | 用途 |
|---|---|---|
| `data-chat-anchor-key` | `capturePosition` / `anchor`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:669-678`、`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:720-725`） | 语义滚动位置的定位键 |
| `data-chat-flow-kind` | 同上，排除 `turn-process`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:697`、`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:707`） | Turn 控件会随历史加载移位，不能当锚 |
| `data-chat-turn` | `readVisibleTurn`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:752-755`）、`scrollToTurnAtOrAfter`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:781-783`） | 当前阅读轮次 |
| `data-chat-paging-anchor` | `pagingAnchor`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:817-821`） | 历史分页的保持锚 |
| `data-chat-motion` | `motionEnabled`（`packages/client/ui-chat/src/client/chat/flow-motion.ts:96-99`） | 是否允许折叠动画 |
| `data-chat-node-key` | `anchor(key, 'node')` 的兜底（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:674`） | groupPart 拆分时回到原 Node |

### 2.4 Markdown：delegate + 按语言 keyed 的 fence

`ChatView` 在外层套 `MarkdownDelegateProvider`，传 `renderCode`（`packages/client/ui-chat/src/client/chat/ChatView.tsx:274-280`、`packages/client/ui-chat/src/client/chat/ChatView.tsx:114-119`）。`MarkdownText` 对每个"有语言且非空"的 fence 调用 delegate 的 `renderCode({ lang, code, streaming, meta })`（`packages/client/ui-primitives/src/markdown/render.tsx:458-461`）；ChatView 用它 `renderSlot('conversation.chat.markdown.fence', fence, { entryKey: fence.lang, children: <FenceCodeBlock ... /> })`。

槽是 `hoc` 类型（`packages/client/ui-chat/src/client/contract/slots.ts:433`）：层可以包裹 `children`（装饰）也可以忽略它（替换）。官方只注册 `math` / `diff` / `patch` 三层（`packages/client/ui-chat/src/client/fence/register.ts:13-22`），其余语言自动退回纯代码块。取舍是：**围栏按语言分发，而不是按"是不是 diff"硬编码**，新语言只是一个注册项；`streaming` 标志让层自行决定"流式期间是否只显示源码"。

### 2.5 工具卡片与等待态

- tool-call 行是 keyed 的 `tool.call.toolview`，entryKey 是 wire 上的工具名，未命中的名字落到 `GenericToolCard`（`packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:53-56`、`packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:120`；槽声明见 `packages/client/ui-tool/src/client/contract/slots.ts:20-26`）。
- 问题/审批**不占 flow 卡片**：它们注册到 `conversation.composer` 这条 chain 插槽，直接接管输入框（`packages/client/ui-user-questions/src/client/index.ts:382-392`；`packages/client/ui-approval/src/client/index.ts:97-104`）。`packages/client/ui-chat/src/client/chat/ChatView.tsx:293-295` 的注释说明了原因：两个面板都会接管 composer，flow 里再放占位卡就是同一等待的重复渲染。

---

## 3. 流式与折叠

### 3.1 发布节奏由 Definition 声明

`packages/client/ui-chat/src/client/conversation-nodes/assistant.ts:332-337`
```ts
  publication: (match) => {
    if (match.event.type === 'step/start') return 'none'
    if (match.event.type !== 'assistant/live-chunk') return 'immediate'
    const type = match.event.data.chunk.type
    return type === 'usage' || type === 'finish' ? 'none' : 'animation-frame'
  },
```

`animation-frame`（`packages/client/ui-conversation/src/client/contract/conversation.ts:199-200`）意味着"合并到动画帧再发布"，而 usage/finish 不改可见内容，连一帧都不发。**token 级节流不是渲染层做的，是 Definition 的发布声明**——这一点决定了 `ChatNodeSeat` 可以完全 naive 地渲染。

### 3.2 running 时保持展开

三层叠加（`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:61-66`）：`liveProcess`（Turn 未关 → 永远展开，且 `setOpen` 被禁用，`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:67-71`）、`interleavedInput`（Turn 中夹了用户输入，整 Turn 折叠会藏掉上下文）、`turnProcessAlwaysOpen(node)`（open/aborted/interrupted/error 不折叠，`packages/client/ui-chat/src/client/contract/turn-process.ts:53-58`）。三者都不满足时才去读用户手动的 disclosure store（`packages/client/ui-chat/src/client/stores.ts:32-42`）。

### 3.3 延迟折叠：collapseTiming = 'next-input'

- 设置只有两个值 `completion` / `next-input`（`packages/client/ui-chat/src/chat-settings.ts:15-18`）。
- `deferCompletedTurns = policy.collapseTiming === 'next-input'`（`packages/client/ui-chat/src/client/chat/ChatView.tsx:86`）。
- 再与"当前是否已有 transcript 位置的待提交输入"相与得到 `deferCollapse`（`packages/client/ui-chat/src/client/chat/ChatView.tsx:206-207`）：一旦下一条输入出现（哪怕还只是本地回声），推迟就结束，上一个已完成 Turn 立刻折起——这就是 next-input 的字面语义。
- 生效方式是把 `defaultOpen` 传进 store 解析：`bottom === true && deferCollapse`（`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:61-62`），语义是"最新一轮已完成 Turn 默认展开；下一条输入到来后它不再是最新一轮"（`packages/client/ui-chat/src/client/stores.ts:32-35` 注释）。**没有"何时折叠"的定时器**，折叠时机由数据驱动。
- 手动选择优先于默认：stored 命中且 `answerStep` 匹配时以用户为准（`packages/client/ui-chat/src/client/stores.ts:36-42`）。

### 3.4 MOTION_TAIL_MS=800 与 data-chat-motion

`data-chat-motion` 是"允许动画"的总开关，表达式见 `packages/client/ui-chat/src/client/chat/ChatView.tsx:245-246`（`deferCompletedTurns && initialized && (running || motionTail || pendingInputs.length > 0)`）。`motionEnabled` 先看祖先有没有这个属性（`packages/client/ui-chat/src/client/chat/flow-motion.ts:96-99`），没有就直接 commit。因此默认的 completion 折叠走**瞬时隐藏 + 滚动补偿**，只有 next-input 模式才有动画。

`motionTail` 在 running 结束后继续为 true 800ms（`packages/client/ui-chat/src/client/chat/ChatView.tsx:57`、`packages/client/ui-chat/src/client/chat/ChatView.tsx:122-134`），覆盖"running 位先清、Turn 关闭事件后到"的空窗，让最后一批行仍能启动并跑完折叠（50ms 延迟 + 110ms 高度 + 70ms 淡出，`packages/client/ui-chat/src/client/chat/flow-motion.ts:10-13`）。同一提交里所有闭合行与滚动位置由同一个 batch 驱动（微任务 flush，`packages/client/ui-chat/src/client/chat/flow-motion.ts:331-338`；驱动器在 `packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:261-454`），因此不会"先塌行、再追滚动"双跳。

---

## 4. 滚动跟随（重点）

### 4.1 两个阈值 + 一个采样窗口

`FOLLOW_THRESHOLD = 24`，`SCROLL_SAMPLE_INTERVAL_MS = 500`（`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:7-8`）。传给控制器的阈值是 `FOLLOW_THRESHOLD + 1`（`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:277`），`nearBottom` 用 `<=`（`packages/client/ui-chat/src/client/chat/use-scroll-follow.ts:67`）→ 离底 25px 内仍算跟随。

松开与吸附不对称：滚到离底 <1px 立即重新跟随并同步状态；否则只挂一个 500ms 的采样定时器：

`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:159-169`
```ts
  readonly onScroll = (scroll: ViewportScroll): void => {
    // Native follow animation progress is not reader movement; scrollend settles it.
    if (this.follow.animating) return
    if ((!scroll.movedByReader && this.state.followingTail)
      || (scroll.movedByReader && Math.abs(scroll.metrics.top - scroll.metrics.floor) < 1)) {
      this.followTail()
      this.sampled?.({ position: null, movedByReader: scroll.movedByReader, followingTail: true })
      return
    }
    this.sampleTimer ??= window.setTimeout(this.flushSample, SCROLL_SAMPLE_INTERVAL_MS)
  }
```

25px 松开 / 1px 吸附构成滞回：手指轻微抖动不会反复切换 `followingTail`，而"真的滚回底部"能瞬时恢复。

### 4.2 采样窗口同时是手势保护期

`sampleTimer !== null` 时 `reading.pending === true`（`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:44`），于是 `processContent` 在 pending 且非自己输入时直接 return（`packages/client/ui-chat/src/client/chat/use-chat-scroll.ts:79`），`onResize` 在 pending 时也 return（`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:193-197`）。含义：用户刚滚了一下、还没采样完，内容再长也不许把他拽回底部。**这 500ms 既限流又保护手势**。

### 4.3 "谁的滚动"：归因

`readScroll()` 把当前 `scrollTop` 与上次被确认的位置比较，差异 >0.5 才算 `movedByReader`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:654-661`）。本端写入（`jump` / `toBottom` / `write`）会同时更新 `observation.top`（`packages/client/ui-chat/src/client/chat/use-scroll-follow.ts:116-126`；`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:961-980`），所以**代码自己滚的不算读者滚动**。`ScrollFollow.sample` 只在非动画且 `movedByReader` 时改写 `following`（`packages/client/ui-chat/src/client/chat/use-scroll-follow.ts:90-95`）；原生平滑动画的中间帧不算读者移动，由 `scrollend` 的 `settle` 结算（`packages/client/ui-chat/src/client/chat/use-scroll-follow.ts:102-107`）。

### 4.4 DOM 契约与回到底部

`data-chat-following-tail` 挂在 `.root` 上（`packages/client/ui-chat/src/client/chat/ChatView.tsx:242`），唯一的 CSS 用途是关掉原生滚动锚定（`packages/client/ui-chat/src/client/chat/ChatView.module.css:45-48`）。因为跟随时位置由 JS 每帧决定，浏览器锚定再插一脚就会互相打架。

按钮按 `!followingTail` 条件渲染（`packages/client/ui-chat/src/client/chat/ChatView.tsx:301-312`），`returnToBottom` 只做三件事：取消待定 fold、取消导航、`followTail()`（`packages/client/ui-chat/src/client/chat/use-chat-scroll.ts:193-197`）。它**只恢复外层**：每个展开的 group 有独立的 `ScrollFollow`（`packages/client/ui-chat/src/client/chat/use-process-scroll.ts:26`）。

### 4.5 历史前插：先分类，再补偿

历史页到达并提交后，先决定用哪种消费方式（8 选 1）：

`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:1019-1030`
```ts
  historyConsumption(): 'motion' | 'touch' | 'pointer' | 'inner-scroll' | 'unavailable' | 'native' | 'preserve' | 'prepend' {
    const elements = this.elements
    if (elements === null) return 'unavailable'
    if (this.historyTouch) return 'touch'
    if (this.historyScrolling.size > 0
      && (this.historyScrolling.size !== 1 || !this.historyScrolling.has(elements.scroller))) return 'inner-scroll'
    if (this.motion.active() || this.reader?.follow.animating) return 'motion'
    if (this.historyPointer) return 'pointer'
    if (this.historyScrolling.size === 0) return elements.scroller.scrollTop <= 0.5 ? 'prepend' : 'preserve'
    if (this.preserving || typeof CSS === 'undefined' || !CSS.supports('overflow-anchor', 'auto')) return 'unavailable'
    return elements.scroller.scrollTop <= 0.5 ? 'prepend' : 'native'
  }
```

- `prepend`：只在 `scrollTop <= 0.5` 时用；`beginHistoryPrepend` 抓一个顶部 anchor（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:1036-1040`），提交后 `finishHistoryPrepend` 做**一次性**补偿并立刻释放所有权（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:1049-1054`）。
- `preserve`：不在顶部时抓语义位置持续补偿（`beginPreserving` → `preserve` → `stopPreserving`，`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:827-878`）。
- `native`：交给浏览器 `overflow-anchor`。
- `motion` / `pointer` / `touch` / `inner-scroll`：现在不适合动，等下一次 `history` 事件重试。

时序写死在组合层的 layout effect 里：`updateTurns → finishHistoryPrepend → reading.preservePosition → invalidate → reclaimBelow → processContent`（`packages/client/ui-chat/src/client/chat/use-chat-scroll.ts:162-172`）。**测量必须发生在 React 提交之后、浏览器绘制之前**，否则拿到的还是旧布局。

补偿目标是语义位置而不是像素：`ChatScrollPosition { anchorKey, anchorTop, scrollTop }`（`packages/client/ui-chat/src/client/contract/slots.ts:309-312`），先按 `anchorKey` 找 DOM 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:669-678`），找不到才退回 `scrollTop`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:793-798`）。会话记忆就是一个 `Map<SessionId, ChatScrollPosition>`（`packages/client/ui-chat/src/client/apply.ts:143`、`packages/client/ui-chat/src/client/apply.ts:297-303`）。

### 4.6 为什么拆成 viewport / reading / navigation 三层

| 层 | 文件 | 知道什么 | 不知道什么 |
|---|---|---|---|
| viewport | `use-chat-viewport.ts` | DOM、元素、ResizeObserver、scrollTop、anchor 查询 | 跟随意图、历史加载 |
| reading | `use-chat-reading.ts` | 跟随意图、采样、位置保存与恢复 | DOM 细节（只调 viewport 方法） |
| navigation | `use-chat-navigation.ts` | 历史状态机、turn jump、busy 状态 | 任何 DOM 测量 |

组合层 `use-chat-scroll.ts` 只写顺序与优先级。好处是可测可换：viewport 可以整体换成虚拟列表实现而不动跟随策略；阈值可以单独调；8 态消费决策不依赖浏览器 API。代价是**同一个提交要跨三个对象的 layout effect 才能落地**，任何一处顺序错都表现为"偶发跳一下"。

---

## 5. 几何与性能

### 5.1 turn spacer：预留而不是立刻收缩

`<div data-chat-turn-spacer>` 是 column 之后的 0 高元素（`packages/client/ui-chat/src/client/chat/ChatView.tsx:298`；`packages/client/ui-chat/src/client/chat/ChatView.module.css:108-110`），高度由 `setSpacer` 写入（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:221-226`）。它存在的唯一理由是折叠或"内容不足以填满视口"时需要一段**可回收的下方空间**，让阅读位置不被 clamp。

回收规则（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:617-627`）：fold 进行中不回收；读者移动过（`movedByReader`）不回收——先回收可能把读者的移动误判成布局 clamp；只回收"去掉后仍不会 clamp"的部分：`min(current, top - floorWithoutSpacer)`。显示模式变化直接清零（`resetBelow`，`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:607-611`）。

### 5.2 一次瞬时折叠怎么不跳

默认（completion）折叠没有动画，靠测量补偿：`measureClosing` 在折叠发生时记下第一可见行及其"距内容末尾的距离"（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:497-558`），`keepAboveClosing` 在同一个 ResizeObserver 回调里（layout 之后、paint 之前）把这一行钉回原屏幕位置，缺口用 spacer 补、最多补半屏（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:575-604`）。测量只被"发生折叠的那一帧"消费，否则在两帧后丢弃（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:549-557`）。

### 5.3 观察与合帧

ResizeObserver 观察 `column`（内容）、`scroller`（视口）、composer（底部遮挡），**先读后写**（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:134-150`，注释在 `packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:137-140`）。合帧点有三处：`refreshActiveTurn` 的 rAF 探针（`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:206-208`）、历史检查的 rAF（`packages/client/ui-chat/src/client/chat/use-chat-navigation.ts:134-143`）、fold batch 的 rAF tick（`packages/client/ui-chat/src/client/chat/flow-motion.ts:268-302`）。

大列表操作全部走二分：可见 Turn（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:735-759`）、捕获位置（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:710-719`）、fold 参考行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:461-484`）、closing 锚点（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:514-528`）。它们都依赖"行是 column 的直接子元素且按文档序"这个前提——也是 ChatFlow 不加 DOM 包裹的原因。

### 5.4 1130 行的代价

`use-chat-viewport.ts` 一个类扛了 19 个可变字段（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:78-102`）和至少 4 套并行状态：`closing`（瞬时折叠测量）、`paging`（持续位置保持）、`historyPrepend`（一次性前插补偿）、`tailRequested/tailInput/retarget`（fold 落点）。方法级体量：`attach/detach` 约 77 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:117-193`）、`foldDriver` 约 190 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:261-454`）、阅读与折叠几何约 165 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:461-627`）、paging 约 130 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:800-931`）、history 约 75 行（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:982-1054`）。

这些状态**互相读取**：`keepAboveClosing` 要求 `paging === null && !motion.foldActive()`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:581-582`），`foldDriver.begin` 要求 `!reader.pending()`（`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:309`）。组合数不是线性增长的，多数 bug 只在"历史前插 + 正在折叠 + 用户刚好滚了一下"这种三重叠时出现。所以这里的复杂度不是"读起来累"，而是**测试矩阵不可枚举**；照抄结构而不照抄测试，半年后会失去修改能力。

---

## 6. 待提交输入：本地回声与 durable 节点去重

两条来源：一是 `Session.pendingSubmissions`，本端提交后立刻出现的回声，带 `requestId` 与 `placement: 'transcript' | 'queued' | 'steering'`（`packages/api/session-controller/src/client/contract/snapshot.ts:38`、`packages/api/session-controller/src/client/contract/snapshot.ts:43-56`）；二是 Inbox 的 `next-step` steering，Host 已接受但 durable 消息尚未落地（`packages/client/ui-chat/src/client/chat/ChatView.tsx:176-179`）。

去重的关键在 **rpcId 回传**：durable 的 `user/message` 会在 `source.rpcId` 里原样带回提交时的 prompt RPC id（`packages/api/session-controller/src/client/contract/snapshot.ts:43-49` 的注释）。

`packages/client/ui-chat/src/client/chat/ChatView.tsx:42-49`
```ts
  for (const key of order) {
    const node = nodes.get(key)
    if (node === undefined || !isAtOrOutside(node, 'input')) continue
    if (node.location.kind === 'turn' || node.location.kind === 'step') lastInputTurn = node.location.turn.turn
    const data: unknown = node.data
    const source = typeof data === 'object' && data !== null && 'source' in data ? data.source : undefined
    if (typeof source === 'object' && source !== null && 'kind' in source && source.kind === 'user'
      && 'rpcId' in source && typeof source.rpcId === 'string') observed.add(source.rpcId)
```

三件事一起做：只扫 groupTree 在 input 或其外层的节点、收集 rpcId、顺带记下最后一个输入所属 Turn。`order` 变化时重算（依赖数组见 `packages/client/ui-chat/src/client/chat/ChatView.tsx:190`），因为 durable 消息只会 append，append 一定换 order 数组引用。

过滤规则只有两条（`packages/client/ui-chat/src/client/chat/ChatView.tsx:187-189`）：`placement !== 'queued'`（排队到下一 Turn，不属于当前 transcript，永远不进 flow）且 `!observed.rpcIds.has(requestId)`。随后 inbox 与本地用 rpcId 对齐：本地有对应项就用本地的（保留时间与附件），inbox 已被本地认领但本地气泡已退休的用 `localIds` 抑制（`packages/client/ui-chat/src/client/chat/ChatView.tsx:191-205`），避免"气泡消失又出现"。

最后是排位：ChatFlow 把待提交气泡切成 `leading`（status 之前）、`opening`（下一 Turn 的开场）、`pending`（status 之后）三段，并在同一个 keyed 列表里插入 RunningStatus（`packages/client/ui-chat/src/client/chat/ChatFlow.tsx:69-99`），保证 React 不移动 status 的 DOM 节点。推论：**本地回声必须与 durable 行长一致**（`packages/client/ui-chat/src/client/chat/MessageItem.tsx:194` 的注释），否则去重瞬间会有可见跳变。

---

## 7. 可访问性与交互细节

- **轮次导轨**：`nav` 带 `aria-label`（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:237`），每个 mark 是 `<button>`，带 `aria-label`（"跳到第 N 轮 / 先加载再跳"，`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:66-69`）、`aria-current`（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:70`）、`aria-busy`（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:71`）、`aria-describedby` 指向预览 tooltip（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:72`）。虚拟化用固定 10px 间距（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:29`）+ `overscan: 3` 与焦点邻域扩展（`packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:165-176`）。可用宽度 ≤900px 时隐藏，判据是容器查询而非视口宽度（`packages/client/ui-chat/src/client/chat/TurnNavigator.module.css:207-211`）。
- **折叠控件**：group 头 `aria-expanded` + `aria-controls`（`packages/client/ui-chat/src/client/chat/ChatGroupSeat.tsx:117`）；Turn 级控件不可折叠时用 `disabled` 而不是隐藏（`packages/client/ui-chat/src/client/chat/TurnProcessNodeView.tsx:45-46`），并配一个 `role="status"` 的视觉隐藏播报（`packages/client/ui-chat/src/client/chat/TurnProcessNodeView.tsx:36`）。
- **运行状态**：`role="status" aria-live="polite"` 只播报一次"deep diving"，时长不逐秒播报（`packages/client/ui-chat/src/client/chat/RunningStatus.tsx:39`）。
- **文本选择工具条**：surface 挂在 column 内的绝对定位容器上（`packages/client/ui-chat/src/client/chat/ChatView.tsx:286-291`），但只有插件 `onInteraction` 调用 `open()` 后才轮到它渲染（`packages/client/ui-conversation/src/client/conversation/interaction-registry.ts:27-40`）。合法性校验包括：源元素仍在 DOM、祖先没有 hidden/inert/display:none、当前选区仍在源元素内且文本一致（`packages/client/ui-chat/src/client/chat/text-interaction.ts:38-50`）——选区被任何东西改掉，工具条自动消失。可选中区域由 `data-text-interaction-source` 标注（`packages/client/ui-primitives/src/markdown/MarkdownText.tsx:215`；`packages/client/ui-chat/src/client/chat/UserContent.tsx:47`），复制走原生 `copy` 事件把 KaTeX 投影成 TeX（`packages/client/ui-primitives/src/markdown/MarkdownText.tsx:217`）。
- **右键菜单**：Markdown 菜单不直接吃 DOM 事件，而是把目标规约成 `MarkdownMenuTarget`（file/url/image），ChatView 在 `getMarkdownTriggerProps` 里补 `sessionId`、把路径解析成绝对路径（`packages/client/ui-chat/src/client/chat/ChatView.tsx:70-80`）。菜单项拿到的永远是业务目标，不是某个 `<a>`。
- **复制与分叉**：共用一条 icon 行（`packages/client/ui-chat/src/client/chat/MessageIconActions.tsx:66-90`）；分叉不可用时用 `aria-disabled` + 视觉隐藏的原因文本，而不是原生 `disabled`（注释 `packages/client/ui-chat/src/client/chat/MessageIconActions.tsx:68`），因为禁用按钮收不到 Tooltip 需要的 hover/focus。

---

## 8. 自研 Harness 的最小实现路线

按"拿到的体验 / 花的复杂度"排序，前四件必须做对，随后两件决定可扩展性，最后两件是顺滑度。

| 优先级 | 做什么 | 为什么不能省 | 参考实现 |
|---|---|---|---|
| P0 | 稳定 key + 每行独立订阅 | 否则流式每 token 重渲染整段 | `packages/client/ui-conversation/src/client/contract/groups.ts:7`、`packages/client/ui-chat/src/client/contract/snapshot.ts:37`、`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:55-59` |
| P0 | `order: string[]` + 按 key 读节点 | 渲染层只依赖顺序，不依赖数据形状 | `packages/client/ui-chat/src/client/contract/snapshot.ts:111-118` |
| P0 | 尾部跟随：1px 吸附 / 25px 松开 / 采样窗口 | 用户 90% 时间在尾部，对抖动最敏感 | `packages/client/ui-chat/src/client/chat/use-chat-reading.ts:7-8`、`packages/client/ui-chat/src/client/chat/use-chat-reading.ts:159-169` |
| P0 | 历史前插的 anchor 补偿 | 没有它，每次加载历史都跳回顶部 | `packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:1036-1054` |
| P1 | keyed 分发（node.kind / fence lang / tool name） | 三处 keyed 就够覆盖扩展需求 | `packages/client/ui-chat/src/client/chat/register-node-renderers.ts:27-100`、`packages/client/ui-chat/src/client/chat/ChatView.tsx:114-119` |
| P1 | running 强制展开 + next-input 延迟折叠 | 折叠时机是数据驱动，不需要定时器 | `packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:61-66`、`packages/client/ui-chat/src/client/stores.ts:32-42` |
| P2 | 折叠动画同帧驱动 + spacer 回收 | 只影响顺滑感，不影响正确性 | `packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:261-454`、`packages/client/ui-chat/src/client/chat/use-chat-viewport.ts:617-627` |
| P2 | 轮次导轨虚拟化 | 轮次少时普通列表足够 | `packages/client/ui-chat/src/client/chat/TurnNavigator.tsx:165-176` |

明确建议先砍掉的东西（按"砍了最不疼"排序）：

1. **fold 的同帧 batch**：先用 CSS transition + `hidden`，接受折叠时的一次位置跳变；真的有人抱怨再上帧时钟。
2. **fold room / spacer 回收**：先恒为 0，靠 `overflow-anchor: none` 与跟随兜底。
3. **`measureClosing` / `keepAboveClosing`**：像素级补偿，成本极高，收益只在"跟随时折叠"一种场景。
4. **text-interaction 插件面**：先只做"复制选区"，插件注册表等第二个消费者出现再抽。
5. **Inbox 合并**：先只渲染 `pendingSubmissions`；重复气泡的概率远低于实现成本，等出现"Host 已接收但未落地"的空窗再补。
6. **8 态历史消费**：先只做 `prepend`（在顶部）与 `preserve`（不在顶部），其余情况等下一次事件重试。

一个可执行的落地顺序：先把 §1 的模型抄对（key 由业务 id 生成、Node 自带 `anchorSeq` / `location`），再做 §4 的跟随与补偿，最后才做折叠动画。顺序反过来的典型症状是：动画很顺，但每次历史加载、每次窗口 resize 都把读者甩回底部——那 80% 的体验其实来自前面那些"不跳"。
