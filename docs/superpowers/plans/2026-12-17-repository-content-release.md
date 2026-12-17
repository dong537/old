# 仓库文章维护与腾讯云静态发布

日期：2026-12-17
状态：实现完成，等待 main 分支 CD 验证

## 目标与成功标准

- 站点维护者在仓库中维护科普、行业资讯和机构资料文章，变更经过 Git 审阅后合并到 `main`。
- `main` 上的变更继续使用现有腾讯云静态站工作流构建、发布并执行线上 smoke。
- 只有经过来源与内容复核、状态为 `published` 的文章进入公开目录、详情路由、机构详情关联和 sitemap。
- 数据采集快照、人工编辑文章和脚本生成投影继续分开维护。
- 本方案不增加在线编辑器、写入 API、数据库、独立 CMS 服务、后台进程或新云资源。

## Source of Truth 与数据流

- 政策官方接口快照继续由 `public/data/policy-content/` 与既有采集、校验流程维护，不把人工文章正文混入快照。
- 人工维护的文章以 `content/editorial-articles/*.json` 为唯一来源，当前内容类型为 `knowledge`、`news`、`product`，状态为 `draft` 或 `published`。
- `lib/editorial-content.ts` 校验 schema、标识、日期、正文引用、来源 URL 和稳定机构关联。内容无效会令读取和构建失败，不以空集合掩盖错误。
- 公开路由 `app/zixun/wenzhang/` 只读取已发布文章。详情路由通过已发布 slug 列表静态生成；未发布 slug 不会导出。文章目录在没有已发布文章时保留 `noindex`，导航与机构详情文章区块只在存在相应已发布内容时显示。
- 机构文章使用 `institutionId` 与公开民政部目录中的稳定 MCA ID 精确关联。禁止按名称猜测、自动关联或将产品资料推断成机构事实。
- Next.js 静态导出生成 HTML，`scripts/generate-sitemap.ts` 从导出中读取可索引页面并添加 self-canonical；腾讯云只托管版本化导出，不负责编辑或内容权限。

## 模块边界与字段契约

- 文章输入、状态、来源和机构关联由 JSON 文件持有；校验及查询由 `lib/editorial-content.ts` 负责；列表、文章详情和机构关联由页面与组件渲染；GitHub Actions 负责验证与发布。
- 文章必须保留二级标题和逐段来源引用。每段 `sourceIds` 对应 `sources[].id`，发布内容的来源须提供 HTTPS 原文链接和资料日期。
- 发布文章需有非空标题、摘要、作者标签、发布日期、更新时间、资料时点、正文小节和段落来源。日期采用 `YYYY-MM-DD`，发布日期不晚于更新时间，资料时点不晚于更新时间。
- `institutionId` 为空表示没有机构关联；非空时必须是具有公开详情的稳定 MCA ID。`product` 文章发布时必须有此 ID。
- 草稿可保留空作者、日期、链接和待复核正文，但不会生成公开页面。文件仍必须满足 JSON 和结构校验。
- 三篇现存 PDF 整理稿保存在 `content/editorial-articles/` 并保持 `draft`；目前没有对应 PDF 原件的公开 URL，因此不将原件文件名伪装成公开来源链接。

## 发布、失败与回滚

1. 在 `content/editorial-articles/` 新建或修订一个 JSON 文件，使用稳定、唯一的 `id` 与 `slug`。
2. 来源复核和内容编辑完成后，将状态改为 `published`，补齐发布字段，并验证每段来源引用和机构关联。
3. 本地运行 `npm run typecheck`、`npm test` 和静态 `npm run build`，检查文章详情、来源、canonical、sitemap 与草稿隔离。
4. 查看 Git 暂存区，只提交文章和相关实现，不提交原始私有资料、密钥、本机预览产物或 `public/data/` 生成数据改动。
5. 合并到 `main` 后，`.github/workflows/deploy-preview.yml` 运行发布检查、构建、打包、腾讯云静态发布和线上 smoke。需要核对运行 SHA、release 标记、文章目录及详情路由。
6. 校验、构建或线上 smoke 失败时不报告发布成功。内容回滚通过恢复文章 JSON 的前一版本并重新发布；静态站按既有流程回退到上一份通过 smoke 的 release。

## 未来知识库兼容性

文章正文、资料时点、来源 ID 和机构 ID 保存在页面之外的结构化文件中，后续可作为经人工审核的知识库输入。当前没有生成式写作服务、自动事实关联、在线草稿预览或持续更新接口；未来接入须先定义独立的数据与审核边界。
