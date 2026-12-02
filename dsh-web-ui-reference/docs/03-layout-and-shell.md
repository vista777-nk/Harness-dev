# 三栏外壳：把挤压求解交给浏览器

DSH 的 Web UI 外壳只有 1068 行 TypeScript（`ui-layout` 包全部客户端文件），却要同时处理三列宽度、拖拽改宽、多段响应式、抽屉、macOS/Windows 两套窗口 chrome、右栏的三种呈现，以及一个 5400 行的停靠引擎的接入。这一篇讲复杂度被放在了哪里，哪些地方是刻意不做的。

文中所有 `path:line` 都相对于 `source/`；同一节里后续出现的短文件名（如 `AppFrame.tsx:269`）指该节前文给出的完整路径。为控制行宽，`AppFrame.tsx`、`AppFrame.module.css`、`columns.ts`、`stores.ts`、`service.ts` 均指 `packages/client/ui-layout/src/client/` 下的同名文件；`ui-xxx/...` 指 `packages/client/` 下的路径，`engine/*.ts`、`contract/*.ts` 指 `packages/client/ui-dockkit/src/` 下的路径。

---

## 1. 三栏网格：JS 只决定离散量

根节点是一个 CSS Grid，模板在每次 render 时拼出来：

`packages/client/ui-layout/src/client/AppFrame.tsx:295–296`

```tsx
gridTemplateColumns:
  `${cols.sidebar}px minmax(${cols.rightbar === 0 ? 0 : CENTER_MIN}px, 1fr) minmax(0px, ${rightbarMax}px)`,
```

三个刻意的选择：中栏用 `minmax(400px, 1fr)` 而不是 `1fr`，窗口变窄时浏览器在同一个布局帧里就把中栏停到 400px；右栏上界是 `clampWidth(rightbarPreference, RIGHTBAR_MIN, viewport * RIGHTBAR_MAX_RATIO)`（`AppFrame.tsx:269`），即"最多能要这么多，剩下的你和中栏分"；右栏下界是 0，关掉时 `rightbarMax = 0`，它无条件收缩而不会挤爆中栏。

### 为什么不 JS 全量计算

`packages/client/ui-layout/src/client/AppFrame.tsx:262–268`

```tsx
// The rendered template lets the grid solve the squeeze natively: the centre
// declares its protected minimum and the right column bids up to the clamped
// preference, so a window resize lands in the same layout pass as the frame
// edge. The JS solve lags the viewport by a ResizeObserver + rAF frame; when
// it priced the squeeze itself, the centre column absorbed each width change
// whole and was corrected two frames later — visible jitter. cols keeps only
// the discrete decisions (track present, collapse state) and the drag base.
```

因果链是：视口宽度由 `ResizeObserver` 观测，回调里再套一层 `requestAnimationFrame` 才写 store（`AppFrame.tsx:144–168`），所以 JS 看到的宽度天生晚 1–2 帧。若由 JS 决定"中栏先让 40px"，每一帧窗口拖动中栏都会先按旧宽度吃掉全部变化、两帧后被纠正——肉眼可见的抖动。让 CSS 算，浏览器在同一次布局里就得到最终尺寸，因为"谁让多少"被编码进了 `minmax()`，不是编码进 if/else。

于是 `cols` 只承担三类**离散**职责：轨道在不在（`cols.rightbar === 0`）、折叠状态、拖拽基准。

代价是一帧要算两遍。`packages/client/ui-layout/src/client/AppFrame.tsx:194–196`

```tsx
const cols = computeColumns(
  viewport, drawer ? 0 : sidebarPreference, layoutInfo.rightbarTrack ? rightbarPreference : 0, collapsedWidth, centeredSidebar,
)
```

同一帧上一行还有一次 `normal` 的求解（`AppFrame.tsx:191–193`），差别只在右栏输入：`normal` 用宽度偏好，`cols` 用是否保留轨道。

| 变量 | 回答的问题 | 消费方 |
|---|---|---|
| `normal` | 右栏面板**画多宽**（与是否占轨道无关） | `rightbar` 插槽的 `width`、拖拽基准、手柄位置 |
| `cols` | 中栏**让出多少**（轨道实际占比） | `gridTemplateColumns` |

