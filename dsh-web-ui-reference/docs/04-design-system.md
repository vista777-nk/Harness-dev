# 设计系统：三层 token、一个组件一张表

DSH 的视觉体系由三部分组成：三层可替换的色板、一条从 Figma 导出的字号阶梯、以及 47 个"一个组件配一张 `.module.css`"的原子件。这一篇讲分层规则、约定，以及哪些部分值得搬走。

文中所有 `path:line` 都相对于 `source/`；`packages/client/ui-primitives/src/*` 指 `packages/client/ui-primitives/src/`，`packages/client/ui-theme/src/styles/*` 指 `packages/client/ui-theme/src/styles/`。

---

## 1. token 分三层，明暗只换第二层

`design-platform.css`（511 行）装着四段内容：原始色板（亮/暗各一遍）、语义别名（亮/暗各一遍）、平台特化（darwin 菜单与 vibrancy）、以及一个全局 `background-color`。

| 层 | 前缀 | 数量 | 谁定义 | 谁消费 |
|---|---|---|---|---|
| 原始色板 | `--dsw-static-*` | 82 | 设计稿导出，**与主题无关** | 只有下一层 |
| 语义别名 | `--dsw-alias-*` | 132 | 每个主题各定义一遍 | 组件 CSS |
| 场景特化 | `--dsw-specific-*` | 13 | 每个主题各一遍 | 侧栏、气泡、菜单等 |
| 组件局部 | `--dsh-*` | — | 组件自己 | 该组件及后代 |

第一层是"颜色本身"，命名 `色相-明度`（`--dsw-static-neutral-bluish-500`、`--dsw-static-deepseek-450`）。第二层是"颜色的用途"，命名 `用途-层级`：

`packages/client/ui-theme/src/styles/design-platform.css:177–181`

```css
  --dsw-alias-bg-base: var(--dsw-static-neutral-bluish-00);
  --dsw-alias-bg-document-preview: var(--dsw-static-neutral-bluish-100);
  --dsw-alias-bg-document-selection: color-mix(in srgb, var(--dsw-static-blue-500) 40%, transparent);
  --dsw-alias-label-document-preview: var(--dsw-static-neutral-bluish-700);
  --dsw-alias-bg-layer-1: var(--dsw-static-neutral-bluish-00);
```

暗色只重挂第二、三层，第一层原样复制：

`packages/client/ui-theme/src/styles/design-platform.css:328–332`

```css
body[data-ds-dark-theme] {
  --dsw-alias-bg-base: var(--dsw-static-neutral-bluish-950);
  --dsw-alias-bg-document-preview: var(--dsw-static-neutral-bluish-950);
  --dsw-alias-bg-document-selection: color-mix(in srgb, var(--dsw-static-blue-500) 40%, transparent);
  --dsw-alias-label-document-preview: var(--dsw-static-neutral-bluish-300);
```

实际 diff 两段 82 行的原始色板，**只有一个值不同**（`--dsw-static-neutral-bluish-60`：亮 `rgb(245,246,247)` / 暗 `rgb(249,250,251)`，`packages/client/ui-theme/src/styles/design-platform.css:68` 与 `:154`）。也就是说色板层是主题无关的常量表，暗色完全是语义层的重映射。这条约束值得抄：新增主题时你只需要写 145 行映射，而不是再调一遍色。

### 明暗怎么切

| 机制 | 位置 | 作用 |
|---|---|---|
| `html { color-scheme }` | `ThemePresenter.apply` | UA 原生滚动条、表单控件、默认背景跟上主题 |
| `body[data-ds-dark-theme]` | 同上（空字符串属性） | 选中 `design-platform.css` 的暗色块 |
| 启动期内联样式 | `packages/client/ui-theme/src/boot-theme.ts` | 首屏之前刷好画布底色，避免白闪 |

`packages/client/ui-layout/src/client/theme-presenter.ts:70–75`

```ts
  const scheme = snapshot.active.colorScheme
  document.documentElement.style.colorScheme = scheme
  document.documentElement.setAttribute(THEME_SOURCE_ATTRIBUTE,
    snapshot.preference === 'system' ? 'system' : scheme)
  const body = document.body
  if (scheme === 'dark') body.setAttribute(DARK_ATTRIBUTE, '')
```

