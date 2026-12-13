# CMS 本机运行时与代理验证报告

日期：2026-12-11；2026-12-12 跨日补验。范围：`cms/` 独立工具链、本机 PostgreSQL/S3、Nginx 公开边界、生成物及运维文档。本文只报告实际执行结果，并注明执行归属；应用权限集成、公开内容浏览器及查询性能验收由各自任务记录负责。

## 约束与环境

- 不访问生产服务器，不创建付费资源，不修改 DNS/TLS，不正式部署。
- 不运行采集器，不读写 `data/private`，不运行根项目的数据构建或全国目录完整构建，保留用户和其他 Agent 的改动。
- fast-context 缺少 Windsurf API key，使用 `rg`、直接源码和真实 CLI；未重复调用缺凭据工具。官方网页网络不稳定，库行为以固定安装版本源码及运行验证为依据。
- 独立工具 Node 24.22.3，`cms/` 锁定 Payload 3.96.0、Next 16.4.5；没有改根项目运行时。
- 本机凭据放在被忽略的 `output/cms-local/`，Next 另从被忽略的 `cms/.env.local` 自动加载同一本机配置；本文不记录密码、secret 或完整数据库连接串。提交模板为 `cms/.env.example`，`.gitignore` 已有精确例外。

## PostgreSQL

使用本机专属容器 `eldercare-cms-test-pg-20261211`，镜像 `postgres:16-alpine`，端口仅绑定 `127.0.0.1:15433`，持久卷与容器同名，测试数据库 `eldercare_cms_test`。没有碰其他项目的 PostgreSQL 服务。

```powershell
rtk proxy docker exec eldercare-cms-test-pg-20261211 pg_isready -U eldercare_cms_test -d eldercare_cms_test
```

结果：退出 0，`/run/postgresql:5432 - accepting connections`。这证明数据库就绪；具体 CMS schema/权限/草稿行为需要真实集成测试，不以就绪检查替代。

## 对象存储：实际使用 S3rver

MinIO 获取失败已完成诊断：Quay 固定 release 鉴权拒绝，Docker Hub DNS 失败，GCR 无缓存 tag，公共 ECR 指定仓库不存在，官方 Windows 下载地址返回 410。没有无限重试或宣称 MinIO 已运行。

经主 Agent 确认，退为本机落盘 **S3rver 3.7.1**，隔离安装于 `output/tools/cms-s3`，启动脚本 `output/cms-local/start-s3.mjs` 仅监听 `127.0.0.1:19000`，对象持久于 `output/cms-local/s3-data/`。使用本机随机测试凭据注册 S3 账号，未硬编码或输出真实密钥。

```powershell
& ./output/tools/cms-node/node_modules/node/bin/node.exe --env-file=output/cms-local/.env.local output/cms-local/probe-s3.mjs
```

实际结果：真实 AWS SDK Put/Get 内容一致、Delete 成功。匿名原始对象探测返回 **200**。S3rver 对 ACL 和签名的模拟不完整，因此该服务只能验证真实 HTTP、SDK、落盘与应用层授权流程；**不能证明生产桶私有、签名鉴权或 MinIO 兼容性通过**。正式发布前必须换实际供应商的私有桶，重新验证匿名原件拒绝、服务账号权限、签名和上传/读取。

## Nginx 公开白名单

新增 `deploy/nginx-zixun-public.conf`，未覆盖现有正式 Nginx 配置：

- 仅开放 GET/HEAD 的列表、单层 slug、sitemap、UUID media 与 `/_next/static/`。
- 主站拒绝 admin/API/preview、参考原件路径、深层任意路径和 image optimizer。
- 保留主站 Host 与转发信息，清 Cookie/Authorization，隐藏 Set-Cookie，关闭代理缓存、统一 `no-store`。
- 配置须 include 到主站已有 TLS server block，不影响 `/eldercare/`、根跳转或已有 robots。

下载官方 Nginx 1.28.0 Windows 包于被忽略的 `output/tools/nginx/`，用独立 wrapper 和日志目录，在 `127.0.0.1:19100` 进行真实验证：

```powershell
& ./output/tools/nginx/nginx-1.28.0/nginx.exe -t -p C:/Users/Lenovo/Desktop/search/eldercare-sources/output/cms-local/nginx/ -c C:/Users/Lenovo/Desktop/search/eldercare-sources/output/cms-local/nginx/nginx.conf
& ./output/tools/cms-node/node_modules/node/bin/node.exe output/cms-local/probe-nginx.mjs
```