分开的原因：全屏时面板盖住视口，但仍可选择"保留底下那条轨道"，此时轨道宽度与面板宽度必须能各自独立。`normal` 的第一个参数还顺手解决了"开面板前先按折叠左栏算一次放不放得下"——注释："Eligibility must include that space before the occupant's first shown report arrives"（`AppFrame.tsx:189–190`）。

---

## 2. columns.ts：谁先让、谁不让

`packages/client/ui-layout/src/client/columns.ts:55–64`

```ts
export function computeColumns(
  viewport: number, sidebar: number, rightbar: number, collapsedWidth = SIDEBAR_COLLAPSED, centeredSidebar = false,
): Columns {
  const s = sidebar === 0 ? collapsedWidth : centeredSidebar ? viewport / 2 : clampWidth(sidebar, SIDEBAR_MIN, SIDEBAR_MAX)
  const available = viewport - s - CENTER_MIN
  const r = rightbar === 0 || available < RIGHTBAR_MIN
    ? 0
    : Math.min(available, clampWidth(rightbar, RIGHTBAR_MIN, viewport * RIGHTBAR_MAX_RATIO))
  return { sidebar: s, center: Math.max(0, viewport - s - r), rightbar: r }
}
```

让步顺序写死在三元里：

1. **左栏从不让**。文件头："The sidebar never concedes here; AppFrame supplies its effective preference after responsive collapse."（`columns.ts:3–4`）。左栏的让步是 AppFrame 用折叠/抽屉这种离散切换实现的，宽度契约本身不变。
2. **右栏先缩到 300，再整个消失**。`available = viewport - 左栏 - 400`；低于 300 时 `r = 0`。`Math.min(available, …)` 保证右栏绝不侵占中栏的 400px。
3. **中栏最后才低于 400**，且只有 `r === 0` 时可能——`columns.ts:51–53` 的注释确认："only without that track may the center fall below its minimum, down to zero"。

| 常量 | 值 | 含义 |
|---|---|---|
| `CENTER_MIN` | 400 | 右栏开着时中栏受保护的最小宽度 |
| `SIDEBAR_MIN` / `MAX` / `DEFAULT` | 264 / 420 / 280 | 拖拽夹紧区间与首次渲染宽度 |
| `SIDEBAR_COLLAPSED` | 56 | 折叠图标轨，"a 24px icon column between 16px horizontal paddings" |
| `SIDEBAR_AUTO_COLLAPSE` | 1024 | 低于它自动折叠到轨道 |
| `SIDEBAR_DRAWER_BREAKPOINT` | 768 | 低于它左栏变覆盖式抽屉，不占轨道 |
| `RIGHTBAR_MIN` / `MAX_RATIO` / `DEFAULT_RATIO` | 300 / 0.7 / 0.45 | 右栏下限、上限占比、首次打开宽度 |

`clampWidth` 多做一件事：`Math.round`（`columns.ts:40–42`）。取整发生在写入 store 之前，于是模板里永远是整数像素，不会出现 279.5px 的轨道（子像素对 0.5px 边框和 1px 描边影响很大）。

---

## 3. 拖拽手柄：冻结基准 + rAF 合帧

手柄是 frame 的绝对定位子元素，不是 grid 单元：

`packages/client/ui-layout/src/client/AppFrame.module.css:214–230`

```css
/* Drag handles are frame children (columns clip overflow): an 8px hit strip
   centered on the column border via inline left, above column content. No
   handle draws a visible pill: the details column was the only one that did,
   and the right column never had one. The right handle sits above the right
   panel (which states z-index 10) so it stays grabbable when the panel hangs
   over the centre. */
.handle {
  position: absolute;
  grid-area: 1 / 1 / 2 / -1;
  top: 0;
  bottom: 0;
  width: 8px;
  margin-left: -4px;
  cursor: col-resize;
  z-index: 11;
  touch-action: none;
}
```