两个属性是两件事：`data-ds-theme-source` 发布"用户选的是 light/dark/system"，供 Electron 壳同步 `nativeTheme.themeSource`；`data-ds-dark-theme` 是"最终解析出的明暗"，`system` 只在偏好确实是 system 时出现（`packages/client/ui-layout/src/client/theme-presenter.ts:20–28`）。presenter 还写入字号、字体列表和主题自带的 inline token，dispose 时只回收自己写过的（`packages/client/ui-layout/src/client/theme-presenter.ts:85–92`），外来样式不受影响。`packages/client/ui-theme/src/boot-theme.ts:19–25` 则抢在脚本前注入 `color-scheme` 与底色，`35–43` 再补 `data-ds-dark-theme` 和字体变量。

---

## 2. 排版：字体栈、可调字号、内容宽度

三类字体角色，各有内置栈，且代码栈**故意不写裸 `monospace` 兜底**——注释："Code font stack deliberately omits a bare `monospace` tail (Windows CJK falls back to SimSun otherwise)."（`packages/client/ui-theme/src/styles/base.css:3–5`）。这是只在中文 Windows 上暴露的坑，别顺手补全。

`packages/client/ui-theme/src/styles/base.css:7–10`

```css
  --dsh-font-family-text-default: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Hiragino Sans GB', 'Microsoft YaHei', 'Helvetica Neue', Helvetica, Arial, sans-serif;
  --dsw-font-family: var(--dsh-font-family-text-default);
  --dsw-font-family-brand: 'Montserrat', var(--dsh-font-family-text-default);
```

Montserrat 只用于品牌，且只有 300/400/500 三个 woff2（`packages/client/ui-theme/src/styles/brand-font.css:2–24`）。510 这个中间字重有明确约定：

`packages/client/ui-theme/src/styles/design-platform.css:1–3`

```css
/* Figma font-weight 510 (an SF Pro variable-font weight) always renders as
   font-weight: 500 in this UI — non-variable webfonts snap intermediate
   weights unpredictably across platforms. */
```

### 字号：一个可调标量 + 一条等比阶梯

正文尺寸是用户可调的整数，10–22、默认 14（`packages/client/ui-theme/src/theme-settings.ts:24–30`、`57–61`），代码字号默认 11、终端 13 各自独立。标量只发布一次，其余派生：

`packages/client/ui-theme/src/styles/gradient-shadow-text.css:57–59`

```css
  --dsh-content-font-delta: calc(var(--dsh-content-font-size, 14px) - 14px);
  --dsh-content-font-size-secondary: min(calc(var(--dsh-content-font-size, 14px) - 1px), max(13px, calc(var(--dsh-content-font-size, 14px) - 2px)));
  --dsh-content-font-delta-secondary: calc(var(--dsh-content-font-size-secondary) - 13px);
```

`delta` 是差值，组件用它**平移**行高与图标盒，而不是重定义字号。次一级文字取 `min(size-1, max(13, size-2))`：14px 及以下减 1，15px 起减 2；注释强调 `max(13px,…)` 选的是差值、不是字号下限。标准写法：

`packages/client/ui-primitives/src/DisclosureRow.module.css:106–108`

```css
  font-size: var(--dsh-content-font-size-secondary, 13px);
  line-height: calc(24px + var(--dsh-content-font-delta, 0px));
  color: inherit;
```

另有 180 个固定阶梯 token（`--dsw-font-xxxs-11` 到 `--dsw-font-xl-24`），服务不该随用户字号缩放的控件，用法是 `font: var(--dsw-font-xs-strong-13)`（`packages/client/ui-trajectory/src/client/TrajectoryTurnHeader.module.css:28`）。两套并存是刻意的：**内容可缩放，控件不缩放**。

