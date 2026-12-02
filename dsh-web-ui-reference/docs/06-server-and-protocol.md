# 从 `dsh web` 到 `/api`：Host 服务端与浏览器协议

DSH Web 的服务端只做三件事：绑定一个地址、把一套路由表挂到 `node:http` 上、在渲染 index 时把浏览器启动所需的全局数据插进 HTML。其余一切都在路由表里以"谁注册谁负责"的方式拼装。

## 1. `dsh web` 到底启动了哪些东西

### 命令行走的是 profile，不是子命令

`dsh web` 只是 `dsh --profile web` 的简写（`apps/cli/src/args.ts:13`）。launcher 只解析"启动哪个 profile"，剩下的 argv 原样交给树内的应用插件（`apps/cli/src/args.ts:4-11`）。profile boot 把补丁层叠起来再挂载：bundle 层按 `dsh.profile.bundles` 顺序、profile 自己的 `cordis.patch.yml`、`--patch` overlay、遥测开关，最后在空的根配置上 mount（`apps/cli/src/profile-boot.ts:1-6`），入口是 `boot(NAME, rootConfig, readProfilePatches(...), …)`（`apps/cli/src/profile-boot.ts:336`），随后 `PluginPackages` 接管插件包解析（`apps/cli/src/profile-boot.ts:342`）。

web 这一层由 bundle 包的清单声明：`packages/bundle/web-app/package.json:49-56` 的 `dsh.bundle.patch` 列了一个 `cordis.patch.yml` 加四个 preset，按顺序应用。**patch 文件本身不在本次镜像的源码里**——这一层最需要"看实际部署组合"，源码只给出声明。

### 三个插件依次接管

```mermaid
sequenceDiagram
    autonumber
    participant S as web-startup
    participant W as web-app
    participant H as host-webserver
    participant C as client-connection
    S->>S: 解析 --host/--port/--public-url/--tls-*/--no-open
    S-->>W: provide webStartup
    W->>H: inject ['webServer'] → 读 host/protocol
    H->>H: Service.init: createServer + listen
    W->>W: plugin(FrontendStatic, { distIndex })
    C->>H: register prefix /api，exact /connect
    W->>W: loader.await() → audit → 打印 URL
```

**`web-startup` 是普通插件**，`inject = ['cmdlineArgs']`（`packages/bundle/web-app/src/startup.ts:20`）。它的 `apply` 建 commander 程序，解析后 `provide('webStartup', …)`（`packages/bundle/web-app/src/startup.ts:114-121`）。注意 `--help` 或用法错误时不提供这个服务，所以读它的行必须懒读。

`--host` 的通配地址在命令行层就抛，错误文本把理由写全了：**绑定所有接口等于把 RCE 暴露给网络，所以这不是可配置项**（`packages/bundle/web-app/src/startup.ts:95-97`；schema 层还有一道，`packages/host/webserver/src/index.ts:357-364`）。

**`web-app` 是 glue**，`inject = ['webServer']`（`packages/bundle/web-app/src/index.ts:52`）。`apply` 里做五件事：校验绑定地址能否表达成 URL（带 interface zone id 的地址需要显式 `--public-url`，`packages/bundle/web-app/src/index.ts:191-196`）；非回环 + 明文 HTTP 时警告（`packages/bundle/web-app/src/index.ts:197-199`）；`provide('webApp', …)`（`packages/bundle/web-app/src/index.ts:205`）；`ctx.plugin(FrontendStatic, { distIndex })`（`packages/bundle/web-app/src/index.ts:206`）；注册 `DSH_WEB_URL` 并等待打印时机（`packages/bundle/web-app/src/index.ts:207-260`）。

**`frontend-static` 抢 fallback 座位**，`inject = ['webServer','connection']`（`packages/host/frontend-static/src/index.ts:31`）。dist 位置不是配置项而是工作区知识——用 `createRequire(import.meta.url)` 从 `@deepseek-ai/dsh-web-frontend/package.json` 推出 `dist/index.html`（`packages/bundle/web-app/src/index.ts:123-131`）。注释解释了为什么不校验存在性（`packages/bundle/web-app/src/index.ts:116-122`）：fallback 是请求时才读文件，静态 worker 预览页自带页面、根本走不到这个座位，所以不装 dist 也能启动。

