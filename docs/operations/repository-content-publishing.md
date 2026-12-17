# 内容文件维护与发布

站点文章由仓库 JSON 文件维护，合并到 `main` 后使用既有腾讯云静态站 CD 发布。这里没有在线管理端、草稿预览服务、账号或浏览器写入接口。`cms/` 中的 Payload 代码是停用的历史原型，不在发布链路内。

## 数据放置位置

- 科普、行业资讯和机构资料文章放在 `content/editorial-articles/*.json`。文章字段和校验逻辑见 `lib/editorial-content.ts`。
- `public/data/policy-content/` 是官方政策平台的版本化接口快照。不要把人工改写的文章正文混入快照文件。政策快照更新沿用原有采集与校验流程，保留官方来源、文号和发布时间语义。
- 机构详情与来源字段由各自受控数据集维护。不要直接改 `public/data/` 中脚本生成的文件来替代原始来源或跳过校验。
- PDF 等本地参考原件只作为编辑核验材料。只有能提供稳定、可访问的来源 URL 和资料日期时，才能作为公开文章的来源引用。文件名或本机路径不能代替公开链接。

## 文章 JSON 字段

根对象使用 `schemaVersion: 1`，并包含以下字段：

| 字段 | 作用 |
| --- | --- |
| `id` | 稳定文章标识，全局唯一 |
| `slug` | 公开 URL 标识，全局唯一，只允许小写字母、数字和连字符 |
| `kind` | `knowledge` 科普、`news` 行业资讯、`product` 机构资料 |
| `status` | `draft` 草稿或 `published` 已发布 |
| `title`、`summary` | 文章标题和目录摘要 |
| `authorLabel` | 整理者或作者显示名称 |
| `publishedAt`、`updatedAt` | 发布日期和最后更新时间，格式为 `YYYY-MM-DD` |
| `evidenceAsOf` | 文章事实依据的资料时点，格式为 `YYYY-MM-DD` |
| `region` | 适用地区，没有明确地区时为 `null` |
| `institutionId` | 可选的稳定 MCA 机构 ID，没有明确关联时为 `null` |
| `tags` | 主题标签数组 |
| `sections` | 正文二级标题及段落，保留文章结构 |
| `sources` | 来源条目，提供 HTTPS URL、资料日期和类型 |

每个 `sections[].paragraphs[]` 段落使用 `text` 和 `sourceIds`。每个来源使用 `id`、`title`、`type`、`url`、`observedAt` 和 `referenceFileName`。发布内容的每个段落必须引用至少一个已存在的来源 ID；来源须有 HTTPS 原文链接和资料日期。不要在没有来源时删除二级标题或用泛化文字填充正文。

`institutionId` 只能填写 `public/data/mca-catalog/` 中拥有公开详情的精确稳定 ID。关联由 ID 确认，不能凭名称相似推断。已发布的 `product` 文章必须关联机构；其他文章未关联时填 `null`。

## 从草稿到发布

新建 JSON 文件时使用唯一 `id` 和 `slug`。编辑或来源尚未复核的稿件保持 `status: "draft"`，可以将作者、日期、来源 URL 和资料时点保留为 `null`。草稿不会出现在公开列表、导航、机构详情、sitemap 或静态详情路由中。

发布前将 `status` 改为 `published` 并补齐有效作者、发布日期、更新时间、资料时点、正文和来源。发布日期不能晚于更新时间，资料时点不能晚于更新时间；段落引用必须指向文件中已定义的来源。字段无效、来源不完整、关联机构没有公开详情或 slug 重复都会让校验/构建失败。

现有三篇由 PDF 整理的稿件仍为草稿。它们的文件名仅用于编辑者识别参考材料，不能作为公开来源链接，且不会出现在网站上。

## 公开路由和机构关联

- 文章目录：`/eldercare/zixun/wenzhang/`
- 文章详情：`/eldercare/zixun/wenzhang/{slug}/`
- 发布的机构资料文章也会按显式 `institutionId` 出现在对应机构详情页。未发布文章和同名机构不会被自动关联。
- 文章导航只在存在已发布文章时显示。目录没有已发布内容时保留空状态并设置 `noindex`。
- `npm run build` 导出可发布的文章详情页；`scripts/generate-sitemap.ts` 从可索引 HTML 中生成 sitemap 并写入 self-canonical。部署 smoke 会验证文章目录及当次导出的文章详情页。

## 验证和腾讯云发布

在项目根目录运行：

```powershell
npm run typecheck
npm test
$env:NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare'
npm run build
```

构建完成后检查导出中的文章标题、正文、来源、canonical、sitemap 和路由。草稿不能出现在导出内容中，也不能生成详情页。实际 CD 以 `.github/workflows/deploy-preview.yml` 为准：推送或合并到 `main` 后，工作流运行测试和构建，发布到既有腾讯云静态站，再核对 release 标记、路由与公开数据。GitHub 推送本身不代表部署成功，必须查看工作流和线上 smoke 结果。

提交前检查 `git status` 与暂存 diff，只纳入本次文章和相关代码/文档，不提交 `data/private/`、密钥、本地原件或构建产物。内容回滚通过恢复该 JSON 文件的前一版本并重新发布；线上版本回滚沿用现有静态 release 回退流程。