`nginx -t` 退出 0。13 条拒绝/跳转断言通过：管理入口及 login、API GET/POST、preview、参考原件、任意深路径、`_next/image` 均 404；公开列表 POST、slug PUT、UUID media DELETE 均 405；`/zixun` GET 为 308、POST 为 405。

早期应用尚未启动时，五类允许路径均转发至 upstream 并返回502；该中间结果当时仅证明转发路由。随后主 Agent 在 CMS 3100 启动后，通过19100独立执行 `output/cms-local/probe-public-content.mjs`，列表、已发布文章详情、sitemap、UUID media 和静态 chunk 均返回200，并断言 SSR 正文、来源、日期、主站 canonical、`no-store` 和无 Set-Cookie。snippet 已使用 `proxy_hide_header X-Content-Type-Options` 避免重复安全响应头，`nginx -t` 与 reload 退出0。后续真实内容结果补齐了早期502留下的 smoke 缺口；不将其描述为生产部署验证。目标生产宿主仍须按实际完整配置重新 `nginx -t`，本机 wrapper 不能代替生产 TLS/域名验收。

## Payload 官方生成

使用固定安装包和测试环境变量执行：

```powershell
& ../output/tools/cms-node/node_modules/node/bin/node.exe --env-file=../output/cms-local/.env.local node_modules/payload/bin.js generate:types
& ../output/tools/cms-node/node_modules/node/bin/node.exe --env-file=../output/cms-local/.env.local node_modules/payload/bin.js generate:importmap
```

首次类型生成因 compound index 引用隐式 `id` 报 `InvalidConfiguration: Field id was not found`。后端将索引修正为 `_status/publishedAt`；公开读取仍用发布时间与 ID 稳定排序。随后官方类型生成退出 0，生成 `cms/src/payload-types.ts`。

默认 import map 生成了 `.js`，而现有 `.ts` 空映射优先解析，会掩盖真正生成物。后端显式配置 `admin.importMap.importMapFile` 到 `.ts` 后再次官方生成，退出 0，生成 `cms/src/app/(payload)/admin/importMap.ts`，并删除本任务刚产生的孤儿 `.js`。最终模型去除重复 draft enum 后重新生成类型通过。没有手工抄写映射。

## 官方首个迁移与独立空库演练

模型字段稳定后，在 `cms/` 使用固定 Node 和官方 CLI 生成：

```powershell
$env:NODE_ENV='production'
& ../output/tools/cms-node/node_modules/node/bin/node.exe --env-file=../output/cms-local/.env.local node_modules/payload/bin.js migrate:create initial_news
```

退出 0，生成 `src/migrations/20261211_124123_initial_news.ts`、对应官方 JSON schema 快照与 `src/migrations/index.ts`。仅清理生成 TS 的 22 处空白行行尾制表符，逐字核对移除空白后的内容一致；未改写 SQL 语句或快照。配置在生产模式禁用 schema push。

在已有专属 PostgreSQL 容器中新建空库 `eldercare_cms_migration_test_20261211`，没有对正在用于开发/集成的 `eldercare_cms_test` 执行迁移、回滚或写入。被忽略的 `output/cms-local/run-migration.mjs` 先断言连接为 `127.0.0.1:15433`，仅替换数据库名，再以 `NODE_ENV=production` 调用官方 CLI；不覆盖原环境文件，不输出凭据。项目根运行：

```powershell
& ./output/tools/cms-node/node_modules/node/bin/node.exe --env-file=output/cms-local/.env.local output/cms-local/run-migration.mjs migrate:status
& ./output/tools/cms-node/node_modules/node/bin/node.exe --env-file=output/cms-local/.env.local output/cms-local/run-migration.mjs migrate
& ./output/tools/cms-node/node_modules/node/bin/node.exe --env-file=output/cms-local/.env.local output/cms-local/run-migration.mjs migrate:down
& ./output/tools/cms-node/node_modules/node/bin/node.exe --env-file=output/cms-local/.env.local output/cms-local/run-migration.mjs migrate
```

每一步后分别运行 `migrate:status` 和真实 `psql` 检查；所有命令退出 0：

| 阶段 | `migrate:status` | public 表 | public 枚举 | 证据 |
| --- | --- | --- | --- | --- |
| 初始空库 | No | 0 | 0 | 从未执行开发 push |
| 首次 up | Yes，Batch 1 | 22 | 9 | UUID 主键、`_news_v`、draft/published 状态、发布索引均存在 |
| down | No | 0 | 0 | 全部本次表和枚举移除 |
| 第二次 up | Yes，Batch 1 | 22 | 9 | 与首次结构核验一致 |