### token 从哪来，在哪校验

URL 里的 token 不是配置项，是**每个进程一次**的随机量：`processLaunchToken(owner)` 用 `randomBytes(32)` 生成后存进一个 `WeakMap`，`owner` 是 root context（`packages/client/connection/src/browser-auth.ts:61-67`、`packages/client/connection/src/index.ts:139`），所以 Connection 插件重载不会换 token。

打印前的最后一步是 `connection.authenticatedUrl(webUrl)`（`packages/bundle/web-app/src/index.ts:228`），实现只有五行（`packages/client/connection/src/browser-auth.ts:244-248`）。校验发生在 index 请求上，且**一次 GET 就换掉**：

> `packages/client/connection/src/browser-auth.ts:263-278`（节选）
```ts
  authorizeIndex(req: ConnectionIndexRequest, res: ConnectionIndexResponse, secure = false): boolean {
    const url = new URL(req.url ?? '/', 'http://dsh.invalid')
    const tokens = url.searchParams.getAll(TOKEN_QUERY)
    if (tokens.length > 0) {
      const authority = requestAudience(req.headers, secure)
      if (req.method === 'GET' && url.pathname === '/' && tokens.length === 1
        && authority !== undefined && tokenMatches(tokens.join(''), this.launchToken)) {
```

命中后写 303 到 `./`（去掉 token）并下发 HMAC 签名的 `dsh-auth-<authority 哈希>` cookie；cookie 有效则直接放行 index；两者都不成立则返回最小 401。四个细节值得抄：**token 只允许出现一次**（`tokens.length === 1`，重复参数即失败）；**比较用 `timingSafeEqual`**（`packages/client/connection/src/browser-auth.ts:110-114`）；**cookie 靠持久 secret 签名**（secret 存凭据库，`packages/client/connection/src/browser-auth.ts:14`），进程重启后已签发 cookie 仍有效，但换 authority 就换 cookie 名（`packages/client/connection/src/browser-auth.ts:116-118`）；**`Secure` 只取决于本监听器是否 TLS**，不看 `publicUrl`、不看 forward 头（`packages/client/connection/src/browser-auth.ts:256-261`）。

### 打印发生在"树稳定之后"

`web-app` 先 `connectionCtx.get('loader')?.await()`，再 `auditStartupEntries(…, 'dsh web', …)`，最后确认 `webServer` 与 `connection` 仍在才打印（`packages/bundle/web-app/src/index.ts:244-257`）。理由在注释里（`packages/bundle/web-app/src/index.ts:218-224`）：URL 行是一个 readiness 信号，supervisor 看到就发请求；如果兄弟行（比如 `/api` 路由的属主）还没挂完就打印，会得到一个 404。浏览器交接用子进程跑 `open` 并清洗环境变量（`packages/bundle/web-app/src/index.ts:133-143`），避免把 Harness 凭据传给第三方进程。

## 2. host-webserver 的设计

### 两种路由，一条匹配规则

路由有 `kind: 'exact' | 'prefix'` 两种（`packages/host/webserver/src/index.ts:48-49`）。`handler` 拿到原始 `IncomingMessage`/`ServerResponse`，**响应生命周期完全归它**——注释原话："Owns the full response lifecycle (may hold the response open, e.g. SSE)."（`packages/host/webserver/src/index.ts:56-57`）。这不是偷懒，是 SSE 与 upgrade 的前提：框架一旦替你 `end()`，长连接就没有生存空间。

另一种是 `resource: (request: Request, peer?) => Promise<Response>`（`packages/host/webserver/src/index.ts:60-74`）：Fetch 形状，能同时服务 HTTP 请求与进程内读取（`readResource`，`packages/host/webserver/src/index.ts:500-510`）。静态资源走这条路，因为它要 304/ETag/HEAD 这些语义。非 GET/HEAD 在 resource 分支被 405 挡掉且不读 body（`packages/host/webserver/src/index.ts:673-677`）。

