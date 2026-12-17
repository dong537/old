# 独立资讯后台

`cms/` 是独立的 Payload 资讯应用，不改变根项目的 Next.js 15 静态机构目录。数据库中的 Payload 原生草稿、版本和发布状态是内容的唯一权威来源；文件存放于私有 S3 兼容对象存储。公开资讯由同一应用服务端渲染，不触发全国机构站全量构建。

## 运行边界

- 当前锁定 Node 24.22.3、Payload 3.96.0、Next 16.4.5，依赖以本目录 `package-lock.json` 为准。不要用根项目依赖替代，也不要为此升级根项目的 Next。
- PostgreSQL 16；生产必须有独立数据库、最小权限账号和备份。
- 私有 S3 兼容桶；应用账号需要当前桶内上传、读取、列举所需的权限，不能把桶或原件配置为公开。
- Next 的 `basePath` 固定为 `/zixun`。`CMS_SERVER_URL`、`PUBLIC_SITE_URL` **只填 origin，不含 `/zixun`**，生产同域部署均为 `https://yanglaoxy.com`。
- 生产管理入口为 `https://yanglaoxy.com/zixun/admin/`；公开入口为 `https://yanglaoxy.com/zixun/`。主站 Nginx 仅为认证管理路由和明确的公开路由白名单代理。
- 默认开发及 `npm start` 仅监听 `127.0.0.1:3100`。生产进程由现有腾讯云主机的 systemd 托管，与静态站共用主机和域名。

## 安装与本地启动

在 `cms/` 内运行，先激活上述 Node 版本：

```sh
npm ci
```

按 `.env.example` 创建本地 `.env.local`，替换全部示例值；生产通过宿主 secret/environment 注入。配置项为 `DATABASE_URL`、`PAYLOAD_SECRET`、`CMS_SERVER_URL`、`PUBLIC_SITE_URL` 和 `S3_*`。不要提交真实环境文件或把数据库 URL、密码、对象存储密钥贴进日志。

```sh
npm run dev
```

Next 的 `npm run dev`、`npm run build`、`npm start` 会自动加载本目录的 `.env.local`。Windows 上不要用 `node --env-file=... node_modules/next/dist/bin/next ...` 启动 Next：Next 传递子进程选项时可能把 `--env-file` 放入 `NODE_OPTIONS`，导致 Node 拒绝启动。Payload CLI 和 bootstrap 独立脚本可以使用下面的显式 `--env-file`；通过进程环境注入变量时可省略该参数。

`next.config.mjs` 将 Turbopack 和文件追踪根目录固定为 `cms/`，并显式追踪 Windows Sharp/libvips 的运行时 DLL；`postcss.config.mjs` 使用独立的空插件配置，避免继承父项目的 lockfile 根推断和 Tailwind 构建链。后台使用 Payload 官方中文翻译，依赖与其他 Payload 包同锁为 3.96.0。

首次启动采用 Payload 开发 schema push；这仅适用于独立开发库。生产环境 `NODE_ENV=production` 禁用 push，必须先审查和应用正式迁移。

### 首个所有者

仅首次初始化时注入 `CMS_BOOTSTRAP_EMAIL`、`CMS_BOOTSTRAP_PASSWORD`（至少 16 字符）、可选的 `CMS_BOOTSTRAP_NAME`，然后执行：

```sh
node --env-file=.env.local node_modules/tsx/dist/cli.mjs scripts/bootstrap-owner.ts
```

数据库已有任何用户时脚本会拒绝重复执行。成功后从运行环境移除这三个 bootstrap 变量。站点没有公开注册；后续账号由现有所有者在管理端创建。

## 编辑与发布

| 角色 | 能力 |
| --- | --- |
| 编辑者 | 登录、上传、编写和保存草稿、预览；不能发布、撤回或修改角色 |
| 发布者 | 编辑者能力，以及发布、撤回、先恢复为草稿再发布历史版本 |
| 所有者 | 发布者能力，以及创建管理账号、分配角色；系统必须保留至少一名所有者 |

