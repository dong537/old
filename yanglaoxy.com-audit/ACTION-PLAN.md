# 优先修复计划

## 第一阶段

### 1. 统一首页域名和规范 URL

当前 HTTPS 根路径返回 200 的短过渡页，并跳转到 /eldercare/。此前要求为根域直接展示首页，因此以 / 作为首页规范地址，并为旧路径制定一次性 301/308 迁移。同步调整 Next basePath、静态资源、内部链接、canonical 和 sitemap，避免两个路径同时作为可索引首页。

验收方式是请求 https://yanglaoxy.com/ 返回真实首页，旧路径稳定重定向到根路径，无循环或中间过渡 HTML。再检查首页 canonical 和 sitemap URL 全部一致。

### 2. 在生产 Nginx 映射 robots.txt 与 sitemap

仓库中的 deploy/snippets/eldercare-public.conf 已有根级 robots、sitemap 和 llms 路由，但线上根路径目前 robots 与 sitemap 都是 404。需把匹配实际目录结构的配置安装到提供服务的 TLS server block。

验收方式是运行 nginx -t 并 reload 后，/robots.txt 返回 text/plain，且 Sitemap 指向可访问的 sitemap index。Claude SEO 的 sitemap_discovery 应能从根域发现有效站点地图。

robots 中 AI 训练和搜索规则应按站点实际政策明确设置，不用默认代替负责人决策。

## 第二阶段

### 3. 修复 Dataset 的两个模板下载地址

lib/site-structured-data.ts 把带花括号的分页模板作为 DataDownload.contentUrl，实际请求返回 404。让 contentUrl 只指向已发布的具体文件，或公开一个真实可访问的清单入口。同步改写测试，使它不再固定断言错误的模板 URL。

验收方式是 JSON-LD 中每个 contentUrl 都能返回 200，并且测试覆盖 URL 可解析为实际数据对象。

### 4. 部署最新 SEO 提交并复核线上标签

GitHub main 目前是 5ea59e98，本地分支 51e45818 多 1 个提交。分支中的首页 Open Graph、Twitter 与文章 Article 元数据没有出现在当前线上样例。

验收方式是提交进入 main 并成功发布后，直接检查首页的 og:title、og:image、twitter:card，以及文章页的 Article、datePublished 和 canonical。

## 第三阶段

### 5. 为版本化数据响应增加可复用缓存

在线上 index.v1.json 与 search.v1.json 支持 gzip。它们的未压缩体积分别约 40.1 MB 和 14.1 MB，响应目前是 Cache-Control: no-cache。快照 ID 已用于目录数据请求，可针对稳定版本 URL 设置合理的长缓存与 immutable。

验收方式是确认快照变化生成新 URL，旧版本响应可长期缓存。浏览器网络面板应记录压缩传输体积和重复访问后的缓存结果。

### 6. 对齐登录入口和内容署名

顶部仍显示登录入口。此前要求移除该功能，验收时应在桌面和移动视图确认导航中不再出现登录入口。文章如需增强编辑可信度，只公开真实可核验的作者或审阅者信息。

### 7. 补齐性能观测再计算完整评分

PSI 本轮超时，未取得 CrUX 或 GSC 数据。取得 PSI 或实验室 Lighthouse 结果后记录 LCP、INP、CLS，并结合 GSC 的索引与曝光数据再计算完整评分。

验收方式是保存带日期的移动端与桌面端实验室数据，并将其与可用的真实用户字段数据分开报告。
