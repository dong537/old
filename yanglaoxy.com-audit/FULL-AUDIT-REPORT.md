# 养老信源 Claude SEO 扫描报告

扫描时间为 2026-12-31。扫描器为 Claude SEO Runtime 2.5.0。

## 范围与版本

- 线上主页面为 https://yanglaoxy.com/eldercare/。
- 本地仓库分支为 seo/fix-audit，HEAD 为 51e45818。GitHub main 当前为 5ea59e98，HEAD 比 main 多 1 个提交。
- 检查了根路径、主首页、站点地图、文章样例、公开数据端点、Nginx 候选配置和当前分支源码。
- 站点地图列出 44,178 个 URL。未逐页抓取这 44,178 个 URL。本轮覆盖首页、5 篇文章样例、主要目录和数据端点。
- 本轮没有修改应用、数据、部署配置或工作流代码。

## 评分

Claude SEO 的权重为技术 22%、内容 23%、页面优化 20%、结构化数据 10%、性能 10%、AI 搜索准备度 10%、图片 5%。

| 类别 | 分数 | 扫描证据 |
| --- | ---: | --- |
| 技术 SEO | 65 | 子路径站点地图有效，首页可抓取。根路径索引入口缺失，HTTPS 根路径仍是 200 过渡页。 |
| 内容质量 | 76 | 抽样文章有来源、日期和适用边界。作者可信身份信息有限，未逐页评估大规模目录内容。 |
| 页面优化 | 72 | 首页 title、description、canonical 正常。线上缺少 Open Graph 和 Twitter 标签。 |
| 结构化数据 | 61 | Organization 和 WebSite 可解析。Dataset 含两个不可访问的下载地址。 |
| 性能 | 未测 | PSI 请求 120 秒超时，未取得 CrUX 或 GSC 数据。 |
| AI 搜索准备度 | 62 | 主要正文在初始 HTML 中。robots.txt 缺失，AI 抓取策略无法核验。 |
| 图片 | 90 | 首页插画约 126 KB，移动端布局可用。Logo 的空 alt 与旁边可见品牌文字相邻，按装饰图处理。 |

可测类别按其原始权重归一后的得分为 70/100。性能类别占 10% 权重，本次没有数据，因此 70 分不是完整 SEO Health Score，也不代表排名或流量表现。

## 优先问题

### 高优先级

1. HTTPS 根路径返回 200 和 463 字节的过渡 HTML，并通过 meta refresh 与 JavaScript 跳到 /eldercare/。这与此前提出的“根域直接显示首页”目标不一致。HTTP 根路径当前返回 301 到 HTTPS。
2. 根域 /robots.txt 和 /sitemap.xml 返回 404。可用站点地图位于 /eldercare/sitemap.xml，包含 3 个子站点地图和 44,178 条 URL。Claude SEO 的根路径 sitemap discovery 因而报告未发现站点地图。
3. Dataset JSON-LD 将 pages/{page}.v1.json 和 regions/{region}.v1.json 当作 contentUrl。编码后的两个地址在线上均返回 404。当前单元测试断言了这两个 URL 字符串，因此测试通过仍未覆盖可访问性。
4. 本地分支有首页社交元数据和文章 Article JSON-LD，线上首页及抽样文章尚未输出相应标签。main 还没有分支提交，线上内容与本地最新分支存在版本差异。

### 中优先级

1. 养老机构目录的 index.v1.json 未压缩体积约 40.1 MB，search.v1.json 约 14.1 MB。请求支持 gzip，但响应 Cache-Control 为 no-cache。搜索索引由目录交互按需加载，不代表首页首屏直接下载这些文件。
2. HTTPS 首页有 X-Content-Type-Options、X-Frame-Options、Referrer-Policy 和 Permissions-Policy，未见 HSTS 或 CSP 响应头。
3. 页面顶部仍展示“登录”入口，与此前提出移除登录功能的要求不一致。
4. 抽样文章使用“养老信源编辑整理”作为署名，没有可核验的个人作者或审阅者简介。只有真实存在的编辑资历适合公开补充。

## 已验证表现

- 主首页返回 200，title、description、index, follow 和 self-canonical 出现在初始 HTML。
- Claude SEO 的 agentic_check 在初始 HTML 中识别到 743 个可见词。正文具备无 JavaScript 抓取能力。
- 真实不存在的 URL 返回 404，没有被首页 catch-all 成 200。
- /eldercare/sitemap.xml 返回有效 sitemap index，三个子 sitemap 均返回 200，分别列出 20,000、20,000 和 4,178 个 URL。
- 首页主数据范围和快照时间可见，且明确说明该资料不是全国全量，也不代表实时在营、床位或收费。
- 抽样 5 篇文章有唯一标题和描述、单个 H1、可见发布日期及段落级来源链接。作者信息是品牌级整理署名。
- agent_ux_check 为 100/100 本地启发式分数，837 个可访问性节点中没有未命名交互元素。该分数不是 Lighthouse Agentic Browsing 分数。
- 首页桌面、笔记本、平板和手机截图均成功生成。移动布局呈纵向信息流，首页搜索和入口可见。
- 上门服务和首页插画资源已有 WebP 优化。页面解析仅发现一个装饰性 SVG logo。

## 数据与方法限制

- PageSpeed Insights mobile 请求超时 120 秒。没有取得 LCP、INP、CLS 实验室数据或 CrUX 字段数据。超时本身不能证明页面很慢。
- 没有 Google Search Console、GA4、Matomo、Moz 或 Bing Webmaster 凭据。曝光、点击、索引状态、真实 CWV 和反链不能从本轮结果推断。
- 没有目标关键词、目标市场和 SERP 证据，因此没有计算 SXO 分数或关键词机会。
- 未执行完整 500 页爬行。站点地图覆盖量很大，本轮以代表页面、站点地图结构和项目源码为主。
- Claude SEO 将首页字母导航项识别为可疑 H3。结合截图和页面用途，这是字母导航标签的启发式误报。

## 报告文件

- 技术审查见 [findings/technical.md](findings/technical.md)。
- 内容与 AI 搜索审查见 [findings/content-ai.md](findings/content-ai.md)。
- 结构化数据审查见 [findings/schema.md](findings/schema.md)。
- 性能与图片审查见 [findings/performance.md](findings/performance.md)。
- 视觉审查见 [findings/visual.md](findings/visual.md)。
- 优先修复顺序见 [ACTION-PLAN.md](ACTION-PLAN.md)。
- 可供报告工具读取的评分数据见 [audit-data.json](audit-data.json)。
- 原始渲染、解析、响应和截图证据保存在本目录。
