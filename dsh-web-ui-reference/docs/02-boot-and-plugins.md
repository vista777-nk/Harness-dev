# 一次页面加载的完整时序：DSH Web 的启动内核与插件系统

DSH Web 把启动链切成"框架无关的内核"和"React 世界"两半：内核负责把模块运到浏览器、装配 Cordis 插件树、审计激活结果；只有审计通过后，挂载点才交给渲染器。这条分界线比任何单个 API 都更重要。

## 三个前置约束

1. **启动页不能依赖 React**——React 随 UI 渲染器插件一起到达："It remains available when a client plugin fails because React arrives only with the UI renderer."（`packages/client/web/src/boot-page.ts:1-5`）
2. **跨包共享的运行时只有极少数平台单例**，其余都是可独立下载的 bundle。
3. **失败要分级**：缺侧栏插件照常进应用，缺渲染器必须停在启动页。

## 全链路时序

```mermaid
sequenceDiagram
    autonumber
    participant B as 浏览器
    participant H as host-webserver
    participant M as __ModuleLoader__
    participant L as cordis Loader
    B->>H: GET /?token=…  → 303 + Set-Cookie
    B->>H: GET /（带 cookie）
    H-->>B: index.html + 注入表（queue → 预取 → bootstrap → __DSH_BOOT__）
    B->>M: combo script 执行，load(factory) 入队
    B->>M: create({ boot, staticModules }) → ClientModuleSystem
    B->>L: ctx.plugin(Loader); loader.internal = modules
    B->>L: loader.create({ name }) × manifest.plugins
    L->>M: import(id) → 下载 → factory(require) → exports
    B->>L: loader.await() → assertEntriesActive
    B->>B: mountClient → uiRenderer.mount(#root) → hydrateRoot
```

## 第 0 段：HTML 到达时已发生的四件事

`apps/web/index.html` 只有一个 `#root` 和一个 module 脚本（`apps/web/index.html:14-16`）。真正的内容由服务端渲染 index 时插入，顺序由 `bootInjections` 决定：

> `packages/client/modules/src/index.ts:628-636`
```ts
  const rows: IndexInjection[] = [{ kind: 'script', placement: 'head', text: queue }]
  for (const batch of application) {
    rows.push({ kind: 'script-preload', src: batch.url })
  }
  for (const batch of bootstrap) {
    rows.push({ kind: 'script-src', placement: 'head', src: batch.url })
  }
  rows.push({ kind: 'global', name: '__DSH_BOOT__', value: graph })
```

1. `queue` 脚本先装 `window.__ModuleLoader__`，此时 `mode: "queue"`，任何 `load()` 只把工厂压进 `pendingQueue`；
2. application 批次只发 `<link rel=preload>`，不阻塞解析；
3. bootstrap 批次同步阻塞执行，且**只有一项**——模块系统自己的客户端 bundle（`packages/client/modules/src/index.ts:585-589` 的 `PARSER_PRELOAD_IDS`）；
4. 最后把整张图写成 `globalThis.__DSH_BOOT__`，保证 `main.ts` 读它时图已就位。

第 4 步后还有一条尾脚本解开"启动就绪"栅栏（`packages/host/webserver/src/injections.ts:86`）：`(globalThis.__DSH_BOOT_READY__ ??= Promise.withResolvers()).resolve()`。`packages/client/web/src/boot.ts` 第一行 await 的就是它——"注入表是否已全部生效"被表达成一个 promise，而不是时序猜测。

`main.ts` 只做三件事（`apps/web/src/main.ts:17-20`）：拿 `#root`、构造 `AppWebEntry`、`void entry.run()`。桌面壳走另一条分支（`apps/web/src/main.ts:21-36`）：先 `await desktop.ready()`，把 `__DSH_TRANSPORT__` 塞进全局，再用 `applyIndexInjections` 在页面侧**直接执行**同一张注入表，最后 `gate.resolve()` 才放行。同一张表、两个渲染器——第 6 段会回到这个对称性。

