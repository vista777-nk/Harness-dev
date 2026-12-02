# NOTICE — 来源、许可与归属

## 上游项目

- 名称：DeepSeek Harness（DSH）
- 仓库：https://github.com/deepseek-ai/deepseek-harness
- npm 包：`@deepseek-ai/dsh` 及 `@deepseek-ai/dsh-*` 系列
- 版本：`0.2.2-rc.5`
- 许可：**MIT License**
- 版权：Copyright (c) 2026 DeepSeek

完整许可文本见本目录 `source/` 各包下的 `LICENSE` 文件，或上游仓库根目录 `LICENSE`。

```
MIT License

Copyright (c) 2026 DeepSeek

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 本副本包含什么

| 部分 | 性质 | 来源 |
|---|---|---|
| `source/packages/**`、`source/apps/cli/**` | 上游源码副本 | 本机 npx 安装目录中 npm 包随附的 `src/` |
| `source/apps/web/{index.html,vite.config.ts,tsconfig.json,product-isolation.ts,katex-fonts.ts}` | 上游源码副本 | GitHub `deepseek-ai/deepseek-harness` master 分支 |
| `source/packages/client/{web,store,ui-primitives,ui-slots,ui-dockkit}/**` | 上游源码副本 | npm registry tarball（`0.2.2-rc.5`），这几个包在本机安装中仅作为 devDependency，未随 npx 落下 |
| `README.md`、`MANIFEST.md`、`NOTICE.md`、`docs/**` | 原创分析文档 | 基于源码阅读撰写 |

## 对上游代码做过的处理

1. **未修改任何源码内容**（无插入注释、无重排、无转译）。
2. 仅做文件级筛选：保留 `src/`、`package.json`、`locale/`、`README.md`、`LICENSE`；剔除 `lib/`（编译产物）、`dist/`、`.js.map`、测试与构建脚本。
3. 剔除了 9 个超过 64KB 的二进制资源文件（webp 引导图、woff2 字体等），未做任何转码。
4. 按各包 `package.json` 的 `repository.directory` 还原 monorepo 目录结构。

因此本副本中 `source/` 下的文本内容与上游对应版本逐字节一致（除上述未收录的文件外）。

## 商标与归属

"DeepSeek"、"DeepSeek Harness"、"DSH" 等名称与标识归 DeepSeek 所有。本副本仅用于技术学习与架构参考，不代表 DeepSeek 官方立场，也不构成任何形式的授权、背书或合作声明。若你在自己的产品中复用其设计或代码，请遵守 MIT 许可的署名要求，并避免让用户误以为你的产品与 DeepSeek 官方相关。