不能放进 grid，是因为每列都 `overflow: hidden`（`AppFrame.module.css:63`、`74`），8px 命中带会被裁掉一半。`position: absolute` + 内联 `left`（列边界）+ `margin-left: -4px` 把 4px 探到两侧；`z-index: 11` 高于右栏面板的 10，正是为了"面板悬在中栏上方时手柄仍可抓"。

`packages/client/ui-layout/src/client/AppFrame.tsx:96–103`

```tsx
const onPointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
  if (capture.current?.id !== e.pointerId) return
  latest.current = e.clientX
  frame.current ??= requestAnimationFrame(() => {
    frame.current = null
    callbacks.current.onDrag(latest.current - origin.current)
  })
}, [])
```

**规则一：pointer capture 而非 window 监听**（`AppFrame.tsx:86–95` 的 pointerDown 里 `setPointerCapture`）。指针移出手柄甚至移出窗口，事件仍回到该元素；四条释放路径都收敛到 `endDrag`——`onPointerUp`、`onPointerCancel`、`onLostPointerCapture`、组件卸载（`AppFrame.tsx:84`）。

**规则二：rAF 合帧，只发最新值。** `latest.current` 每次 move 都写，`frame.current ??=` 保证一帧最多一次 `onDrag`。指针事件比渲染帧密，不合并就是给 store 灌无效写入。

**规则三：基准在按下时冻结，dx 是相对起点的绝对位移。**

`packages/client/ui-layout/src/client/AppFrame.tsx:202–204`

```tsx
// The drag base is the rendered width captured at drag start (grabbing a
// concession-clamped panel must not jump back to the stored preference);
// it stays frozen for the whole gesture so dx deltas do not compound.
```

两句话各对应一个真实 bug：抓的是被让步夹过的面板时（存 420、当前只允许 360），基准若取 store 值会当场跳变，所以取 `colsRef.current.sidebar`（渲染宽度）；若每次 move 做 `width + dx` 增量，丢帧、取整、夹紧会让误差累积，松手时宽度和指针位移对不上。冻结基准后 `width = base + dx` 是幂等的。抬手时还补发一次最终位移（`AppFrame.tsx:106`）。

### 拖拽期间必须关掉过渡

`packages/client/ui-layout/src/client/AppFrame.module.css:20–24`

```css
/* Dragging writes widths at pointer cadence; easing them would detach the
   column from the handle. */
.frame[data-dragging] {
  transition: none;
}
```

否则 0.3s 缓动让列边缘永远追在指针后面。相应地，**轨道过渡只在离散开合时启用**：`data-animating` 由 `trackToggle`（折叠位、右栏轨道位、折叠屏居中位拼成的字符串）变化触发，`transitionend` 或 600ms 超时清零（`AppFrame.tsx:218–251`）。窗口 resize 引起的连续变化不加过渡——`AppFrame.module.css:11–15` 说得很直白："an eased track chases the live window edge and the centre column visibly rubber-bands"。

---

## 4. 响应式：三段断点、一个抽屉、两套 chrome

`packages/client/ui-layout/src/client/AppFrame.tsx:170–174`

```tsx
const narrow = viewport < SIDEBAR_AUTO_COLLAPSE
const windowsTitlebar = document.documentElement.hasAttribute('data-windows-titlebar')
const drawer = viewport < SIDEBAR_DRAWER_BREAKPOINT && !windowsTitlebar
const centeredSidebar = foldedLandscape && viewport >= SIDEBAR_DRAWER_BREAKPOINT
const sidebarCollapsed = narrow ? !layoutInfo.narrowExpanded : layoutInfo.sidebar === 0
```