匹配顺序是 exact → 最长 prefix → fallback（`packages/host/webserver/src/index.ts:650-663`）。前缀比较用 `pathname !== prefix && !startsWith(prefix + '/')`，所以 `/api` 不会误吞 `/apifoo`。

### fallback 只允许一个属主

`registerFallback` 在已占位时直接抛 `fallback already registered`（`packages/host/webserver/src/index.ts:477-483`）——注释原话"two fallbacks cannot compose"。命名路由允许不同路径共存，但相同 `(kind, path)` 立即抛（`packages/host/webserver/src/index.ts:445-452`）：路由模式是组合级契约，冲突就是配置错误。

### gzip 是可选件，而且知情地跳过流

`compression` 默认 `'none'`（`packages/host/webserver/src/index.ts:119-120` 的 `@default 'none'`，schema 在 `packages/host/webserver/src/index.ts:373`）。开启后装一个 Express 风格中间件，过滤条件写得很具体：

> `packages/host/webserver/src/index.ts:244-252`（节选）
```ts
    filter(request, response) {
      if (response.getHeader('content-range') !== undefined) return false
      const contentType = response.getHeader('content-type')
      if (typeof contentType === 'string' && contentType.toLowerCase().startsWith('text/event-stream')) return false
      if (typeof contentType === 'string' && /^multipart\/form-data(?:;|$)/i.test(contentType)) return true
```

三条都是踩过的坑：`content-range` 说明响应是分片（压缩会让 range 语义失效）；`text/event-stream` 压缩会引入缓冲，SSE 就不再实时；multipart 强制压（下载大文件时才需要省带宽）。中间件还会伪造一份请求副本改写 `accept-encoding`（`packages/host/webserver/src/index.ts:257-265`），而不是改原请求。最后一道兜底在监听器里（`packages/host/webserver/src/index.ts:543-559`）：`handle()` 的 rejection 记日志 + 400（已发头则 `destroy`），绝不变 unhandled rejection。

## 3. index 注入表与两个渲染器

每次渲染 index、每次 worker 取 boot payload，都会**重新收集**一张表：

> `packages/host/webserver/src/index.ts:34-45`（节选）
```ts
  interface Events {
    /**
     * Collect the structured index injection table for the page `peer` speaks
     * for. Emitted on every index render and every worker boot-payload
     * request; listeners push their current rows, so a row's data is read
     * fresh at emit time.
     * @mode emit
     */
    'webserver/index-inject'(table: IndexInjection[], peer: PeerScope): void
  }
```

行的类型是封闭联合（`packages/host/webserver/src/injections.ts:15-31`）：`global` / `script` / `script-src` / `script-preload` / `style` / `html`，全部**纯 JSON 可序列化**。理由写在 `packages/host/webserver/src/injections.ts:1-9`：一张表要喂两个渲染器。

| 渲染器 | 用在哪 | 位置 |
| --- | --- | --- |
| `renderIndexInjections(html, rows)` | 服务端把行渲染成 HTML 文本 | `packages/host/webserver/src/injections.ts:96-119` |
| `applyIndexInjections(rows, loadScript)` | 页面侧按表顺序执行（worker / 桌面壳） | `packages/client/web/src/apply-injections.ts:18-51` |

服务端渲染把 head 行插到 `<head>` 之后、body 行插到 `<body>` 之后（缺标签时分别前置/后置，`packages/host/webserver/src/injections.ts:106-117`），最后追加一条就绪尾脚本（`packages/host/webserver/src/injections.ts:86`）。页面侧解释器按 `switch (row.kind)` 逐行执行，全局行先于后续脚本行——"表顺序即执行顺序"（`packages/client/web/src/apply-injections.ts:4-5`）。