内容宽度也不是定值，而是"列宽的 64%，夹在 680–920"：`--dsh-chat-content-width: clamp(680px, calc(列宽 * 0.64), 920px)`，输入框比正文宽 32px（`packages/client/ui-conversation/src/client/skeleton/ConversationRoot.module.css:468–471`）。同一个变量被消息列、审批卡、提问卡共同消费（如 `packages/client/ui-approval/src/client/ApprovalPanel.module.css:11`），保证视觉轴线一致。

---

## 3. CSS Modules：一组件一表，颜色只从语义层取

约定很小，执行很干净：

- **一个 `.tsx` 配一张同名 `.module.css`**：`ui-primitives/src` 下 55 个组件、47 张表。
- **类名是结构短名**，不是 BEM：`.root`、`.header`、`.row`、`.leading`、`.title`。层级用嵌套选择器（`.header[data-has-accessory] .row`），不用长类名。
- **状态用 `data-*` 属性选择器**，不用 `clsx` 堆类：`[data-expandable]`、`[data-open]`、`.frame[data-sidebar-drawer][data-sidebar-collapsed]`。
- **颜色/圆角/阴影只引用 token**：`packages/client/ui-primitives/src/*.css` 里 hex 字面量 0 处、`rgb()` 1 处（`packages/client/ui-primitives/src/FileTypeIcon.module.css:3` 的品牌紫）。全仓库客户端 CSS 共用到 149 个不同的 `--dsw-alias-*` 名字。
- **`className` 永远透传**并合到最外层，调用方只做布局，不覆盖内部样式。

`packages/client/ui-primitives/src/Button.module.css:2–16`

```css
.button {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border: none;
  border-radius: var(--dsw-radius-md);
  cursor: pointer;
  font-size: 14px;
  line-height: 22px;
  color: var(--dsw-alias-label-primary);
  background: transparent;
  padding: 0 14px;
}
```

圆角走全局六档刻度（`packages/client/ui-theme/src/styles/base.css:18–23` 的 4/8/12/16/20/28）；尺寸类只改高度与 padding，`.sm` 顺手把圆角降到 `--dsw-radius-sm`，颜色则单开一族类。**变体管尺寸、颜色单开族**，是它 84 行覆盖四种变体的原因。

---

## 4. 组件 API：受控、枚举、ARIA 即状态

四条贯穿全部原子的规则：

1. **默认受控**：没有内部状态机，`checked`/`open`/`value` 由调用方持有，回调只上报意图（`packages/client/ui-primitives/src/Switch.tsx:9`："the control is fully controlled"）。
2. **枚举用小写字面量联合**：`ButtonVariant = 'primary' | 'ghost' | 'outline' | 'toolbar'`、`size?: 'md' | 'sm'`（`packages/client/ui-primitives/src/Button.tsx:9–13`）。CSS 侧 `css[variant]` 取同名类，枚举与样式表一一对应。
3. **原生属性透传**：`forwardRef` + `...rest` 展开到根元素（`packages/client/ui-primitives/src/Button.tsx:27–31`）。
4. **可访问名必填**：`Switch.label` 是必填参数（`packages/client/ui-primitives/src/Switch.tsx:1–2`）；`Modal` 用可辨识联合强制"非 headless 必须给 `closeLabel`"（`packages/client/ui-primitives/src/Modal.tsx:24–27`）。

`packages/client/ui-primitives/src/Button.tsx:27–36`

```tsx
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button({
  variant = 'ghost', size = 'md', icon, className, children, ...rest
}, ref) {
  return (
    <button ref={ref} type="button" className={clsx(css.button, css[variant], css[size], className)} {...rest}>
      {icon != null && <span className={css.icon}>{icon}</span>}
      {children}
    </button>
  )
})
```

36 行、无状态、无 effect，`type="button"` 写死（避免在表单里变成 submit），图标固定 16px 盒。原子件就该长这样。

**Modal** 不自建焦点陷阱，交给 `useModalLayer`：`title` 同时作为可见标题与 `aria-label`（`packages/client/ui-primitives/src/Modal.tsx:69`、`76–80`）；初始焦点用 `data-modal-autofocus` 标记而非 React `autoFocus`，因为后者会在焦点层捕获触发控件之前抢走焦点（`packages/client/ui-primitives/src/useModalLayer.ts:39–40`）；关闭时只在"焦点仍在对话框内"才归还（`packages/client/ui-primitives/src/useModalLayer.ts:54–56`）。这三条是手写对话框最常漏的三条。

