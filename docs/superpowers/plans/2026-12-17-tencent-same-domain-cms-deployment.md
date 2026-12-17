# 腾讯云同域管理端部署实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将仓库已有 Payload 管理端部署到现有腾讯云服务器，并通过 `https://yanglaoxy.com/zixun/admin/` 管理资讯和机构资料。

**Architecture:** 保留现有静态站和内容模型。管理端作为同仓库内的 Next standalone 应用运行在腾讯云服务器 loopback，Nginx 按 `/zixun/` 代理到该进程，管理认证 Cookie 仅在该同源路径内使用。Payload 的 PostgreSQL 是内容唯一真源，来源附件和媒体使用私有 COS。GitHub Actions 只构建和传输版本化应用产物，生产 secrets 保存在服务器 root-only 环境文件中，迁移在生产服务器上执行。

**Tech Stack:** Next.js 16.4.5 standalone、Payload 3.96.0、Node.js 24、PostgreSQL 16、腾讯云 CVM/Nginx、腾讯云 COS（S3 兼容 API）、GitHub Actions。

## 全局约束

- 不新建独立 CMS 产品或管理域名，复用现有 `cms/` 应用和 `/zixun` basePath。
- CMS 进程只监听 `127.0.0.1:3100`，不开放公网端口。
- 生产数据库必须使用独立 PostgreSQL 数据库和最小权限账号，禁止使用本地测试库或 S3rver。
- 原件和媒体对象保存在私有 COS，不配置公开 ACL，不把密钥写进仓库、构建物或日志。
- 公开资讯读取保持匿名只读，管理端/API/预览保留认证状态并经过 Payload 权限校验。
- 先完成类型检查、测试、生产构建和路由配置测试，再发布；生产数据库迁移失败时不得切换新版本。
- 不触碰工作区既有未跟踪文件，不执行宽泛暂存或清理。

## 目标与边界

- 用户：内容编辑者、发布者和所有者。
- 主任务：从主域名登录管理端，维护资讯、机构知识和来源原件，再按已有角色发布或撤回。
- 成功标准：生产站同源 `/zixun/admin/` 返回登录界面，登录后 API 与 Cookie 正常；公开 `/zixun/` 仅显示已发布内容；未经认证的管理 API 不返回管理数据；媒体原件匿名不可读。
- 范围：CMS 发布流程、同域 Nginx 路由、服务进程托管、环境变量校验、迁移和部署文档。
- 不做：新建第二套内容模型、另起主机或域名、公开 COS 原件、创建无依据的生产账号或云资源。

## Source of Truth 与数据流

- 文章、机构知识、账户和发布状态由 CMS PostgreSQL 记录权威管理。
- COS 仅保存上传文件对象，数据库记录对象元数据及关联，不将静态站文件当 CMS 真源。
- GitHub 仓库提供代码和 migration；GitHub Actions Environment 只提供服务器 SSH 用户、私钥和可信 host key。`DATABASE_URL`、`PAYLOAD_SECRET` 和最小权限 COS 环境变量只保存在服务器 `/etc/eldercare-zixun/cms.env`，不通过 artifact 或 workflow 日志传输。
- 发布数据流为 GitHub main → CI 校验/构建 → 版本化 CMS 产物 → SSH 部署服务器 → 生产 migration → systemd 重启 → Nginx 同源路由 → 浏览器。
- 公开资讯仍由 CMS 的公开路由按已发布状态读取 PostgreSQL；管理请求由 Payload 身份与角色权限授权。Nginx 负责路径代理和 TLS，不承担业务权限。
- CMS 运行配置存放在服务器权限为 `0600` 的环境文件中，不随静态站发布，也不写入 GitHub artifact。

## 模块边界与接口