- **1024 与 768 是两种机制，不是一条线的两档。** 1024–768 之间仍是 56px 图标轨，只是自动折叠；768 以下变成覆盖式抽屉，轨道宽度为 0（`cols` 用 `drawer ? 0 : sidebarPreference`），中栏吃满全宽。
- **Windows 没有抽屉**，`drawer` 显式排除 `windowsTitlebar`：caption 行已经承载折叠后的控制项（`ui-sidebar/src/client/SidebarRoot.tsx:194`），再叠抽屉会打架。
- **折叠状态有两个来源**：宽屏读宽度偏好，窄屏读 `narrowExpanded`。`stores.ts:107–113` 解释了为什么分开："Narrow toggles flip only the override: the width preference survives untouched, so re-widening restores the pre-squeeze layout." 跨断点时覆盖位清零（`stores.ts:116–124`）。
- **抽屉里的左栏宽度不等于轨道宽度**：取 `Math.min(sidebar || 280, viewport - 48)`（`AppFrame.tsx:270–272`），留 48px 让遮罩边缘可点，也不因面板超宽而溢出。

### 抽屉的三件套：mask、inert、leading

抽屉不是"浮起来的左栏"，是一次模态：

- **mask**（`AppFrame.tsx:312–313`）：`aria-hidden="true"`，`backdrop-filter: var(--dsw-mask-blur)`，关闭态 `opacity: 0; pointer-events: none`，打开态才接管点击（`AppFrame.module.css:310–324`）。
- **inert**：打开时中栏、右栏、底栏、leading 座全部 `inert`（`AppFrame.tsx:320–334`）；左栏在 `drawer && sidebarCollapsed` 时 inert（`AppFrame.tsx:316`）。用原生 `inert` 而不是 `aria-hidden` + 自拦键盘，焦点、点击、辅助技术一次全断。
- **leading 座**：`leadingMounted = drawer || darwin && sidebarCollapsed`（`AppFrame.tsx:286`），重开按钮待在这里。

左栏在抽屉里 `position: absolute; z-index: 71; transform: translateX(-100%)` 滑出，且 `visibility` 的切换被延迟到过渡结束（`AppFrame.module.css:286–308`），否则滑出会被立刻掐断。另有一个易漏状态：从"已折叠轨道"进入抽屉模式**不能**播放滑出动画（否则看到一条 56px 轨道滑走），`sidebarTransition` 的 `instant` 标记处理这一刻（`AppFrame.tsx:176–180`），落到 `data-sidebar-instant` 上关掉过渡（`AppFrame.module.css:306–308`）。

### macOS / Windows：同一份 DOM，两套 chrome

| 维度 | macOS（`data-platform="darwin"`） | Windows（`data-windows-titlebar`） |
|---|---|---|
| 折叠后的左栏 | 列宽 0，整列消失 | 列宽 0，控制项搬进 caption 行（`AppFrame.tsx:188`） |
| frame 背景 | `transparent`，vibrancy 透到侧栏 | 侧栏填充色 + `padding-top: caption 高度`（`AppFrame.module.css:27–32`、`90–92`） |
| 侧栏底色 | 三层渐变洗色 + 半透明 tint | 单色 `--dsw-specific-sidebar-fill`（`AppFrame.module.css:123–138`） |
| 左上角清障 | `--dsh-frame-leading-clearance: 160px` | caption 高度即清障（`AppFrame.module.css:175–186`） |
| 内容圆角 | 无 | 内容区左上角 16px（`AppFrame.module.css:34–38`） |
| 拖拽区 | 每行自己声明，frame 不声明窗口拖拽 | frame 的 `::before` 覆盖 caption 高度（`AppFrame.module.css:40–47`、`192–197`） |

macOS 的三层渐变不是装饰：注释说"Every layer stays transparent so vibrancy shows"（`AppFrame.module.css:124–127`），并额外处理 `prefers-reduced-transparency`——系统把 vibrancy 压成灰底时换成 90% 不透明填充（`144–147`）。`--dsh-frame-leading-clearance` 是一个"发布方与消费方分离"的契约变量：外壳发布，唯一的消费者是会话头部（`ui-conversation/src/client/skeleton/ConversationRoot.module.css:81` 按它加 `padding-inline-start`）；声明在 `html` 上是为了让 portal 到 `body` 的浮层也能继承（`99–103`）。