**Menu** 的价值在键盘模型：`ArrowDown/Up/Home/End` 在 `button[role="menuitem"]` 间移动焦点（`packages/client/ui-primitives/src/Menu.tsx:415–426`），`Escape` 关闭并归还焦点，`Tab` 等同确认、`Shift+Tab` 等同取消（`packages/client/ui-primitives/src/Menu.tsx:369`），禁用的行标 `aria-disabled="true"` 仍可聚焦以读出原因（`packages/client/ui-primitives/src/Menu.tsx:389`），触发按钮维护 `aria-controls`/`aria-haspopup`/`aria-expanded`（`packages/client/ui-primitives/src/Menu.tsx:208–212`、`472–473`）。

**Switch** 示范另一条：视觉状态直接由 ARIA 驱动，不存在"class 与 aria 不一致"的可能。

`packages/client/ui-primitives/src/Switch.module.css:1–4`

```css
/* The on/off appearance keys off aria-checked rather than a parallel class, so
 * the visual state cannot disagree with the state assistive technology reads.
 *
 * The capsule track and circular thumb opt out of the global superellipse. */
```

---

## 5. 动效：时长在 token 里，但没完全统一

`packages/client/ui-theme/src/styles/base.css:14–17`

```css
  --ds-ease-in-out: cubic-bezier(0.4, 0, 0.2, 1);
  --ds-transition-duration: 0.2s;
  --ds-transition-duration-fast: 0.1s;
  --ds-transition-duration-slow: 0.3s;
```

这组变量在客户端 CSS 里出现 58 次；但 `ui-primitives` 里仍有 11 条 `transition` 直接写死毫秒（`packages/client/ui-primitives/src/DisclosureRow.module.css:39` 的 `color 100ms ease`、`packages/client/ui-primitives/src/Switch.module.css:40` 的 `transform 120ms ease`）。也就是**跨面板动画走 token、组件内微动效走手感值**。抄的时候要分清哪些是契约（外壳轨道、抽屉必须与之一致），哪些只是手感。

**折叠不 animate 高度。** `DisclosureRow` 的展开内容是条件渲染（`packages/client/ui-primitives/src/DisclosureRow.tsx:121` 的 `{open && children}`），唯一过渡是颜色、图标交叉淡入与 shimmer 的透明度（`packages/client/ui-primitives/src/DisclosureRow.module.css:39`、`83`、`91`）。DSH 唯一的尺寸动画是外壳的 `grid-template-columns`（`packages/client/ui-layout/src/client/AppFrame.module.css:16–18`），且被 `data-animating` 严格门控。原因很实际：高度动画在长列表里必然引发滚动跳动。

**降级逐处写**：48 个 CSS 文件各带自己的 `@media (prefers-reduced-motion: reduce)`，强度不同——外壳 `transition: none`（`packages/client/ui-layout/src/client/AppFrame.module.css:53–57`），`TextShimmer` 直接 `display: none` 装饰层（`packages/client/ui-primitives/src/TextShimmer.module.css:79–88`），`AnimatedRows` 在 JS 里提前返回（`packages/client/ui-primitives/src/AnimatedRows.tsx:71`）。

**TextShimmer** 用"双层同文"做扫光：真实文本保持可选中、可被辅助技术读取；装饰层是 `aria-hidden` + `inert` 的副本，靠 mask 平移出高光。

`packages/client/ui-primitives/src/TextShimmer.module.css:63–66`

```css
  animation-duration: 1.5s;
  animation-delay: 0.3s;
  animation-timing-function: steps(48, end);
  animation-iteration-count: infinite;
```

`steps(48, end)` 是关键：把连续平移量化成 48 档，避免 1.5s 长动画在低端机上的合成抖动，视觉上仍是匀速。两个反向平移层（`.sweep` 的 `-100%` 与 `.highlight` 的 `+100%`）保证字形始终对齐（`packages/client/ui-primitives/src/TextShimmer.module.css:34–59`）。

