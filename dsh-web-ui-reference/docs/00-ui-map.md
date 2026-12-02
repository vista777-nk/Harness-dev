# 界面地图：从看到的控件找到源码

这份表按"你在 Web UI 上看到的区域"组织，直接指到包与关键文件。路径相对 `source/`。

---

## 整体骨架

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 三栏外壳、拖拽调宽、抽屉 | `packages/client/ui-layout` | `src/client/AppFrame.tsx`、`columns.ts`、`AppFrame.module.css` |
| 浏览器标签页标题 | `packages/client/ui-layout` | `src/client/DocumentTitle.tsx` |
| 主题/字号的 DOM 投影 | `packages/client/ui-layout` | `src/client/theme-presenter.ts` |
| 引导页（插件加载中的那个页面） | `packages/client/web` | `src/boot-page.ts`、`boot-page.module.css` |
| 所有区域的可替换点 | `packages/extensions/cordis-client-runner` | `src/client/slot-catalog.ts`（插槽总目录，grep 插槽名） |

## 左栏

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 左栏容器、折叠/抽屉、头部按钮 | `packages/client/ui-sidebar` | `src/client/SidebarRoot.tsx`、`HeaderLeadingControls.tsx` |
| 工作区选择器、工作区/会话行 | `packages/client/ui-workspace` | `src/client/WorkspacePicker.tsx`、`src/client/rows/WorkspaceBrowser.tsx`、`rows/Rows.tsx` |
| 文件树、文件操作 | `packages/client/ui-sidebar-files` | `src/client/` |
| 会话作用域适配（React 侧） | `packages/client/ui-session` | `src/client/session-provider.tsx` |

## 右栏

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 右栏容器、Tab 注册与持久化 | `packages/client/ui-sidebar-right` | `src/client/tab-registry.ts`、`session-view.ts`、`tab-inventory.ts` |
| 文件/文档预览 | `packages/client/ui-sidebar-documentpreview` | `src/client/` |
| 终端面板 | `packages/client/ui-sidebar-terminal` | `src/client/` |
| 内置浏览器视图 | `packages/client/ui-sidebar-browser` | `src/client/` |

## 会话主体

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 聊天视图、滚动跟随、回合导航 | `packages/client/ui-chat` | `src/client/chat/ChatView.tsx`、`use-chat-scroll.ts`、`use-chat-viewport.ts`、`TurnNavigator.tsx` |
| 消息/过程/工具节点的视图定义 | `packages/client/ui-chat` | `src/client/conversation-nodes/`（`process-groups.ts`、`message.ts`、`assistant.ts`…） |
| 代码围栏按语言分层渲染 | `packages/client/ui-chat` | `src/client/fence/FenceLayers.tsx`、`register.ts` |
| 通用节点模型与分组投影 | `packages/client/ui-conversation` | `src/client/conversation/`、`src/client/contract/` |
| 工具调用卡片 | `packages/client/ui-tool` | `src/client/apply.ts`、`src/client/tool/` |
| Markdown 与代码块基础件 | `packages/client/ui-primitives` | `CodeCard.tsx`、`DiffBlock.tsx`、`TerminalBlock.tsx`、`code-highlighting.ts` |

## 输入区

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 输入框、提交策略、编辑器 | `packages/client/ui-conversation` | `src/client/input/`（`editor/`、`machine.ts`、`prompt.ts`、`submission-policy.ts`） |
| `@` 触发的引用菜单 | `packages/client/ui-input-trigger` | `src/client/MenuView.tsx`、`controller.ts` |
| 斜杠命令 | `packages/client/ui-commands` | `src/client/` |
| 模型选择器 | `packages/client/ui-model-selection` | `src/client/` |
| 附件上传/预览 | `packages/client/ui-attachment` | `src/client/` |
| 文件拖入 | `packages/client/ui-file-drag` | `src/client/` |
| 等待态接管输入框 | `packages/client/ui-user-questions`、`ui-approval` | 各自 `src/client/` |

## 面板与流程

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 计划模式面板 | `packages/client/ui-plan` | `src/client/` |
| 目标（Goal） | `packages/client/ui-goal` | `src/client/` |
| 子代理树/详情 | `packages/client/ui-subagent` | `src/client/` |
| 定时任务 | `packages/client/ui-schedule` | `src/client/` |
| 轨迹与耗时 | `packages/client/ui-trajectory` | `src/client/TrajectoryTable.tsx` |
| 工作流运行 | `packages/client/ui-workflow-run` | `src/client/` |
| 交付物卡片 | `packages/client/ui-deliverables` | `src/client/` |

## 设置与元功能

| 界面区域 | 包 | 关键文件 |
|---|---|---|
| 设置页外壳与分区路由 | `packages/client/ui-settings` | `src/client/` |
| 通用/模型/账户/子代理等分区 | `packages/client/ui-settings-*` | 每个分区一个包 |
| 外观与字体 | `packages/client/ui-theme` | `src/client/AppearanceRow.tsx`、`FontFamilyRow.tsx`、`FontSettingsGroup.tsx` |
| 插件管理 | `packages/client/ui-plugin-manager` | `src/client/PluginManagerPage.tsx`、`manager-store.ts` |
| 插件市场 | `packages/client/ui-plugin-market` | `src/client/` |
| 快捷键总览 | `packages/client/ui-shortcuts` | `src/client/` |
| 右键菜单 | `packages/client/ui-context-menu` | `src/client/` |
| 基础控件（按钮/弹窗/菜单/提示…） | `packages/client/ui-primitives` | `src/*.tsx` + 同名 `.module.css` |
| 品牌字标与图标 | `packages/client/ui-brand-official` | `src/client/`、`ui-primitives/BrandWordmark.tsx`、`FishLogo.tsx` |
| 账户通知 | `packages/client/ui-account-notifications` | `src/client/` |
| 消息点赞/点踩 | `packages/client/ui-message-feedback` | `src/client/` |
| 密钥掩码显示 | `packages/client/ui-secret-mask` | `src/client/` |

---

## 反查技巧

**从界面文案反查组件**（最快）：

1. 在界面上看到一句文案（例如"回到底部"）；
2. 直接在源码里 grep 这句中文：`grep -rn "回到底部" source/packages --include=*.ts`；
3. 命中 `packages/client/ui-chat/src/client/locale.ts:99`：`'chat.toBottom': '回到底部'`；
4. 再用 `t('chat.toBottom')` grep 一遍，就定位到组件（`ChatView.tsx`）。

界面文案在 `src/client/locale.ts` 里按语言分区维护（8 种：`en/zh/ja/es/fr/pt/de/ru`），**不是** JSON。`locale/*.json` 只存插件的标题与描述（给插件市场展示用）。这招几乎百发百中，因为所有可见文字都走 `t()`。

**从插槽名反查贡献者**：

```bash
# 在 source/ 里找谁注册了这个插槽
grep -rn "register({ name: 'sidebar'" source/packages/client --include=*.ts
```

**从包名找入口**：每个客户端包的 `src/index.ts` 是 host 半边（通常空实现），`src/client/index.ts` 是浏览器半边，注册逻辑都在后者。