- `cms/` 继续拥有 Payload schema、业务验证、权限、公开资讯接口和管理 UI。
- `deploy/nginx-zixun-public.conf` 调整为同域 CMS 路由：`/zixun/admin/`、`/zixun/api/`、`/zixun/preview/`、`/zixun/media/` 代理同一个 loopback 服务；保留公开页面 GET/HEAD 边界。
- `deploy/` 增加 CMS systemd unit、原子版本切换/健康检查脚本和 Nginx 配置检查。
- `.github/workflows/` 增加 CMS 验证与发布 job，复用现有腾讯云部署用户和 host-key 校验，不将静态站部署路径与 CMS release 路径混合。
- HTTP 业务契约继续使用 Payload 路由，不新增额外 API envelope。登录由 Payload cookie 认证，公开 API 只允许 GET/HEAD。
- 生产配置缺失时，workflow 在任何服务器写入或迁移前失败，并列出缺少的 secret 名称，不回退到空数据或测试服务。

## 失败、回滚与验证

- 发布产物先放入不可变版本目录，运行 `npm ci`、构建和 CMS 自检。
- 生产 migration 只有在备份状态可确认并且数据库连接通过时才运行；失败则保留旧 active release。
- 切换通过原子软链接完成。健康检查失败时恢复之前 release 并重启服务。
- Nginx 首次接入前先验证配置；配置测试失败不 reload。
- 验证包括 typecheck、unit tests、production build、Nginx 路由策略测试、实际服务器 `nginx -t`、CMS health/login smoke、未认证管理 API 拒绝、公开已发布内容可读、未发布/撤回内容不可读、私有 COS 原件匿名拒绝。
- 回滚恢复 CMS release 和 systemd 指向，保留数据库备份及 COS 对象；schema 变更不得以直接删除生产表回滚。

## 实施任务

### Task 1：统一同域 Nginx 路由与可测试边界

**Files:** 修改 `deploy/nginx-zixun-public.conf`，新增对应配置策略测试。

- [x] 将管理/API/预览/媒体路由代理到 `127.0.0.1:3100`，确保 Cookie、Authorization、Set-Cookie 和请求体可通过。
- [x] 公开资讯路由仅允许 GET/HEAD，清除客户端认证头，并保持 no-store。
- [x] 拒绝未登记的 `/zixun/` 路由，避免把整个 CMS 暴露为公开写接口。
- [x] 测试精确覆盖管理、API、预览、媒体、公开页及不支持方法。

### Task 2：增加服务器 CMS 服务与原子部署入口

**Files:** 新增 `deploy/zixun-cms.service`、CMS 部署/健康检查脚本和部署说明。

- [x] systemd 服务固定 `127.0.0.1:3100`、专用运行用户、生产环境文件和 restart policy。
- [x] 部署脚本验证 commit、文件清单、环境文件权限、数据库连接和私有 COS endpoint 配置。
- [x] release 版本使用独立目录和 `current` 软链接，迁移失败或健康检查失败时不切换或自动回退。

### Task 3：增加 GitHub Actions CMS 发布流水线

**Files:** 新增 `.github/workflows/deploy-zixun-cms.yml`，更新对应 README/变量名说明。

- [x] 对 `cms/` 执行 `npm ci`、typecheck、tests 和 standalone build。
- [x] 在检查所有必需 secrets 后才连接服务器或创建部署目录。
- [x] 用可信 host key 和现有 SSH deployment identity 上传版本化 artifact。
- [x] 服务器端执行 migration，再原子切换，执行 `/zixun/admin/` 和认证边界 smoke，失败时恢复旧 release。

### Task 4：更新项目部署约定与交付文档

**Files:** 修改 `cms/AGENTS.md` 和 `cms/README.md` 的域名、Nginx、备份及首次 owner 说明。

- [x] 记录本次同域路径架构和生产变量清单。
- [x] 说明已有 COS 公共站点桶不用于私有 CMS 原件，必须使用专用私有桶和最小权限凭据。
- [x] 更新初次生产数据库初始化、备份、owner bootstrap、部署与回滚流程。

### Task 5：验证与发布

- [x] 运行真实 `cms/package.json` 脚本中的 typecheck、test、build。
- [x] 运行新增 Nginx 路由和部署脚本测试。
- [ ] 推送到 GitHub 后检查 Actions 部署结果和线上 smoke。
- [ ] 如果服务器、数据库或 COS production secrets 不可访问，则停止生产切换，保留已验证的代码和 artifact，并列出需要补齐的确切条件。