管理账号逐个编辑，不支持批量修改。创建和修改账号会在同一个 PostgreSQL 事务中串行检查，并在锁定后重读操作者角色，防止并发互相降权清空所有者，或已降权账号继续使用过期权限。

在“资讯文章”创建标题、固定网址标识、摘要、分类、正文和至少一条来源。网址标识只允许小写字母、数字和连字符，首次保存后不可修改。来源日期为未知时保持未知；不把上传时间当作来源日期。

文章的“内容用途”区分“养老知识”“政策资讯”“机构产品”，与主题分类分别管理。当前三篇首批占位稿保存在 `src/features/news/initial-content.ts`，从管理端“资讯文章”列表继续编辑；导入后 PostgreSQL 中的草稿是编辑状态的权威记录。政策稿的政府文件信息和燕园品牌资料仍为待核验内容，不可直接发布。

“机构知识库”按一条记录保存一项事实，并保留来源定位、核验备注和私有原件关联。燕园占位资料目前包含六条“待核验”事实，产品稿关联这六条事实。确认核验前不得作为已确认信息发布；文章发布校验也要求其关联事实已核验。当前机构目录没有可确认的燕园稳定 ID，因此知识记录未绑定目录机构，亦未实现自动按机构生成文章。后续应先核实稳定机构 ID 或建立经人工确认的跨来源实体映射，再将经核验事实关联到文章；不得只凭相似名称自动合并。

三份 PDF 通过 `scripts/seed-initial-content.ts` 导入 `references`，对象留在私有 S3 兼容存储；文章正文不会从 PDF 自动转换。每篇文章分别引用对应的参考原件。管理端入口为 `/zixun/admin/collections/news/`、`/zixun/admin/collections/institution-knowledge/` 和 `/zixun/admin/collections/references/`。静态种子只用于首批导入，后续编辑应在管理端完成，不直接修改种子覆盖已有编辑。

正文使用 Payload 原生富文本；PDF/DOCX 只作为私有参考原件，**不会自动转为正文**。图片支持 JPEG/PNG/WebP，每张最多 8 MiB、4000 万像素；不支持 SVG 和动态图。原件支持 PDF/DOCX，每份最多 25 MiB、每篇最多 5 份，服务端检查类型、结构和受限内容。

首次发布前的草稿不会公开。已发布文章保存新草稿后，访客继续读取上一公开版本；发布新稿才更新公开内容。撤回后，下次读取的列表、详情、sitemap 和该文章独占图片授权均移除。历史版本必须先恢复成草稿，核对后再发布。

所有角色均禁止删除或原位替换已上传文件；需要换图或换原件时先上传新文件，再修改文章引用，避免破坏历史版本。首版没有自动孤儿文件清理。文件元数据可以编辑，但不能修改存储身份字段。

公开 API 只映射允许字段，原始管理 API、参考原件、账号及草稿均需要管理身份。公开图片通过 `/zixun/media/<UUID>/` 每次检查当前已发布引用，再流式读取私有对象，响应 `no-store`；原始桶 URL 不能公开访问。预览需要已登录且 `noindex/no-store`，不作为公开文章链接。

## 生成、检查与迁移

```sh
npm run typecheck
npm test
node --env-file=.env.local node_modules/payload/bin.js generate:types
node --env-file=.env.local node_modules/payload/bin.js generate:importmap
npm run build
```

类型生成写入 `src/payload-types.ts`，官方 import map 生成写入 `src/app/(payload)/admin/importMap.ts`；不要维护第二个同名 `.js` 文件或空占位映射。

### Standalone 运行产物

Windows 本机重新构建前，先按记录的 PID 停止当前项目的 standalone 测试进程及其子进程，再执行 `npm run build`。运行中的进程会锁住已加载的 Sharp/libvips DLL，导致构建清理旧产物时出现 `EPERM: operation not permitted, unlink`；确认停止本项目进程后再重试，不要批量结束其他项目的 Node 进程。