`foldedLandscape` 匹配 `(device-posture: folded) and (orientation: landscape)`（`ui-layout/src/client/index.ts:168–170`），命中且 frame ≥ 768 时展开的左栏直接占一半（`columns.ts:58` 的 `centeredSidebar` 分支），并隐藏左栏手柄（`AppFrame.tsx:337`）。README 自己标了边界：不识别铰链方向、不预留物理铰链宽度（`ui-layout/README.md:32`）。

---

## 5. 右栏是"轨道"，不是"盒子"

`packages/client/ui-layout/src/client/AppFrame.tsx:53–57`

```tsx
/**
 * Right column grid item. Zero-width unless the occupant asked for a track; the
 * occupant's panel is positioned against the column's right edge, which never
 * moves, so it can hang over the centre when there is no track.
 */
```

配套 CSS 只有一条关键规则：

`packages/client/ui-layout/src/client/AppFrame.module.css:257–263`

```css
/*
 * The right column never clips: its occupant anchors a fixed-width panel to the
 * column's right edge (the frame's edge, which never moves) and lets the track
 * decide whether the centre makes room. With no track the panel hangs over the
 * centre from a zero-width column, and while the track animates the panel stays
 * where it is. The occupant draws its own left border.
 */
```

对应的 `.rightbarCol` 只声明 `grid-column: 3`、`grid-row: 1`、`position: relative`、`min-width: 0`、`overflow: visible` 五条（`AppFrame.module.css:264–270`）——注意它**没有** `overflow: hidden`。责任被切成两半：frame 负责轨道多宽、手柄位置（`left: viewport - normal.rightbar`，`AppFrame.tsx:339`）、以及给 occupant 的 `width / viewportWidth / canShow`；occupant 负责面板定位与动画，它把面板 `position: absolute; right: 0` 钉在 frame 右边缘（`ui-sidebar-right/src/client/shell/SidebarRight.module.css:34–37`）。于是无论轨道是 0 还是 380，面板右边缘都不动：轨道为 0 时面板悬在中栏上方，轨道出现时中栏让开，视觉上是**中栏向左缩、面板不动**。这也解释了关闭右栏为何不需要"宽度归零"动画：面板 `translateX(var(--dsh-sidebar-width))` 滑出右边缘（`ui-sidebar-right/src/client/shell/SidebarRight.module.css:52–57`），轨道同步收到 0，两条动画共用同一组时长/缓动变量。

### occupant 上报三个事实

frame 不猜右栏状态，只接受三个上报字段（`stores.ts:34–52`）：

| 字段 | 语义 | frame 的用法 |
|---|---|---|
| `rightbarShown` | 面板画不画（任何呈现方式） | 决定是否挂手柄 |
| `rightbarTrack` | 普通宽度是否**保留一条轨道**（全屏时也可保留） | 决定 `cols` 第三段是否为 0 |
| `rightbarFullscreen` | 是否铺满视口 | 只用来**隐藏外侧手柄**，不释放轨道 |

上报入口是 `ctx.layout.openRightbar(track, fullscreen)` / `closeRightbar()`（`ui-layout/src/client/service.ts:44–53`），实现里只有一句转发：

`packages/client/ui-sidebar-right/src/client/index.ts:221–224`

```ts
syncPresentation({ shown, track, fullscreen }) {
  if (shown) layout.openRightbar(track, fullscreen)
  else layout.closeRightbar()
},
```

"全屏只隐藏手柄"对应两处：手柄条件显式排除 `rightbarFullscreen`（`AppFrame.tsx:338`），全屏期间所有过渡关闭（`AppFrame.module.css:243–249`）——全屏是一层盖住 frame 的覆盖物，底下的列在它背后换几何，动画只会露馅。上报式分工的好处是 frame 不需要知道右栏有几种呈现模式；代价是 `rightbarInstant` 这类补丁字段（`stores.ts:50–51`），用来抑制退出全屏那一帧的过渡。

---

## 6. dockkit：一个可独立演进的停靠引擎

右栏里能拖 tab、拆面板、浮动、撤销，靠的是 `ui-dockkit`（约 5400 行，含 CSS）。