## 第 1 段：boot.ts 的六步

### 1. 等待就绪门

> `packages/client/web/src/boot.ts:59-64`
```ts
      await (globalThis as { __DSH_BOOT_READY__?: { promise: Promise<void> } }).__DSH_BOOT_READY__?.promise
      const win = globalThis as DshWindow
      const moduleLoader = win.__ModuleLoader__
      if (moduleLoader === undefined) {
        throw new Error('web boot: window.__ModuleLoader__ bootstrap facade is missing')
      }
```

`?.` 是刻意的：没有全局表示"没有 bootstrap 拥有这份文档"，没什么可等；存在但缺 facade 则是宿主违约，直接抛。

### 2. 建模块系统，注意三档优先级

> `packages/client/web/src/boot.ts:70-79`（节选）
```ts
      this.modules = moduleLoader.create({
        boot: win.__DSH_BOOT__,
        staticModules: getStaticModules(),
        ...transport?.loadBundle === undefined ? {} : { loadBundle: transport.loadBundle },
        ...this.seams,
      })
```

页面注入的传输钩子（worker 预览页、桌面壳）→ 页面内建默认（同源 classic `<script>`，`packages/client/modules/src/client/system.ts:16-29`）→ 构造时的 `seams`（jsdom 测试）。测试要能覆盖一切，所以放最后。

### 3. 预取 immediate tier

`packages/client/web/src/boot.ts:82-86` 先把 `prefetchImmediateTier()` 的 promise 拿到手**但不 await**，接着做与网络无关的 `new Context()` 和 `page.setTotal()`，最后才等预取。预取失败被吞掉（`packages/client/web/src/boot.ts:123-125`），它只让传输早点开始；真正的加载会在 Loader import 时重试并报告。

### 4. 组装插件树

`packages/client/web/src/boot.ts:87-95` 把 `ctx`/`modules`/`manifest` 交给 `bootClient`，并过滤掉 `failed` 状态不画到启动页——此刻还不知道这个 entry 是否 required，提前画红叉会让 optional 失败留下一条消不掉的错误行。错误只在审计阶段定性。

### 5–6. 审计之后才动挂载点

> `packages/client/web/src/boot.ts:100-106`
```ts
      this.stopDragRecall = installWindowDragRecall({ document: this.container.ownerDocument })
      await mountClient(ctx, this.container)
    } catch (reason) {
      console.error(reason)
      if (onFailure !== undefined) onFailure(reason)
      else this.page.fail(reason instanceof Error ? reason.message : String(reason))
```

拖拽四边形观察器（Electron `electron#32341` 的绕过）在第一次挂载**之前**安装，所以渲染器画出的第一帧就是被测量过的那一帧。`run()` 不 rethrow：致命路径的选择权交给载体，没有载体就画在启动页上——这就是"失败可见"的全部机制。

## 第 2 段：bootClient 与激活审计

`packages/client/web/src/boot-client.ts` 是"没有页面"的组装器，页面与测试载体共用。它做的第一件事是把代码到达权交出去：`ctx.plugin(Loader)`、`loader.internal = options.modules`（`packages/client/web/src/boot-client.ts:59-61`）。Cordis Loader 只管 entry 治理（fiber 生命周期、inject 等待、refresh），**代码怎么到浏览器完全外包**；`packages/client/modules/src/index.ts:1-8` 写明这条边界："the only call site is `EntryTree.import` → `internal.import`"。

创建 → 标记 → 等待 → 审计：

> `packages/client/web/src/boot-client.ts:69-77`
```ts
  const rows = manifest.plugins.map(row => row.id)
  for (const name of rows) onEntryState?.(name, 'loading')
  await options.modules.entries.start(loader, manifest)
  for (const entry of loader.entries()) {
    if (entry.fiber === undefined) onEntryState?.(entry.options.name, 'failed')
  }

  await loader.await()
  await assertEntriesActive(ctx, options.modules)
```

`entry.fiber === undefined` 表示模块没导入成功或创建被拒——**有 entry、无 fiber**，这是审计的第一个分支。