第二次 up 约 559ms。最终 SQL 检查返回 `newsIDType=uuid`、`versionTable=true`、`newsStatusLabels=[draft,published]`、`newsPublicationIndex=1`、`migrationBatch=1`。验证库保留为已应用状态。`down` 删除 CMS 全部表及枚举，只适用于此次专属空测试库演练；生产回滚须使用一致备份和兼容应用构建，不能盲跑初始 down。这是迁移可重复应用/回滚验证，不是含真实内容和对象的生产备份恢复验收。

CLI 实际提示未配置 email adapter。邮件仅写控制台，未验收送达或密码恢复；生产需要实际邮件服务。

## Next 环境加载与构建隔离

Windows 上使用 `node --env-file=...` 直接启动 Next 时，主 Agent 观察到子进程拒绝 `NODE_OPTIONS` 中的 `--env-file`。README 已明确：Next dev/build/start 从 `cms/.env.local` 自动加载；Payload CLI、bootstrap 独立脚本仍可使用 `--env-file`。

`cms/next.config.mjs` 同时设置 `turbopack.root` 与 `outputFileTracingRoot` 为同一个 `cms/` 绝对目录。依据为固定 Next 16.4.5 源码 `dist/lib/find-root.js` 的多 lockfile 根推断警告，以及 `dist/server/config.js` 对两个显式 root 必须一致的校验。新增独立 `cms/postcss.config.mjs`，空插件配置用于避免从父项目加载 Tailwind/PostCSS。没有修改主站构建配置。

主 Agent 的首次最终 `next build` 退出0，但复制静态资源并启动 standalone 后，`/zixun/` 返回500，报 Sharp `utility.js:27` 读取 `output` 失败。独立进程对比证明 source 能加载，standalone 的对应 `@img/sharp-win32-x64/lib` 仅包含 `.node`、遗漏匹配 libvips DLL；只向生成产物复制匹配 DLL 的单变量实验恢复加载并成功生成PNG。同进程先加载 source 再测 standalone 会受 native 模块缓存影响，不能作为独立通过证据。主 Agent 在 `outputFileTracingIncludes` 中添加顶层及 Next 内置 Sharp 的精确 Windows DLL glob；2026-12-12 确认重建产物已自动包含两条路径的匹配DLL，并以固定 Node24.22.3 启动standalone及通过公开HTTP补验。后续包含撤回dialog、更多操作名称、favicon及pending取消/Esc防护的新构建已退出0，编译、TypeScript与静态生成全部通过；修复后的撤回/恢复、503重试及pending真实浏览器补验已通过，完整UI结论仍以浏览器报告为准。

## 2026-12-12 跨日运行补验（主 Agent）

本节依据主 Agent本轮实际执行结果更新，文档整理线程未重跑命令、构建、服务或浏览器。使用固定工具 Node24.22.3，standalone运行在 `127.0.0.1:3100`，与本机 `CMS_SERVER_URL` 一致。

此前3101的production smoke与配置允许的3100来源不同。固定Payload3.96.0会在将关系字段POST覆写为GET时保留 `Origin`，随后按CSRF允许来源决定是否提取Cookie；不匹配时 `req.user` 为空，私有媒体读取因此403。后台回到同源3100后，主 Agent在UI确认媒体关系查询200。这是本机运行地址不一致造成的认证拒绝，不以放宽媒体权限或关闭CSRF处理。