| 层 | 文件 | 行数 | 职责 |
|---|---|---|---|
| `contract/` | `types.ts`、`adapter.ts` | 310 | 纯类型：布局模型、操作词汇表、对外契约。`ui-dockkit/src/contract/types.ts:1–4`："no runtime code, no React, no DOM, and no host concepts" |
| `engine/` | `operations`/`tree`/`planner`/`constraints`/`geometry`/`spring`/`sequence`/`controller`/`initial` | 2315 | 纯逻辑：操作与逆、树不变量、意图→操作、房间规则、历史、可观察控制器 |
| `components/` | `DockSurface`、`PaneTree`、`TabLayout`、`FloatLayer`、`measure`、`pointer` 等 | 2797 | 渲染快照 + 手势，一次手势只上报一个"意图" |

**① pane tree。** `contract/types.ts:5–13`："A floating panel is not a second concept — it is a pane whose `host` is `'float'`, capacity 1 tab, drawn without a tab strip." 这条决定省掉了一整套浮动窗口管理器。

**② 操作与其逆。** `applyOp(state, op)` 返回 `{ state, inverse }`（`ui-dockkit/src/contract/types.ts:197–201`），逆操作在执行时捕获而不是撤销时反推。所有操作携带自己创建的 id（`ui-dockkit/src/contract/types.ts:129–136`），因此 `replay(initial, ops)` 能精确重建同一棵树，不需要时钟或随机源。

**③ planner。** 意图的纯函数，`engine/planner.ts:1–12` 说它"hold no state and apply nothing"，于是能同时服务自持状态的 `DockController` 和把状态放在自己 store 里的宿主。

**④ sequence。** 一次手势的多个 op 合成一个 undo 条目，连续只移动焦点的条目再合并成一步（`engine/sequence.ts:1–13`），撤销因此落在用户真正停顿过的地方。

**⑤ geometry + spring。** 像素全在 `geometry.ts`：命中测试、五区落点、插入位、房间规则、越界阻尼。`spring.ts` 是松手弹回视口内的确定性积分器：`RESPONSE = 0.32` 定刚度、`DAMPING_RATIO = 0.72` 让回弹向内过冲约 3.5%（`ui-dockkit/src/engine/spring.ts:13–16`），并固定 `SUBSTEP = 1 / 480` 的子步（`ui-dockkit/src/engine/spring.ts:18–19`）。固定子步 + 调用方传入 `dt`，意味着同一帧序列在 60Hz 与 120Hz 下轨迹一致，也能在没有 rAF 的环境里断言。

**能做到什么**：tab 跨 pane 拖动（strip 插入位 / 五区落点：center 移入、四边拆分）、同 pane 重排、拖出成浮动面板、拖回停靠；最多 4 个 dock pane（`ui-dockkit/src/engine/constraints.ts:9–10`），分隔条不低于 12%；"房间规则"读真实 DOM 矩形判断等分后两半是否还放得下一条 tab 标题，放不下就禁用拆分控件（`ui-dockkit/src/engine/geometry.ts:115–138`）；撤销/重做含分支丢弃。

**复杂度在哪**：

1. **手势与状态的边界**。README 反复强调"one intent per gesture, never a drag frame"：拖动预览留在组件局部状态，松手才发一次 `DockIntents`，才能保证一次手势 = 一条历史。
2. **测量与渲染的反馈环**。房间规则读 DOM 尺寸，读数又决定拆分控件是否渲染，控件渲染又改变尺寸。`ui-dockkit/src/engine/geometry.ts:74–83` 用整段注释解释为何把 `splitControlWidth` 从固定部分扣掉："a reading that counted it would flip with the control's visibility and re-render forever"。
3. **逆操作的完备性**。`insertPane` / `insertTab` / `restoreFocus` 三种操作存在的唯一目的就是精确表达逆（`ui-dockkit/src/contract/types.ts:134–136`）。

提醒：这个包自称 "**Internal engine** … its exports may change in any release, and none of them appears in a service interface"（`ui-dockkit/README.md` Summary）。它是可读的参考实现，不是稳定 API。

---

## 7. 插槽座位：外壳只有七个位置