### required 名单是全局常量

名单（`packages/client/web/src/boot-client.ts:25-33`）是模块级 `Set`：`client-modules`、`api-session-controller`、`ui-renderer`、`ui-layout`、`ui-session`、`ui-chat`、`ui-sidebar`。它不来自 profile、不来自 manifest——否则"删掉一个包"就能悄悄降低启动标准。还有个隐含约束（`packages/client/web/src/boot-client.ts:16-24`）：被 required entry 依赖的 entry 一旦不激活，required entry 会停在 pending，失败也会上溯成致命。

### 三类失败，两种结局

| 类别 | 判据 | 报告 | 位置 |
| --- | --- | --- | --- |
| 无 fiber | `entry.fiber === undefined` | `import failed` + 模块系统记录的原因 | `packages/client/web/src/boot-client.ts:104-113` |
| pending | 非 active 且非 failed | 从 `fiber.inject` 反查缺失服务 | `packages/client/web/src/boot-client.ts:116-118` |
| failed | 状态为 failed | 重新 `await fiber.await()` 抓原始异常 | `packages/client/web/src/boot-client.ts:119-120`、`142-148` |

> `packages/client/web/src/boot-client.ts:126-131`
```ts
  const isRequired = (name: string): boolean => requiredClientEntryNames.has(name)
  const required = failures.filter(({ name }) => isRequired(name)).length
  if (required > 0) {
    const lines = failures.map(({ name, reason }) => `${name}${isRequired(name) ? ' (required)' : ''}: ${reason}`)
    throw new Error(`web boot: ${String(required)} required ${entryNoun(required)} did not activate\n${lines.join('\n')}`)
  }
```

两点值得照抄：**一次报全**（收集后再判定，不在第一个失败处返回），**抛错与警告互斥**（required 失败时不写 warning）。

`activationFailure` 用 `await fiber.await()` 取错误，因为 Cordis 只通过 `await()` 重抛；但只对 failed fiber 调用——pending fiber 的 await 会一直挂着（`packages/client/web/src/boot-client.ts:141-148`）。启动页据此画 72°→288° 的进度弧（`packages/client/web/src/boot-page.ts:98-102`），分母是 manifest 行数，所以进度单调。`packages/client/web/src/loader-status.ts:9-22` 把 `FiberState` 抄了一份数值镜像：esbuild 无法跨模块内联 const enum，运行时也不存在那个对象——这类"看着多余的重复"在浏览器构建里是必要的。

## 第 3 段：静态模块表为什么只有 11 个词

> `packages/client/web/src/seed.ts:30-42`（节选）
```ts
  return {
    'react': React,
    'react/jsx-runtime': ReactJsxRuntime,
    'react-dom': ReactDom,
    'react-dom/client': ReactDomClient,
    '@deepseek-ai/cordis': Cordis,
    'zod': Zod,
    '@tanstack/react-virtual': ReactVirtual,
  } satisfies Record<PlatformModule, unknown>
```

`satisfies Record<PlatformModule, unknown>` 是双向钉子：多一个词、少一个词都编译不过。词表在 `packages/client/web/src/platform.ts:8-15`，而 `packages/client/web/src/platform.ts:1-5` 说明它同时被 **seed、bundle externals、Vite alias** 三方消费——一个常量三处一致，才不会出现"打包时外置了、运行时表里没有"的漂移。

fetch bundle 拿到的 `require` 按固定顺序解析（`packages/client/modules/src/client/system.ts:328-339`）：seed 词 → 已物化记录 → 已注册工厂 → 抛错。没有 fallback、没有静默 undefined；抛错文案直接指出这是"构建期 externals 漂移的运行时镜像"。

**为什么不能各打各的包**，三类立刻可见的故障：

