# SEO、前端无障碍与预览发布计划

日期：2026-12-13
状态：代码与本地构建已完成，待推送及线上部署验证

## 目标与范围

- 修复公开静态站审查确认的面包屑文字对比度、返回顶部键盘焦点和重复主地标问题。
- 让首页、政策、安全教育与机构目录的首屏初始 HTML 包含真实可读内容，不以加载提示作为主要内容。
- 保证生成的 sitemap 仅收录可索引页面，并给公开页面写入正确的 self-canonical 和与可见资料一致的结构化数据。
- 让腾讯云预览发布工作流按当前公开路由做产物和线上 smoke check，且在切换线上 release 前完成本地产物检查。
- 用户与任务：面向查询养老机构、政策资料和官方来源的公众用户，首屏能直接辨认资料并继续查询。
- 不在本轮创建或迁移正式站、CMS 生产资源、域名、数据库或云服务。

## Source of Truth 与边界

- 公开站数据来自仓库内已审核的静态投影与版本化清单；CMS 的草稿和内部字段不进入公开静态路由。
- 搜索条件仍由 URL 查询参数表达；首次静态渲染使用默认目录数据，客户端增强读取当前 URL 并保持筛选、分页和浏览器返回语义。
- Next.js App Router 页面负责组合，目录数据查询继续复用既有 domain/query 函数，页面组件只承载展示与交互。
- SEO 输出由 Next metadata 和静态导出后处理共同负责；后处理以实际导出的 HTML 为准，不依据路由文件名猜索引状态。
- `deploy-preview.yml` 是当前唯一 CD 部署入口，目标为 `https://124.223.86.157/eldercare/`；它只构建根站静态导出。
- CMS 位于独立 `cms/` Next/Payload 应用，须单独通过其项目脚本验证；本工作流不发布 CMS，也不发布正式域名。

## 模块与接口

- `lib/static-indexing.ts` 提供静态 HTML 的 robots noindex 检查、路由 URL 规范化和 self-canonical 写入。
- `scripts/generate-sitemap.ts` 读取 Next 导出目录，过滤不可索引 HTML，写 canonical 并生成 sitemap index 与分片。
- 目录页面继续通过 `lib/*directory` 的纯查询函数处理类型、关键词和页码；默认结果须存在于生成的静态 HTML。
- GitHub Actions 的构建 job 在上传 artifact 前验证必需公开页与数据文件；部署 job 在 `main` push 或手动 `deploy=true` 且 artifact 检查成功后切换预览 release，线上仍校验 release marker 与页面响应并保留回滚。

## 失败模式与回滚

- 缺失或无效的公开静态数据、空 sitemap、canonical 异常、noindex 页面进入 sitemap、公开页面缺失均令构建失败。
- URL 查询参数异常继续由现有 query 函数规范化，不将无效页码、未知类型静默视作成功结果。
- release 切换后的 smoke check 失败必须回滚到之前的 release；产物存在性检查提前到切换前，避免用线上回滚处理构建合同错误。
- 回滚使用 GitHub Actions 既有发布回滚步骤和上一版本 marker，不删除当前部署数据或用户工作区数据。

## 验证与交付

- 静态测试：SEO metadata/sitemap、目录查询、路由入口及公开输出测试。
- 工程检查：根站 typecheck、tests、静态 build、output check；CMS 按 `cms/package.json` 中真实脚本单独检查。
- 浏览器：检查首页、机构目录、政策目录、机构详情和政策详情的 1440x900、390x844、320x844，覆盖搜索/筛选、详情、返回、键盘焦点、200% zoom 和横向溢出。
- 发布：推送到 canonical GitHub `main` 自动触发腾讯云预览 workflow；记录 workflow run 与线上 release marker。无正式站或 CMS 的部署声明。
- 浏览器自动化主机不可用，本轮未完成真实浏览器验收；静态构建与公开产物扫描已通过。
- 本轮视觉规则来源：SEO 审计技能 2.5.0 与前端 a11y/perf/consistency auditor 1.0；日期 2026-12-13。浏览器评估使用 frontend-generation-eval 的真实交互和响应式检查要求。

## 兼容性与未决边界

- 不把业务内容写死进新 UI；目录首屏由现有公开投影生成。
- 不修改内容 ID、日期语义、来源、地区或机构关联关系。
- 关键目录信息须保留在初始 HTML 中，客户端只负责 URL 筛选增强。
- 新 sitemap/canonical 处理不改变知识库上传、审核、增量发布、自动关联或初始 HTML 内容源。
- 正式域名部署和 CMS 生产部署需要各自明确且可验证的发布目标，当前腾讯云预览 workflow 不代表二者已上线。