- 构建与静态检查：包含撤回dialog、更多操作名称和favicon的production build退出0；CMS 28项单元与typecheck、根typecheck均退出0。这些结果对应后述pending边界修复前的源码。
- Sharp：顶层及Next内置的两条Windows DLL路径均已由重建产物自动包含，standalone成功运行；独立probe实际加载Sharp0.34.5/vips8.17.3并生成91字节图片。
- 公开内容：通过Nginx19100执行 `output/cms-local/probe-public-content.mjs`，列表、真实文章 `browser-review-942b7a97`、图片、sitemap和静态资源均200；SSR正文、来源、日期、主站canonical、no-store和无Set-Cookie断言通过。
- 公开拒绝边界：`output/cms-local/probe-nginx.mjs` 的13项拒绝/跳转断言通过。
- 对象服务恢复：本机S3rver进程曾退出，图片请求返回500并记录 `ECONNREFUSED 127.0.0.1:19000`。主 Agent用正确Node隐藏重启后再次通过公开smoke，没有将依赖故障伪装为空图或成功。正式进程托管尚未验收。
- 浏览器基础补验：主 Agent在真实production浏览器确认“更多操作”role/name、撤回dialog标题与完整文章名、初始取消焦点、Tab循环和未提交时Esc关闭后的焦点恢复通过。最终产物正常撤回/恢复、503失败重试及pending边界的补验见下。
- 独立只读审查：撤回接口及权限与原生Payload一致；最新版本作为更新基础，返回文档、表单和版本状态同步未发现额外阻塞。另发现pending时取消与Esc关闭dialog但PATCH继续执行，存在取消语义误解；设计线程已增加pending禁用取消、同步ref守卫、`onCancel.preventDefault()`及等待反馈。修复源码与typecheck已核对；此次文档/源码审查没有重跑测试或浏览器，真实浏览器结果归属主 Agent。
- pending修复后的最终重建：首次因本任务standalone仍持有Windows libvips DLL，清理旧产物时 `EPERM unlink`；主 Agent核对并停止本任务父PID51852/子PID4160后重建，编译、TypeScript、静态生成全部通过，exit0。这是构建操作顺序问题，不是源码故障。README已说明Windows重建前停止当前测试进程，避免跨项目批量结束Node。
- 最新产物复验：复制static后，standalone父PID61896在同源3100启动。主 Agent独立Sharp probe退出0（Sharp0.34.5/vips8.17.3/91字节）；经19100的列表、文章、独占PNG、sitemap和static均200，SSR、canonical、no-store及无Cookie断言通过，Nginx13项拒绝/跳转退出0。记录PID仅用于当次运行归属，不作为可复用启动命令。
- 修复后真实浏览器：单次PATCH延迟3500ms并返回JSON503时，dialog `aria-busy=true`、取消/确认disabled、Esc不关闭；503后保留错误且没有成功notice，按钮恢复。移除拦截后重试撤回成功并聚焦notice；匿名文章及独占媒体404、列表及sitemap移除，恢复发布后四项均200。常规成功notice30秒后仍聚焦；375px dialog、初始取消焦点与无溢出通过。主 Agent本轮最新CMS单元28/28。
- 本机凭据收尾：主 Agent随机轮换隔离browser fixture账号密码，新密码登录验证成功后撤销全部session；旧/新token调用 `/users/me` 均null，命令exit0。输出未含账号字段，本报告不记录凭据；该步骤不涉及生产账号，也不代替邮件密码恢复验收。
- fresh公开补验：浏览器线程在新匿名会话核对正文、封面、CSS/JS全部200，console为0 error/0 warning；目录/详情icon为 `data:,`，无根favicon请求。CMS UI按已记录范围抽样通过，最终证据已由UI线程归档。

本节完成包含pending取消/Esc防护的最新构建、Sharp、standalone/代理，以及撤回/恢复、503重试、pending、375px弹窗和fresh公开资源/favicon浏览器补验。本机测试账号密码与session已收尾，最终UI记录已归档。查询原生200%由浏览器线程完成全国机构单页任务抽样：inner720×500、CSS zoom1、document712无横溢，名称查询、清除、分页与历史导航URL/状态同步；既有省市组合筛选P2未通过，截图空白/裁切使完整视觉复核仍有证据缺口，不能宣称完整查询UI通过，详见 [交付验证](2026-12-11-delivery-verification.md) 与 [UI记录](2026-12-11-news-ui-baseline.md)。CMS UI结论只覆盖已记录抽样，不包含多页分页、全部上传错误、输入法/辅助技术或真实用户。既有596项查询测试、28项CMS单元、17项真实集成及首迁移结果仍归属原执行线程，也未将本机验证提升为正式部署结论。

## 交付与剩余门槛

新增/维护：`cms/.env.example`、`cms/README.md`、公开 Nginx snippet、本报告、独立 Next/PostCSS 配置、官方生成的 types/import map/初始迁移。`@payloadcms/translations` 按父任务显式固定为 3.96.0，官方中文配置由后端线程负责。README 包含初始化、角色、不可变文件、草稿发布、环境加载、生成/迁移命令、主站开关、备份恢复/回滚和 smoke 路径。

本范围 `git diff --check` 退出 0；因新文件尚未跟踪，另用 Node 逐行检查 13 个本线程维护/生成文件的行尾空白和冲突标记。Next 两个配置的 `node --check`、CMS `tsc --noEmit --incremental false` 均退出 0；额外核对显式翻译依赖、lock 根依赖和安装条目均为 3.96.0。环境模板 `git check-ignore` 无匹配，确认未被 `.env*` 规则误排除。

未验收：真实生产私有对象存储、含真实内容/对象的生产备份恢复、邮件送达、DNS/TLS、进程托管、正式 Nginx 上线与部署。首个迁移的本机独立空库 up/down/up 已通过；应用最终浏览器抽样与覆盖限制以主 Agent总报告为准。当前记录没有宣称生产可用，也未将抽样外推为全部后台UI状态通过。