| 后果 | 机制 |
| --- | --- |
| Hooks 报 `Invalid hook call` | 两份 React 各有一份内部 dispatcher |
| 跨包 `instanceof` 失效 | `packages/extensions/cordis-client-runner/src/client/guard.ts:56-58` 就是 `value instanceof Context`；两份 cordis 会把合法服务误判为越权 |
| 注册表被复制 | store/slots/primitives 的正确性依赖"同一个注册表对象" |

代价：**接入一个新的共享库要同时改三处**。DSH 用 `satisfies` 把其中两处锁成编译期错误，第三处（tsdown externals）只能靠 `packages/client/web/src/platform.ts:1-5` 的注释约束——这是整套设计里唯一靠纪律维持的一环。

## 第 4 段：插件清单从哪来

浏览器不知道 npm 装了哪些包。host 侧按 Loader entry 找到所属包的 `package.json`，读 `dsh.client` 并用 `parseDshClient` 校验（`packages/client/modules/src/index.ts:901-905`、`packages/client/modules/src/client/manifest.ts:173-193`）：`platform` 必填字符串，`inject`/`external` 是字符串数组，`immediately` 是布尔。`platform !== 'web'` 直接跳过；声明了 `dsh.client` 却没有 `./client` 导出则**直接抛错**（`packages/client/modules/src/index.ts:906-909`），不是跳过——否则运行时只会得到一句 bundle 404。

真实样例：`ui-renderer` 是 `{ platform: "web", immediately: true }` 且无 inject；`ui-layout` inject 五个服务；`ui-sidebar-right` inject 七个（各自 `package.json`）。

### 一张 wire，两个视图

解析后的清单给两个消费者各一份视图（`packages/client/modules/src/client/manifest.ts:136-145`）：`modules` 行带 `url`/`initialUrl`/`rev`/`external`，供下载与解析；`plugins` 行只有 `id`/`inject`/`immediately`，供 `loader.create()` 与预取。拆开的理由是 URL 只是投递方式，不该混进 entry 名字空间——`packages/client/modules/src/client/entries.ts:31-33` 的 `entryTargets()` 用 `[id, rev, inject, external]` 判断"目标代码是否变了"，URL 不参与。

`prefetch` 只做"注册工厂"，**不物化**（`packages/client/modules/src/client/system.ts:402-408` 调 `arriveGraphRow`，不碰 `materialize`）。区别很实在：工厂执行会跑模块体副作用（包括注入 `<style>`），预取阶段只能有字节、不能有副作用。所以 `immediately` 标记的几乎都是渲染器、主题、locale 这类"第一帧就要用"的基础设施。

## 第 5 段：插槽系统

`ui-slots` 是纯类型 + 纯注册表：`packages/client/ui-slots/src/index.ts` 1748 行里没有一行组件代码，只有 `import type { ReactNode }`。它靠 declare-merge 扩展四张空接口：`SlotMap`（`packages/client/ui-slots/src/index.ts:26`，插槽契约）、`SlotFactoryMap`（`packages/client/ui-slots/src/index.ts:29`，可复用工厂）、`LocaleNamespaceMap`（`packages/client/ui-slots/src/index.ts:39`，文案命名空间，顺带决定组件能否拿到类型化的 `t`）、`ResourceProtocolMap`（`packages/client/ui-slots/src/index.ts:47`，URL scheme → 资源值类型）。它们定义在**入口模块本身**而非子文件，原因见 `packages/client/ui-slots/src/index.ts:7-9`：declare-merge 与重新导出不合并，只与词法同一模块内的声明合并。这是 TS 的硬约束，也解释了 1748 行为何没被拆开。

### 一次 register 贡献四件事

> `packages/client/ui-layout/src/client/index.ts:192-205`
```ts
    const disposeRegistration = ctx.slots.register({
      name: 'root',
      locale: 'common',
      children: {
        'sidebar': { kind: 'single', scope: 'root' },
        'main': { kind: 'keyed', scope: 'root' },
        'rightbar': { kind: 'single', scope: 'root' },
        'shell.bottom': { kind: 'single', scope: 'root' },
        'shell.overlay': { kind: 'list', scope: 'root' },
        'shell.leading': { kind: 'single', scope: 'root' },
      },
      store,
      inject: (): AppFrameInjected => ({ hooks: { foldedLandscape } }),
    }, AppFrame)
```