两个刻意的安全细节：`global` 行的 JSON 把 `<` 转义成 `\u003c`，防止字符串闭合 `</script>`（`packages/host/webserver/src/injections.ts:49-56`）；`script`/`style` 行的"不得含 `</script`"约束只写在类型注释里——这类行本质是受信代码注入，框架无法也不该消毒。

表达不了的东西还有逃生通道 `tapIndex(transform)`（`packages/host/webserver/src/index.ts:519-525`），在结构化行之后按注册顺序跑裸 HTML 变换。`renderIndex` 就是这两段的组合：

> `packages/host/webserver/src/index.ts:738-740`
```ts
  renderIndex(html: string, peer: PeerScope): string {
    return this.applyIndexTaps(renderIndexInjections(html, this.collectIndexInjections(peer)))
  }
```

### 为什么注入需要知道 peer

`renderIndex` 的第二个参数是 `PeerScope`——页面代表谁。`frontend-static` 这样传：

> `packages/host/frontend-static/src/index.ts:159-164`（节选）
```ts
      () => peer === undefined ? authorizeIndex(request) : undefined,
      html => ctx.webServer.renderIndex(html, peer ?? ctx.connection.browserPeer)
        .replace(/<head(?:\s[^>]*)?>/i, open => `${open}<base href="./">`),
```

对 HTTP index 请求，peer 是 `connection.browserPeer`（`packages/client/connection/src/rpc-host.ts:94` 创建的那个 owner principal）；对进程内读取，peer 是调用方准入的那个。**注入表因此可以按 peer 不同而不同**——比如只在某个 peer 具备某能力时才注入对应全局量。同理，`<base href="./">` 在这里注入而不是写在静态文件里，是为了让 dist 既能挂根路径，也能挂反向代理的任意前缀。

## 4. 客户端连接层

三条通道共用一个前缀：

> `packages/client/connection/src/index.ts:143-158`（节选）
```ts
    webCtx.on('webserver/index-inject', (table) => {
      table.push({ kind: 'global', name: '__DSH_CONNECTION_RECOVERY__', value: recovery })
    })
    const fetchHandler = connection.createSharedFetchHandler(API_PATH)
    const route: WebRoute = {
      kind: 'prefix',
      path: API_PATH,
      handler: async (req, res) => {
        const admission = connection.admit(req)
```

1. `/api`（prefix，`packages/client/connection/src/api-path.ts:7` 是唯一常量源）——普通 RPC 与上传，先 `admit` 再 `waterfall`（`packages/client/connection/src/index.ts:159-160`）；
2. `/connect`（exact）——把启动 token 换成独立 API operator 凭据（`packages/client/connection/src/index.ts:161-164`、`packages/client/connection/src/browser-auth.ts:314`）；
3. WebSocket——由 `/api` 之下的逻辑通道承载，客户端这样开：

> `packages/client/connection/src/client/socket.ts:56-65`（节选）
```ts
export function openConnectionWebSocket(
  path: string,
  factory: ConnectionWebSocketFactory = url => new WebSocket(url),
  baseUrl?: string,
): ConnectionWebSocket {
  const base = baseUrl ?? (typeof document === 'undefined' ? undefined : document.baseURI)
  if (base === undefined) throw new Error('connection: WebSocket carrier requires streamBaseUrl outside a document')
```

用 `document.baseURI` 而不是 `location.origin`：前缀挂载时 `<base href="./">` 决定的基址才是对的。桌面壳没有 document，必须显式传 `streamBaseUrl`（就是 `apps/web/src/main.ts:24-26` 塞进 `__DSH_TRANSPORT__` 的那个）。

### admit：先围栏，后凭据

> `packages/client/connection/src/rpc-host.ts:128-136`
```ts
  admit(request: ConnectionTrustRequest): PeerAdmission {
    if (!this.isTrusted(request)) return { rejection: 403 }
    if (this.disposed) return { rejection: 401 }
    const secure = this.owner.get('webServer')?.protocol === 'https:'
    if (this.browserAuth.isAuthenticated(request, secure)) return { peer: this.browserPeer }
    const id = this.browserAuth.authenticateApi(request, secure)
    const record = id === undefined ? undefined : this.peers.get(id)
    return record === undefined ? { rejection: 401 } : { peer: record.peer }
  }
```