`root` 是渲染器唯一渲染的插槽（`ui-renderer/src/client/app.tsx:21`），AppFrame 占住它，并在**同一次 `register()` 调用**里声明全部子座位（`ui-layout/src/client/index.ts:192–205`）。声明即独占：声明方成为该座位的唯一渲染权威。

| 座位 | kind | 职责（`ui-layout/src/client/index.ts:54–122`） | 当前占用者 |
|---|---|---|---|
| `root` | 内置 | 整个 frame，渲染器唯一直接渲染的座位 | AppFrame |
| `sidebar` | single | 整条左栏；"registering here replaces the navigation column outright"；收到 `collapsed / width / drawer` | ui-sidebar |
| `main` | keyed | 中栏；保留 key `conversation`，其它 key 无 Session 绑定 | 会话与全局面板 |
| `rightbar` | single | 右栏；"a track the centre makes room for, or nothing"；收到 `width / viewportWidth / canShow` | ui-sidebar-right |
| `shell.bottom` | single | 三列之下通栏；"empty content reserves no space" | 默认**空** |
| `shell.overlay` | list | frame 级浮层，在所有列之上；层本身点击穿透 | 快捷键面板、右键菜单、toast |
| `shell.leading` | single | 窗口 chrome 座（左上）；抽屉与 macOS 全隐藏侧栏时挂载 | 重开/新会话按钮 |

三点观察：`shell.bottom` 目前没有占用者，`ui-layout/README.md:38` 直说"The default composition leaves this slot empty."，而 `grid-template-rows: minmax(0, 1fr) auto`（`AppFrame.module.css:4`）让空内容自然不占高度；`shell.overlay` 的点击穿透靠两行 CSS——`.overlayLayer { pointer-events: none }` 与 `.overlayLayer > * { pointer-events: auto }`（`AppFrame.module.css:363–372`）；`main` 的外层 `MainPanel` 只订阅 `activePanelId` 一个字段（`AppFrame.tsx:45–51`），面板切换不会让整个 frame 重渲染。

---

## 8. 借鉴清单

### 如果只抄一样：网格模板 + 手柄

这两块加起来不到 80 行，却决定了整个外壳的手感：

```tsx
// 1) 宽度只存"偏好"，渲染宽度由 solve 得到
const cols = computeColumns(viewport, sidebar, rightbarTrack ? rightbarPref : 0)
// 2) 模板让浏览器算挤压
<div style={{ gridTemplateColumns:
  `${cols.sidebar}px minmax(${cols.rightbar ? 400 : 0}px, 1fr) minmax(0px, ${rightbarMax}px)` }} />
// 3) 手柄复用同一套 dx 规则：base 冻结 + rAF 合帧 + pointer capture
```

配套三条纪律比代码更重要：**JS 只决定离散量**、**dx 相对起点而非累加**、**拖拽期间 `transition: none`**。

### 可以简化掉的

1. **`normal` / `cols` 双解**——只有需要"全屏时保留底下轨道"才必要，普通右栏一个解够了。
2. **dockkit 整套**（5400 行）——除非产品真的需要用户自己拆面板。固定一个可调宽右栏 + tab 列表能覆盖九成场景。
3. **`foldedLandscape` 与设备姿态**——覆盖率低、只在特定硬件成立，且不识别铰链方向。
4. **macOS/Windows 两套 chrome**——不做 Electron 就整段删掉，包括 vibrancy 洗色、caption 行、`--dsh-frame-*-clearance` 一族变量。
5. **`narrowExpanded` 覆盖位 + 四路 `inert` + `data-sidebar-instant` 状态机**——这是"同一份 DOM 支持三种左栏形态"的成本；只做 Web 时用媒体查询 + 现成 drawer 库更省。

最后一条来自源码自己的 Known Limitations，值得先知道再决定抄不抄：面板几何是**瞬态**的（刷新即回默认），极窄窗口在右栏关闭后中栏仍可能低于 400px，挤压重排期间没有滚动锚定（`ui-layout/README.md` Known Limitations 段）。