一次调用同时：**贡献组件**（`AppFrame` 进 `root` 槽）、**声明六个子插槽**、**占一个 store 座位**、**声明业务 face**（`inject` 返回的 hooks 变成组件的 `useFoldedLandscape` 等 prop）。四样共用一条生命周期，一个 disposer 全收回。

会话内更极端：一次注册给两个子槽注入同一个 hook 工厂，且 `inject` 的形参是 `sessionId`——**业务 face 的入参由插槽 scope 决定**（session scope 多给 sessionId，声明 store 再多给 actions，见 `packages/client/ui-slots/src/index.ts:657-664`）。注册者不必知道当前是哪个会话，框架按 scope 递过来：

> `packages/client/ui-sidebar-right/src/client/index.ts:242-251`（节选）
```ts
      yield ctx.slots.register({
        name: 'rightbar.session',
        locale: NS,
        children: {
          'sidebar.right.pane.tab': { kind: 'keyed', scope: 'session', inject: { hooks: { tabInfo: tabInfoFactory } } },
          'sidebar.right.pane.tab.title': { kind: 'keyed', scope: 'session', inject: { hooks: { tabInfo: tabInfoFactory } } },
        },
        store,
        inject: (sessionId): SidebarRightInjected => ({
          ...injected,
```

### 注册即独占渲染权

三层机制叠起来：

1. **没声明不能注册**——`slot "X" is not declared (a parent entry's children table must declare it)`（`packages/client/ui-slots/src/index.ts:1266-1269`）。
2. **同 cell 同优先级，第二个人直接抛**——错误还提示"register at a different priority to shadow it（lowest renders）"（`packages/client/ui-slots/src/index.ts:1279-1283`）。
3. **抢别人的声明会被拒**，报错点名第一个声明者（`packages/client/ui-slots/src/index.ts:1314-1321`）。

所以 `ui-layout` 的 SlotMap 注释写得很不客气："The whole left column. OCCUPIED by ui-sidebar's SidebarRoot … registering here replaces the navigation column outright"（`packages/client/ui-layout/src/client/index.ts:60-61`）。启发是：**"谁渲染"不该在运行时投票，应在类型声明里写定**；多个插件抢一个位置是集成 bug，不是要支持的场景。

### 声明即授权，也即清理

`ChildrenDecl`（`packages/client/ui-slots/src/index.ts:182`）同时是授权表：只有声明过的 key 才能被该 entry 的 `renderSlot` 渲染（运行期 `SlotOwnershipError`，`packages/client/ui-slots/src/renderer.ts:281-286`）。编译期还有反向检查 `RendersCheck`（`packages/client/ui-slots/src/index.ts:855-860`）：声明了 children 却不消费 `renderSlot` 的组件，类型上直接不成立。生命周期对称：一条 disposer 收回贡献**并折叠整棵子槽**，子 disposer 降级为 no-op（`packages/client/ui-slots/src/index.ts:1205-1207`，注释原话 "one lifecycle axis, no dangling state"）。

### renderer.ts：React-free 的缝

`packages/client/ui-slots/src/renderer.ts` 只导出类型和两个错误类，没有一行运行时代码。它定义宿主与渲染器之间的契约，而 `SlotRenderer` 只有一个方法：

> `packages/client/ui-slots/src/renderer.ts:268-276`
```ts
export interface SlotRenderer {
  /**
   * Render the root slot tree over the host API (the only ctx-level entry).
   * @param host - the installing service's host API.
   * @param ownerProps - owner props from the shell's renderSlot('root', ...) call.
   * @returns the rendered tree.
   */
  renderRoot(host: SlotRendererHost, ownerProps: object): ReactNode
}
```