**AnimatedRows** 处理列表增删/重排：`getSnapshotBeforeUpdate` 记录旧位置，commit 后用 WAAPI 从旧位置补间（`packages/client/ui-primitives/src/AnimatedRows.tsx:66–136`）；离开的行克隆成绝对定位替身、淡出后移除。它只在成员或顺序真的变化时才动，且要等用户第一次在列表里操作后才 armed——首屏不播动画。

---

## 6. 四个"细节文件"各管一件事

| 文件 | 管什么 | 关键约束 |
|---|---|---|
| `scrollbar.css` | 滚动条皮肤，四个 `--dsw-alias-scrollbar-*` 的唯一消费者 | 规则挂 `body` 而非 `html`；WebKit 伪元素与标准属性互斥 |
| `focus.css` | 焦点环宽度与颜色 | 只声明 color/width，不声明 style |
| `corner-shape.css` | 全局超椭圆圆角 | 只在 `@supports` 内生效；全圆角组件必须 opt out |
| `gradient-shadow-text.css` | 名字骗人：渐变、阴影、elevation 和整套字号阶梯 | 275 行里 180 行是字体 token |

**滚动条**为什么不能在 `html` 上：

`packages/client/ui-theme/src/styles/scrollbar.css:5–9`

```css
 * The rules sit on `body`, not `html`: design-platform.css declares the
 * --dsw-alias-* tokens on `body` (and the dark overrides on
 * `body[data-ds-dark-theme]`), and custom properties only inherit downward,
 * so an `html` rule resolves them to the guaranteed-invalid value and
 * `scrollbar-color` falls back to `auto`.
```

通用规律：**token 声明在哪一层，消费者就不能在更上层**。同文件还解释了为何用 `@supports not selector(::-webkit-scrollbar)` 二选一——一旦设置标准 `scrollbar-width`/`scrollbar-color`，Chromium/Safari 会丢弃全部 `::-webkit-scrollbar*` 规则，包括 `:hover`（`packages/client/ui-theme/src/styles/scrollbar.css:28–45`）。

**焦点环**的坑在"不声明 style"：

`packages/client/ui-theme/src/styles/focus.css:6–9`

```css
/* The fallback names the colour and the standard width, never the style: a control that
 * disables its outline keeps `none` and paints nothing. Without the width, Chromium's
 * unnamed ring stayed at `auto 1px` while every declared ring used the standard geometry.
 * Declared rings also read this color, including rings on descendants and pseudo-elements. */
```

另有一层输入模态：鼠标点击后 `html[data-input-modality='pointer']` 把非可编辑控件的环设为透明，键盘导航时恢复（`packages/client/ui-theme/src/styles/focus.css:15–20`）——"键盘可见、鼠标不脏"的标准解法，代价是一支全局模态观察器。

**超椭圆圆角**全局只开一次：`@supports (corner-shape: superellipse(1.5))` 内给 `:root` 定义 `--dsw-corner-shape`，再用 `*, *::before, *::after { corner-shape: var(--dsw-corner-shape) }` 铺开（`packages/client/ui-theme/src/styles/corner-shape.css:16–25`）。`superellipse(1.5)` 介于圆弧(1)与 squircle(2)之间，代价是所有胶囊/全圆元素都会被压变形，因此每处 `border-radius: 999px`/`50%` 都要配 `corner-shape: round`（`packages/client/ui-primitives/src/Switch.module.css:13–14`、`packages/client/ui-theme/src/styles/scrollbar.css:81–82`）。

---

## 7. 图标一份 sprite，语言八份字典