顺序是有意的：**先 Host/Origin 围栏（403），再凭据（401）**。围栏失败说明请求根本不是发给这个 GUI 的（DNS rebinding、被代理改写的 Host），跟登录状态无关。`secure` 从服务自身的 `protocol` 读，不从请求头推断——`webserver` 的 getter 注释把这点说死了："The value follows configuration, never a socket or a request header, so a consumer reads it before any request and no proxy can change it."（`packages/host/webserver/src/index.ts:415-418`）

## 5. API 控制面的分层

浏览器侧不直接讲"session 事件"，它分三层：`contract/` 定协议 → 客户端服务管状态与重连 → Remote 通道走 `/api` 上的 RPC 与事件。

**第一层是 `contract/` 目录**，四个文件 642 行，几乎全是类型与注释：

| 文件 | 定义 |
| --- | --- |
| `packages/api/session-controller/src/client/contract/session.ts` | `ISession`：会话对外的行为面 |
| `packages/api/session-controller/src/client/contract/snapshot.ts` | `SessionSnapshot`：可观察状态（不含 conversation 数据） |
| `packages/api/session-controller/src/client/contract/events.ts` | 事件窗口与实时 chunk 类型 |
| `packages/api/session-controller/src/client/contract/sessions.ts` | 会话集合 |

`packages/api/session-controller/src/client/contract/session.ts:1-9` 把"类型即协议"写成了纪律：功能包永远看不到具体的 Session 类，读状态走 `useSession`，改行为走这里声明的动词——"Widening this interface is the explicit act of widening what features may do to a session"。

**第二层是客户端服务。** `apply` 的 inject 列表就是它的依赖协议（`packages/api/session-controller/src/client/index.ts:98-106`）：`connection`、`fileUpload`、`typert`、`remote`、`remote.commands`、`remote.session`、`remote.subagents`。它订阅五个 host 事件并起一条可重连的控制流：

> `packages/api/session-controller/src/client/index.ts:116-118`（节选）
```ts
  ctx.remote.$on('api-session/added', (summary) => { sessions.handleSessionAdded(summary) })
  ctx.remote.$on('api-session/removed', (sessionId) => { sessions.handleSessionRemoved(sessionId) })
  ctx.remote.$on('api-session/status', (sessionId, running) => {
```

事件名在 host 侧有单一来源（`packages/api/session-controller/src/remote-events.ts:3-7`），发射点在 `packages/api/session-controller/src/index.ts:225-245`。分工是"事件管增量、查询管基线"：事件只带 `sessionId` 加一个字段，重连后的正确性靠重拉基线而不是重放。

**第三层是历史/投影读取**，用 async generator 把"开窗 + 增量"做成一个流：

> `packages/api/session-controller/src/web/controller.ts:32-34`
```ts
  async *follow(request: SessionFollowRequest, signal: AbortSignal): AsyncIterable<SessionFollowFrame> {
    const sessionId = addressId(request.address)
    const spec = resolveHistoryRequest(request)
```

`follow` 先 `history()` + `projections()` 组出 `type: 'snapshot'` 首帧，`yield` 之后 `yield* queue.items()` 持续吐增量（`packages/api/session-controller/src/web/controller.ts:47-76`）。"首帧快照 + 后续 delta"是 SSE 与 WebSocket 都能承载的最小公共接口，也是浏览器断线后只用一个 cursor 恢复的原因。

还有一条容易忽略的接缝：`ctx.typert.contexts.registerClient('agent', …)`（`packages/api/session-controller/src/client/index.ts:141-147`）把浏览器侧 Session 变成可被工具调用解析的**资源上下文**——协议不只是"页面能调 host"，还包括"host 侧的工具能定位到页面里的某个 agent scope"。

## 6. 鉴权与暴露面