`SlotRendererHost`（`packages/client/ui-slots/src/renderer.ts:135-265`）以 `ObservableSnapshot` 与纯数据为主，`subscribe`/`getVersion`/`entriesOfSlot`/`specOf`/`storeOf`/`root`/`scope`/`locale`，没有任何 React 类型。所以 React 只是这个契约的一个实现；`cordis-client-runner` 的 `slot-catalog.ts`（5870 行，由 `scripts/gen-client-catalog.ts` 生成的纯数据目录）把同一份插槽面以字符串形式喂给模型，不带任何客户端 import。

### useXxx 是怎么变出来的

固定名 source 到 prop 名只做一个首字母大写变换（`packages/client/ui-slots/src/renderer.ts:42-44`）：`standardHookPropName('tabInfo')` → `useTabInfo`。真正的 hook 在渲染侧现场包出来（`packages/client/ui-renderer/src/client/scoped-slots.tsx:194-199`）。为什么不直接传 state？传值会让父组件每次变化都重渲整棵子树，传 hook 把订阅边界下移到真正读它的组件。`packages/client/ui-renderer/src/client/registry.ts:578-580` 的 `copyUnique` 还会拦截重名：两个 domain 包抢同一个 source 名，在根 binding 重建时直接抛。

## 第 6 段：动态插件

`cordis-client-runner` 让模型在运行时写浏览器插件。四步，每步都有明确所有者：

```mermaid
flowchart LR
    A["宿主已接受的源码"] --> B["evaluator<br/>new Function 闭包"]
    B --> C["guard<br/>ctx 白名单代理"]
    C --> D["模块表<br/>load(factory)"]
    D --> E["loader.create<br/>fiber 生命周期"]
    E --> F["与静态插件同一棵树"]
```

**闭包求值：参数就是符号面。** `packages/extensions/cordis-client-runner/src/client/evaluator.ts:172-180` 用 `new Function(...parameters, ...)` 执行源码，`parameters` 是 `React`/`console`/`styles`/`host`/`harness` 加上 `DYNAMIC_CLIENT_REDIRECTS` 的每个键（`packages/extensions/cordis-client-runner/src/client/evaluator.ts:43-52`）。巧思不在 `new Function`，而在参数列表：`setTimeout`/`fetch`/`require` 被参数遮蔽，调用时抛"教学错误"而不是真去联网或加定时器。`process`/`Buffer` 显式传 `undefined`，让 `typeof process` 探测仍安全（`packages/extensions/cordis-client-runner/src/client/evaluator.ts:208-209`）。这比"跑完再审计"好的地方是：**错误信息即文档**，`fetch` 的陷阱直接告诉作者网络属于 host 半边。

**guard：白名单代理。** `dynamicCordisContext` 把 `ctx` 压到三类可见成员：白名单动词（`packages/extensions/cordis-client-runner/src/client/guard.ts:22-25`）、**已声明**的服务（`declared = new Set(Object.keys(ctx.fiber.inject))`，`packages/extensions/cordis-client-runner/src/client/guard.ts:195`）、其余一律拒绝并给纠正建议。`ctx.get()` 是唯一的探测通道，不做声明检查。两个座位需要额外机器：`slots`（`packages/extensions/cordis-client-runner/src/client/guard.ts:96-143`）强制分配页面内唯一 priority——动态组件不能靠默认 priority 覆盖静态组件，也不能因撞车而崩；`theme`（`packages/extensions/cordis-client-runner/src/client/guard.ts:146-183`）把 `overrideTokens` 的 source 参数**强制替换**为包 id，防止冒充或驱逐别人的主题层。纯白名单代理做不了这件事，必须按方法语义逐条改写。

**装进模块表，再交给 Loader。** `packages/extensions/cordis-client-runner/src/client/runtime.ts:368-378` 先 `modules.invalidate(moduleId)` 再 `__ModuleLoader__.load({ id, factory })`——顺序不能反，模块表对重复注册抛错（`packages/client/modules/src/client/system.ts:172-175`），先失效再注册才能让"重载同一个包"合法。之后 `loader.create({ name })`（`packages/extensions/cordis-client-runner/src/client/runtime.ts:378`）与静态行**完全同一条路**：同一个 Loader、同一套 fiber 状态机、同样的 inject 等待与 `await()` 语义。失败分类也复用它（`packages/extensions/cordis-client-runner/src/client/runtime.ts:380-399`）：无 fiber → `module-import`，`await()` 抛 → `activate`，settled 但非 active → 合法 pending，记进 `waitingFor`。

