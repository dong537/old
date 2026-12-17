# CMS 原型（已停用）

当前内容通过根项目中的 `content/editorial-articles/*.json` 维护。内容经 Git 审阅并合并到 `main` 后，由 `.github/workflows/deploy-preview.yml` 使用既有腾讯云静态站流程发布。

`cms/` 是此前试验的 Payload 原型，不是站点管理端，也不属于生产部署链。当前不要为它创建数据库、COS 桶、systemd 服务、独立发布工作流或 Nginx 反向代理。此目录不参与根项目构建。

文章字段、发布校验、静态路由和回滚步骤见[内容文件维护与发布](../docs/operations/repository-content-publishing.md)。