所有产品图标以 `<symbol>` 挂在一个隐藏 `<svg>` 里，组件用 `<use href="#id">` 引用（`packages/client/ui-theme/src/client/icon-sprite.ts:1–5`）。三个附带好处：颜色由 `currentColor` 决定，调用点不用传色；尺寸由 CSS 统一覆盖（`packages/client/ui-primitives/src/DisclosureRow.module.css:67–74` 一条规则把流内图标压到 14px，`StateDot` 因带 `data-state` 例外）；主题可通过 `ThemeDefinition.icons` 替换任意图标而不改调用点（`packages/client/ui-theme/src/client/icon-sprite.ts:39–49`、`56`）。包装层是生成代码：`icons/artwork.ts`（157 行路径数据 + `iconSymbolId`）与 `icons/index.tsx`（640 行，每个图标一个 `IconXxxOutlineRegular` 导出，`packages/client/ui-primitives/src/icons/index.tsx:18–25`）。

多语言方面，每个包自带 `locale/{de,en,es,fr,ja,pt,ru,zh}.json` 八份，运行时按命名空间注册。代码内的小字典以中文为键源，其它语言用 `satisfies` 强制对齐：

`packages/client/ui-layout/src/client/shortcut-locales.ts:2–4`

```ts
export const zh = { toggle: '展开／收起左侧栏' }
/** English labels for the same layout commands. */
export const en: Record<keyof typeof zh, string> = { toggle: 'Toggle left sidebar' }
```

注册时一次传八份（`packages/client/ui-layout/src/client/index.ts:163`），缺键即编译期报错。文案纪律是**所有可见字符串由调用方本地化后传入**，组件不内置任何人类语言（`DockLabels`、`Modal.closeLabel`、`Switch.label` 都是这个模式）。

---

## 8. 复用清单

### 最小可行 token 集（12 个够起步）

```css
:root {
  --bg-base: #fff;  --bg-layer-1: #fff;  --bg-layer-2: #fff;
  --label-primary: #0f0f0f;  --label-secondary: #61666b;  --label-tertiary: #81858c;
  --border-l2: rgb(0 0 0 / 10%);  --border-l3: rgb(0 0 0 / 12%);
  --hover: rgb(38 49 72 / 6%);  --brand: #0f0f0f;
  --radius-md: 12px;
  --ease: cubic-bezier(.4,0,.2,1); --dur: .2s; --dur-slow: .3s;
}
```

再写一套 dark 覆盖同名语义变量即可。**不要**照抄 82 个原始色 + 132 个别名：这个规模是三年迭代加设计系统对接的产物，从 12 个长出来更健康。

### 必抄的 5 个组件

1. **Button**（36 行）——"变体枚举 + 类名映射 + 属性透传"的模板。
2. **Switch**——ARIA 属性直接驱动样式，杜绝状态不一致。
3. **DisclosureRow**——24px 行高、16px 前导图标、hover 换 chevron、running 时 shimmer，"工具调用行"这种高频形态的完整解。
4. **Modal + useModalLayer**——受控、portal、焦点栈、`data-modal-autofocus`、返回值归还；焦点管理自己写十有八九会漏。
5. **TextShimmer**——双层同文 + mask 扫光 + `steps(48)`，"AI 正在输出"最便宜的表达。

### 不建议照搬

- **180 个字号阶梯 token**：全仓库只引用了 125 处，大部分可用 4–5 个语义字号（正文/次要/标题/代码/说明）覆盖。它是 Figma 变量导出的副产物。
- **132 个别名全量**：`--dsw-alias-json-tree-*`、`--dsw-alias-file-diff-*`、`--dsw-alias-onboarding-*` 是特定功能的局部色板，放进全局层会让"改主题"变成体力活。
- **全局 `corner-shape: superellipse(1.5)`**：支持面仍窄，且每个胶囊都要记得 opt out；想要更圆的观感，直接调 `border-radius` 更稳。
- **双路径滚动条**：只有 Chromium 用户的话只写 `::-webkit-scrollbar*` 那一半，省掉 `@supports` 分支和它背后的兼容性论证。
- **`gradient-shadow-text.css` 原样导入**：文件名与内容不符、中英注释混排、还夹着 Figma 导出说明；按需抄 elevation 与字号两段即可。
- **八语言字典**：没有真实翻译需求时 `zh` + `en` 两份就够，但 `satisfies Record<keyof typeof zh, string>` 这个类型约束第一天就该有。
