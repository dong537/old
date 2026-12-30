# 技术 SEO

## 证据

- HTTPS 根路径返回 200，响应主体约 463 字节，canonical 指向 /eldercare/，页面使用 meta refresh 与 JavaScript 跳转。
- HTTP 根路径返回 301 到 HTTPS。
- /robots.txt、/sitemap.xml 和 /llms.txt 均返回 404。
- /eldercare/sitemap.xml 返回有效 XML sitemap index，包含 3 个子 sitemap，分别列出 20,000、20,000 和 4,178 个 URL。
- /eldercare/ 初始 HTML 有标题、描述、index, follow、self-canonical 和正文。Claude SEO agentic_check 统计 743 个无 JavaScript 可见词。
- 探测的随机不存在路径返回 404。
- HTTPS 首页有 X-Content-Type-Options、X-Frame-Options、Referrer-Policy 和 Permissions-Policy。未见 HSTS 或 CSP。

## 结论

主要可访问页面和子路径 sitemap 工作正常。根路径首页与用户要求存在偏差，根级 crawl discovery 文件尚未在线提供。

## 验收方法

让根域返回真实首页。旧路径使用一个永久跳转。根 robots.txt 返回纯文本并列出实际 sitemap。运行 sitemap_discovery.py 后检查 found 数组出现有效 sitemap。