**卸载就是四步反向操作**（`packages/extensions/cordis-client-runner/src/client/runtime.ts:452-458`）：fiber dispose（连带回收插槽条目与 facade effect）、`loader.remove`、工厂失效、样式清理。没有专门的"动态插件清理逻辑"——它复用了静态插件本来就有的 dispose 语义，这是这套设计最省心的地方。

### guard 不是沙箱

> `packages/extensions/cordis-client-runner/src/client/guard.ts:12-13`
```
 * This is API discipline, not a security boundary: a dynamic package's code is
 * as trusted as the host process that accepted its definition.
```

`new Function` 执行的代码能拿到 `document`/`window`/`globalThis`，绕开 Proxy 直接改 DOM 毫无阻力。Proxy 白名单换来的是**可发现性**与**正确性**：让正常写法落在受支持的 API 上、让越权访问成为可上报事件（`reportFailure` 回流到 Agent 的 load report）、让动态贡献可登记可归属（ledger + 组件身份索引，`packages/extensions/cordis-client-runner/src/client/guard.ts:134-138`、`packages/extensions/cordis-client-runner/src/client/runtime.ts:415-419`），从而能卸载、能在渲染崩溃时反查到包。真正的闸门在 host 侧：审批、`inject` 声明、以及"代码来自你自己这台机器"（`packages/extensions/cordis-client-runner/src/client/runtime.ts:1-10`）。**把 Proxy 当沙箱是这类系统最常见的误判**——先决定你要的是沙箱还是纪律，两者实现天差地别。

## 对自研 Harness 的取舍建议

1. **把"模块怎么到浏览器"和"插件怎么编排"彻底分开。** DSH 的接口只有 `loader.internal = modules` 一行（`packages/client/web/src/boot-client.ts:61`），换传输（HTTP/worker/桌面壳）不动任何插件代码。代价是要定义诚实的 `internal` 契约（DSH 用了 8 个成员，`packages/client/modules/src/client/manifest.ts:433-482`）并自己实现模块表；收益是动态插件、HMR、CDN 部署共用一条路。

2. **平台单例表要小到能背下来。** 11 个词是上限不是下限。判据：这个库的正确性是否依赖跨包同一实例（hooks dispatcher、`instanceof`、全局注册表）？不是就不该进表。

3. **激活审计必须"收集全部再判定"，且致命名单是常量。** `packages/client/web/src/boot-client.ts:96-134` 值得整段照抄。不要把它放进配置——那等于给了"删掉 required 包就能降级启动"的后门。

4. **启动页不要用框架。** 103 行的原生 DOM 页面换来了"渲染器挂了也能看到原因"，而且它后来被 `hydrateRoot` 复用（`packages/client/ui-renderer/src/client/index.ts:72-83` 查找 `[data-dsh-boot]`），不是白扔的。代价是启动页与主应用的视觉一致性要靠 CSS 变量手同步。

5. **插槽在编译期解决归属，运行期只抛错。** `SlotMap` + `ChildrenDecl` + `RendersCheck` 把"谁能填哪个位置"变成类型错误，运行时只剩三道断言，render 热路径不需要任何权限判断。代价：`ui-slots` 成为全仓最强的类型依赖，改一次契约的编译时间是真实成本。

6. **动态插件的 guard 要正确定级。** 载体是浏览器页面就认命：它不是沙箱。写成"API 纪律 + 可上报的越权事件 + 可卸载的贡献账本"比假装安全有用得多。真要沙箱，就把动态代码放进独立 realm（worker/iframe），然后接受"UI 只能通过消息传递操作"的巨大复杂度税。