生产构建使用 Next 官方 `output: 'standalone'`。部署宿主应注入全部运行环境变量；不要把本机环境文件打包或复制到生产。构建后把静态资源一并放入产物（下面在 `cms/` 内使用 PowerShell）：

```powershell
Copy-Item -LiteralPath .next/static -Destination .next/standalone/.next -Recurse -Force
if (Test-Path -LiteralPath public) {
  Copy-Item -LiteralPath public -Destination .next/standalone -Recurse -Force
}
$env:NODE_ENV='production'
$env:PORT='3100'
$env:HOSTNAME='127.0.0.1'
node .next/standalone/server.js
```

实际交付目录为 `.next/standalone/`；`npm start` 的 `next start` 可用于本地检查，但 standalone 正式进程应直接运行上述 `server.js`。静态资源缺失会导致后台和公开页无法正常加载，不能只验证首页 HTTP 200。Windows 生成的目录 junction 可能包含本机绝对路径；Windows 本机构建不证明 Linux 产物可移植，正式宿主应在目标平台重新构建并验收。

模型改变后，先对照部署版本生成、审查并提交 `src/migrations/` 中的迁移。迁移操作必须设置 `NODE_ENV=production`，使配置中的 `push: false` 生效；下面使用 PowerShell：

```powershell
$env:NODE_ENV='production'
node --env-file=.env.local node_modules/payload/bin.js migrate:create
node --env-file=.env.local node_modules/payload/bin.js migrate:status
node --env-file=.env.local node_modules/payload/bin.js migrate
```

官方首个迁移为 `src/migrations/20261211_124123_initial_news.ts`，对应快照和 `index.ts` 一并提交。已在独立空测试库以生产模式完成 `up → down → up`：公开表数量 `0 → 22 → 0 → 22`，迁移状态 `No → Yes → No → Yes`，并核验 UUID 主键、原生版本表、发布状态枚举和发布查询索引。原开发/集成库未参与此次迁移演练。

迁移命令对应真实 Payload CLI；迁移前完成数据库/对象备份，在隔离恢复库演练并核对状态。不要把开发 push 过的库当作全新迁移验证库。首个迁移的 `down` 会删除全部 CMS 表及枚举；本次仅在独立空测试库回滚，不得把它用作已有生产内容的回滚方式。生产恢复使用下面的一致备份及兼容应用构建。

集成测试会创建真实持久账号、文章及对象，不会自动清空。仅允许在本机独立的 `test` 数据库运行，并额外设置 `CMS_INTEGRATION_TEST=1`：

```sh
node --env-file=.env.local --import tsx --test --test-concurrency=1 tests/*.integration.ts
```

该测试包含环境门槛，拒绝非本机或数据库名称不含 `test` 的连接。测试库和文件不得用于正式内容。

`users.integration.ts` 另外创建随机命名的本机临时数据库，应用正式迁移后验证并发权限；结束时关闭连接并删除该临时数据库，不修改原测试库中的既有账号。运行此项的本机测试账号需要创建数据库权限；该权限不应授予生产应用账号。

## 腾讯云同域部署

CMS 与静态机构站共用现有腾讯云主机、Nginx 和主域名，管理入口为 `https://yanglaoxy.com/zixun/admin/`。Payload 仅监听 `127.0.0.1:3100`。PostgreSQL 使用该主机上的独立数据库和最小权限账号，媒体及参考原件使用专用私有 COS 桶。

首次发布前在服务器完成一次初始化。以下命令以 Ubuntu/Debian 主机为例，执行前确认当前 Nginx 主配置、用户及目录没有同名冲突：