## 后端最终回归（2026-12-11 22:52）

### 原生上传与分页

真实 Payload multipart 请求复现了原件上传携带固定 `prefix: references` 返回 400 的问题。`uploads.ts` 只允许带实际文件的 create 请求回传该集合固定 prefix；其他存储身份仍不可写，错误 prefix 和伪造 MIME 继续返回 400。固定版本 Payload 在 hook 前主动移除 filename/url/sizes/_objectKey，测试据此核对最终文件身份保持不变，不把库本身的字段清理错误地要求为 API 拒绝。GREEN 验证原生上传返回 201、真实 S3 adapter 写入内容与原始字节一致、PDF/DOCX 原件不进入公开媒体边界。

分页失败来自测试错误读取 `payload.count()` 不存在的 `totalPages`，原失败为 `1 !== NaN`。改为使用真实 `totalDocs` 和每页 12 条计算越界页，继续断言请求页、总数和结果语义。没有改变公开分页行为来迁就测试。

### 真实并发权限 RED → GREEN

新增 `cms/tests/users.integration.ts`，只在显式 `CMS_INTEGRATION_TEST=1`、本机且库名含 test 时运行；使用原测试库连接仅创建/删除随机 `eldercare_cms_owner_test_<UUID>` 数据库，不修改既有账号。临时库禁用 push，通过项目正式迁移建表，清理时先关闭 pool 再删除本次临时库。首次诊断遗留的唯一临时库 `eldercare_cms_owner_test_ef368a0b198b4bd3baa921c574964005` 已核对无连接并精确删除。

RED：没有事务锁时，两名 owner 并发互相降权的两次修改均成功（预期仅一次），已降权账号还可凭旧 user 对象创建账号。测试只通过真实 hook 的 75ms 延迟扩大计数和写入间的竞态，未替换 count 或数据库行为。

GREEN：`Users.beforeOperation` 在 Payload 已启动的写事务中取得 PostgreSQL advisory transaction lock，锁后从同事务重读操作者，再进入权限、目标和最后 owner 检查；事务不存在时返回 503。`disableBulkEdit` 位于 CollectionConfig 顶层，同时 hook 对无 ID 的批量 update 返回 400，避免 overrideAccess 的本地 API 绕过原生 403。两名 owner 时的批量拒绝也单独验证，避免误以为最后 owner 检查覆盖了批量竞态。账号创建、修改使用同一固定锁，业务 count 和实际更新沿用 req 的事务。未引入第二套账号或权限状态源。

后台设置 `admin.avatar: 'default'`，避免依赖 Gravatar 外网请求。

### 实际命令与结果

工作目录为 `cms/`，固定 Node 24.22.3；环境文件只由进程加载，未打印内容。以下均退出 0：

```powershell
rtk proxy ..\output\tools\cms-node\node_modules\node\bin\node.exe node_modules/typescript/bin/tsc --noEmit --incremental false
rtk proxy ..\output\tools\cms-node\node_modules\node\bin\node.exe node_modules/tsx/dist/cli.mjs --test tests/*.test.ts
rtk proxy ..\output\tools\cms-node\node_modules\node\bin\node.exe --env-file=../output/cms-local/.env.local ../output/cms-local/run-news-integration.mjs
$env:CMS_INTEGRATION_TEST='1'
rtk proxy ..\output\tools\cms-node\node_modules\node\bin\node.exe --env-file=../output/cms-local/.env.local node_modules/tsx/dist/cli.mjs --test --test-concurrency=1 tests/users.integration.ts
```

| 验证 | 最终结果 |
| --- | --- |
| TypeScript | 无错误，exit 0 |
| 单元测试 | 28/28，0 skip |
| 资讯真实集成 | 12/12，0 skip；含 multipart、真实对象字节、分页、草稿/公开版本、撤回和缺失对象 |
| 账号真实集成 | 5/5，0 skip；含两名 owner 时禁止 bulk、并发只成功一次、过期 actor 拒绝和最后 owner 保留 |

预期拒绝请求会记录对应 APIError，不属于测试失败。集成输出仍有未配置 email adapter 提示；资讯测试的 Payload/pg 依赖还提示同一 client 上并行 query 的未来弃用，当前固定 pg 版本全部通过。没有升级该传递依赖或掩盖提示。生产构建与真实浏览器验收由主 Agent 独立复验，不用此后端测试替代。生产私有桶、邮件、生产备份恢复和正式部署仍未验收。