| 维度 | 事实 | 位置 |
| --- | --- | --- |
| 默认绑定 | 回环；`--host` 只能给一个具体本地字面量 | `packages/host/webserver/src/index.ts:98-107`、`packages/bundle/web-app/README.md:69` |
| 通配地址 | 加载期拒绝（命令行 + schema 双道） | `packages/bundle/web-app/src/startup.ts:95-97`、`packages/host/webserver/src/index.ts:357-364` |
| token 位置 | index URL 的 `?token=`，一次 GET 即换 cookie | `packages/client/connection/src/browser-auth.ts:244-248`、`packages/client/connection/src/browser-auth.ts:263-305` |
| 凭据传播 | 打印行带 token；`DSH_WEB_URL` 与模型上下文只有干净 URL | `packages/bundle/web-app/src/index.ts:203-231` |
| 明文非回环 | 启动警告，不阻止 | `packages/bundle/web-app/src/index.ts:197-199` |
| `publicUrl` | 只做广告，不做路由/鉴权/信任 | `packages/bundle/web-app/src/public-url.ts:1-9`、`packages/bundle/web-app/src/index.ts:65-71` |
| Host/Origin 围栏 | 本机与监听地址自动接受，其他权威要 `--trusted-host` | `packages/client/connection/src/index.ts:100-107`、`packages/client/connection/src/rpc-host.ts:129-131` |

`publicUrl` 的语义值得单独说：它替换打印/打开的 URL、`DSH_WEB_URL`、以及 agent 运行时上下文里的 GUI URL，**但不让任何 authority 变得可信**。所以 `--public-url https://app.example/ui/` 必须配 `--trusted-host app.example`，否则浏览器能加载页面、却拿不到 `/api`。这种"广告与信任分离"反直觉但正确：反代后面的 authority 与进程看到的 authority 天然不一致，绑在一起只会逼出一个"信任所有转发头"的后门。

token 放在 URL 而不是头里，代价很明确：**它会进历史记录、Referer、以及任何打印它的地方**。缓解手段是三重：`referrer-policy: no-referrer` + `cache-control: no-store` 随 303 一起下发（`packages/client/connection/src/browser-auth.ts:279-286`）、token 只在根路径接受一次、换完立刻 303 到无 token 的 `./`。

## 对自研 Harness 的取舍建议

1. **让 handler 拥有完整响应生命周期。** 框架一旦替你 `end()`，SSE 与 upgrade 都要另开一条路。DSH 用两套抽屉：原始 `handler` 给流式，`resource` 给静态与 Fetch 语义（`packages/host/webserver/src/index.ts:52-74`）。代价是使用者要判断该用哪个，收益是不必为长连接发明第二套服务器。

2. **fallback 必须独占，命名路由允许组合。** 两个 SPA 托管者无法共存，这个约束应在注册时抛（`packages/host/webserver/src/index.ts:477-483`），而不是让请求随机落到其中一个。

3. **把 index 注入做成"纯数据行 + 两个渲染器"。** 这条几乎零成本，收益是整个启动协议可在 worker、桌面壳、静态页三种载体上复用（`packages/host/webserver/src/injections.ts:1-9`、`packages/client/web/src/apply-injections.ts:4-5`）。纪律只有一条：行里不许出现函数、DOM 节点或闭包。

4. **auth 放在路由之前，不要放在 handler 里。** `/api` 的 `admit` 与 `/connect` 的 token 交换都在匹配后的第一跳完成（`packages/client/connection/src/index.ts:149-157`），任何新加路由自动继承。反过来，每个 handler 自己校验，漏一个就是洞。

5. **凭据用一次性交换，而不是长期 bearer。** URL token 只换 cookie，之后所有请求（含 WebSocket）都用签名 cookie。代价是维护签名密钥与 cookie 名（authority 哈希），收益是 token 不在每次请求里重复暴露。

6. **`--public-url` 与信任名单分开。** 一个 flag 同时决定"广告地址"和"信任谁"，反代部署就只有两个坏选择：放弃代理，或信任所有转发头。DSH 明确写了 advertisement grants no trust（`packages/bundle/web-app/src/index.ts:65-71`），值得照抄。