```sh
sudo groupadd --system eldercare-cms
sudo groupadd --system eldercare-cms-deploy
sudo useradd --system --no-create-home --home-dir /var/lib/eldercare-zixun --shell /usr/sbin/nologin --gid eldercare-cms --groups eldercare-cms-deploy eldercare-cms
sudo install -d -o root -g eldercare-cms-deploy -m 2770 /var/www/eldercare-zixun /var/www/eldercare-zixun/releases
sudo install -d -o eldercare-cms -g eldercare-cms -m 0700 /var/backups/eldercare-zixun
sudo install -d -o root -g root -m 0700 /etc/eldercare-zixun
sudo install -o root -g root -m 0755 deploy/zixun-cms-release.sh /usr/local/sbin/zixun-cms-release
sudo install -o root -g root -m 0644 deploy/zixun-cms.service /etc/systemd/system/eldercare-zixun.service
sudo install -o root -g root -m 0644 deploy/nginx-zixun-public.conf /etc/nginx/snippets/zixun-public.conf
sudo systemctl daemon-reload
```

创建 root 所有、权限为 `0600` 的 `/etc/eldercare-zixun/cms.env`，只在该文件填入真实生产值：

```dotenv
DATABASE_URL=postgresql://eldercare_cms:替换为强密码@127.0.0.1:5432/eldercare_cms?sslmode=disable
PAYLOAD_SECRET=替换为至少32字符的随机秘密
CMS_SERVER_URL=https://yanglaoxy.com
PUBLIC_SITE_URL=https://yanglaoxy.com
S3_ENDPOINT=https://cos.ap-guangzhou.myqcloud.com
S3_REGION=ap-guangzhou
S3_BUCKET=专用私有桶名称-腾讯云APPID
S3_ACCESS_KEY_ID=该私有桶的最小权限访问密钥ID
S3_SECRET_ACCESS_KEY=该私有桶的最小权限访问密钥
S3_FORCE_PATH_STYLE=true
```

先在本机生成 PostgreSQL 独立数据库和仅供应用使用的账号，并通过本机受控方式写入数据库密码。COS 凭据只授权该专用桶内 CMS 所需的读、写和列举对象操作；不要复用公开静态站桶凭据，也不要开放原件匿名访问。安装并启动 PostgreSQL 16，安装 `pg_dump`、`pg_restore`、`systemd` 和 Nginx。备份目录必须可由 `eldercare-cms` 写入且仅限该账号和 root 读取。

将现有腾讯云部署账号加入 `eldercare-cms-deploy` 组，并仅授予其无密码调用 `/usr/local/sbin/zixun-cms-release` 的 sudo 权限。GitHub 仓库的 `tencent-preview` Environment 需要已有的 `ELDERCARE_SSH_USER`、`ELDERCARE_SSH_PORT`、`ELDERCARE_SSH_PRIVATE_KEY` 和受信任的 `ELDERCARE_SSH_KNOWN_HOSTS`。workflow 不上传或覆盖服务器 `cms.env`，也不会创建数据库、COS 桶、系统用户或 Nginx 配置。

把 snippet include 到现有 `yanglaoxy.com` HTTPS server block，并在现有 `robots.txt` 响应中加入 CMS sitemap 行。先备份当前 Nginx 配置，运行 `sudo nginx -t` 成功后再 reload。可参考 `deploy/nginx-yanglaoxy.conf` 的 include 与 sitemap 变化，避免覆盖服务器上其他站点配置。

首次应用发布会在运行迁移前验证 COS、使用 `pg_dump` 生成并校验数据库备份，再执行 Payload migration，最后切换版本并检查管理路由。首次部署前的数据库和 COS 应为空且已完成独立恢复测试。首次所有者必须由管理员通过一次性 root-only 环境文件注入 `CMS_BOOTSTRAP_EMAIL`、`CMS_BOOTSTRAP_PASSWORD`（至少 16 字符）和可选的 `CMS_BOOTSTRAP_NAME`，从当前版本的 `migration-runtime` 执行 README 前文的 bootstrap 脚本，成功后立即删除一次性文件。GitHub Actions 不创建账号，也不存储初始管理员密码。

GitHub push 到 `main` 且改动命中 workflow 路径后自动构建、测试并部署；工作流也可手动运行。工作流首先检查上述服务器前置条件，缺项会在迁移前停止。部署产物按 commit 与 Actions run/attempt 独立版本化，同一提交可以在新的 workflow run 中安全重试。

## 主站接入

`../deploy/nginx-zixun-public.conf` 作为 snippet include 到主站现有 TLS server block，保留 `/eldercare/` 与根路径重定向。该 snippet 将管理/API/预览路由保留认证 Cookie 并代理到 loopback；公开列表、文章、sitemap、UUID 图片与 Next 静态资源仅允许匿名 GET/HEAD。

上线前在目标宿主用实际 Nginx 配置执行 `nginx -t`，再 reload。生产进程、私有桶和数据库未就绪时公开请求会失败，不能通过返回空列表伪装成功。

主站的 `NEXT_PUBLIC_NEWS_ENABLED` 默认关闭。首篇真实内容完成部署及公开访问验收后，再为根项目构建设置 `NEXT_PUBLIC_NEWS_ENABLED=true`，并在主站 robots 现有机构 sitemap 下追加 `Sitemap: https://yanglaoxy.com/zixun/sitemap.xml`。资讯新增和编辑不需要重建机构站；只有修改静态导航开关时需要走原有主站发布流程。

## 备份、恢复与回滚

维护数据库快照、私有对象全量/增量快照、配置版本及应用构建版本的一致备份；它们共同组成可恢复的版本。先暂停管理写入，确认正在进行的上传已结束，再备份数据库和对象，记录完成时间和对象清单。不要只备份 PostgreSQL 而丢失图片/原件。

每次自动迁移前，发布脚本以 `eldercare-cms` 身份对 `DATABASE_URL` 执行 `pg_dump --format=custom`，生成权限为 `0600` 的快照及 SHA-256 校验文件到 `/var/backups/eldercare-zixun/`。需定期将加密备份复制到独立故障域，并为私有 COS 配置对象版本保留或经验证的备份。发布前要演练数据库和对象恢复，目录快照不能替代异地备份。

恢复时先恢复到新的隔离数据库和桶，检查文章/版本/对象数量、图片读取及权限，再切换运行时绑定。无 schema 变更时可以切回上一构建；有 schema 变更时使用验证过的恢复点及兼容构建，不能直接假定旧程序能读取新 schema，也不能盲跑 down。主站既有机构目录发布版本独立回滚。

## 发布前 smoke

先完成 typecheck、单元/真实集成测试、生产构建与迁移验证，再以真实浏览器走完：所有者登录和建账号 → 编辑者上传与保存草稿 → 登录预览 → 发布者发布 → 主站公开列表/详情/图片 → 编辑新草稿仍保留旧公开版 → 撤回 → 主站访问立即不可见。检查错误恢复、键盘操作、移动视口及 200% 缩放。

同时用匿名请求核对：原始对象 URL 拒绝访问；未发布/撤回图片 404；主站 `/zixun/admin/`、`api/`、`preview/` 404；公开 POST/PUT/DELETE 405；公开页面原始 HTML 有正文、来源和日期，canonical 指向主站，预览不被索引。应用异常不能返回成功空集合。

当前本机使用真实 PostgreSQL 与 **S3rver 落盘测试服务**。S3rver 的 ACL/签名模拟不完整，匿名原始对象可能 200，只能验证 SDK/HTTP/持久化与应用层权限，**不能代替生产私有桶和签名安全验收**。本机首个迁移演练已通过；真实供应商、生产备份恢复、DNS/TLS 和部署检查仍须在正式发布前补齐。当前未配置 email adapter，不能验收邮件送达或依赖邮件的密码恢复；上线需要选定并验证邮件服务。实际执行范围、最终 standalone/浏览器状态和剩余限制以 [交付验证](../docs/research/subagents/2026-12-11-delivery-verification.md) 为准；详细运行证据见 [本机运行时报告](../docs/research/subagents/2026-12-11-cms-runtime-report.md)。
