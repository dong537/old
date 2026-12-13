# 资讯后台实施计划

日期：2026-12-11；2026-12-12 跨日补验。用户已批准方案，按模块委派实施，无重复选型审批。

**目标：** 独立 Payload 后台完成资料上传、正文编辑、草稿预览、发布撤回与 SSR 资讯阅读。

**架构：** cms/ 独立 Payload + PostgreSQL + 私有 S3；Payload 原生 drafts/versions 是唯一版本状态。主站保持静态，资讯使用 /zixun basePath。

**技术：** Node 24.22.3、Payload 3.96.0、Next 16.4.5、React 19、TypeScript、官方 S3/Postgres adapter。

## 全局约束

不运行采集器，不读写 data/private，不运行根数据构建，不覆盖已有查询优化。密钥只在环境变量或 output/ 忽略文件。测试内容不得进入生产。没有真实已发布文章时主站栏目入口默认隐藏。

## 修订设计决策（替代设计稿相应旧条款）

1. 用户批准包含实施。旧文中“再次审阅后实施”不再适用。
2. 删除自定义 revision、发布指针、审核状态、公开投影存储和发布事件表，使用原生 drafts/versions/_status。public DTO 按白名单临时映射，draft:false 查询旧公开版本。版本恢复先草稿再发布。
3. 所有对象保持私有；不复制到公开桶。公开 media 路由每次检查当前已发布文章的图片引用，流式读取私有对象并 no-store。参考原件永远仅管理员读取。未引用/已撤回图片匿名404。
4. slug 创建后不可修改，暂不做旧 slug 重定向。管理并发采用原生编辑锁，不承诺通用 REST 的自动冲突合并。首版没有独立送审步骤。
5. CMS basePath=/zixun。主站代理页面、sitemap、media 和 /zixun/_next 资源，禁止 admin/api/preview；CMS 域预览需登录、noindex/no-store，公共内容 canonical 固定主站。
6. 主站新增显式开关控制的根级原生 /zixun 链接，首篇真实内容部署验证后启用。生产资源、DNS/TLS、费用和正式部署不在本次授权内。
7. 首版所有角色均禁止删除或替换已上传文件；修改内容时上传新文件，保留旧对象与历史版本引用。不做自动清理，避免破坏版本恢复。

## Task 1：真实依赖和环境

- [x] cms/package.json、独立 lock/tsconfig/next.config，锁版本验证 peer。
- [x] 本机127.0.0.1测试 PostgreSQL + 隔离工具链及 S3rver；S3rver 不证明生产私有桶安全，真实私有桶验证留待正式发布前。
- [x] 阅读安装包源码验证原生草稿、文件权限与 basePath，记录真实证据。

## Task 2：模型与权限

- [x] collections/Users、News、Media、References；features/news 校验与上传校验；payload.config。
- [x] 行为测试覆盖匿名草稿/文件边界、editor 发布/升权拒绝、草稿保留旧公开版、上传校验与 slug 不可改；CMS 单元28/28、资讯真实集成12/12通过。
- [x] access/hooks、原生 drafts 与最后 owner 并发保护完成；随机隔离 PostgreSQL 库账号真实集成5/5通过。
- [x] 已记录保留 slug、PDF 编码名称和 owner 竞争窗口的实际 RED → GREEN；不把其他仅有 GREEN 的测试追认成先行 RED。
- [x] owner bootstrap 仅环境注入；生成 Payload types/importmap/migrations；独立空库 up/down/up 已验证。

## Task 3：SSR 与公开接口

- [x] public.ts：listNews({page,category})、getNews(slug)、getPublishedImage(id)，只选公开字段，分页12，稳定排序。
- [x] DTO、撤回、引用图片访问与错误传播已纳入真实集成；列表按白名单选择字段，不全量读取文章正文。
- [x] 列表/详情/sitemap/media/已登录preview已实现；主 Agent 通过本机公开代理核对 SSR 正文、来源、日期、canonical、no-store 与无 Set-Cookie。
- [x] UI manifest/研究记录；沿用主站品牌，默认后台界面，不另造组件体系。

## Task 4：接入与验收

- [x] 根 tsconfig 排除 cms，SiteHeader 可选资讯入口。
- [x] 独立 nginx snippet、CMS README/env example、migration/备份恢复/回滚/smoke命令。
- [x] 独立 typecheck、28项单元、12项资讯真实集成与5项账号真实集成通过；独立空库迁移 up/down/up 通过。
- [x] 独立源码审查发现的保留 slug、PDF 编码名称和 owner 并发/批量边界已修复并复验，见对应审查报告。
- [x] Sharp修复后的standalone及真实HTTP补验：主 Agent确认重建自动包含顶层及Next内置两路径DLL，固定Node24.22.3同源3100启动；19100公开内容与13项拒绝/跳转通过。
- [x] 包含撤回dialog、更多操作名称与favicon的production build、28项单元、CMS及根typecheck、standalone Sharp独立probe与代理补验通过；基础dialog标题/焦点/Tab/未提交Esc路径已实测。
- [x] pending取消/Esc防护修复后的production重建exit0，编译/TypeScript/静态生成全部通过；最新standalone Sharp及19100内容/13项拒绝跳转复验通过。
- [x] 修复后production浏览器smoke：正常撤回/恢复、单次延迟PATCH的JSON503失败/重试、pending取消/Esc边界、375px dialog及成功notice焦点通过。
- [x] 隔离本机browser fixture密码已随机轮换、新密码登录验证成功并撤销全部session，旧/新token失效验证通过；未记录凭据。
- [x] CMS真实浏览器主流程、503失败恢复、320/375/768/1024/1440与原生200%抽样、窄屏/键盘修复及fresh公开资源/favicon通过；多页分页、全部输入法/上传错误等未全面覆盖，最终记录已由UI线程归档。
- [x] 主 Agent核对最终汇总与UI记录，完成查询性能和CMS证据/剩余限制交付；最终diff及包含未跟踪文本的空白/冲突、敏感路径与忽略检查通过。首访索引、既有筛选P2、200%截图缺口及生产门槛保留，未提交或部署。

## 当前证据

查询独立复核：主 Agent 重新执行 npm test（596/596）、npm run typecheck（目录与 prototype 两套）、git diff --check，均退出0；文档整理线程未重跑。原报告已有静态浏览器与导出证据。浏览器线程已补全国机构单页原生200%任务抽样：inner720×500、CSS zoom1、document712无横溢，名称查询、清除、分页与Back/Forward的URL/状态同步；其他12入口未逐页验证。精确点击或键盘选择北京市丢q并默认首城市属于经源码/HEAD核对的既有P2，本轮保留筛选/URL语义，登记待修而不扩大范围。viewport截图空白、fullPage只捕获左侧，完整可见布局视觉复核仍有工具证据缺口，不能宣称完整查询UI通过。本轮未上线，首次索引仍约40MB。

CMS 主 Agent 已独立执行纯单元28/28、TypeScript exit 0、资讯真实集成12/12及账号真实 PostgreSQL 集成5/5。原生 multipart 上传、草稿/公开版本与最后 owner 竞争/过期角色/批量修改边界已通过。首迁移在独立空库 up/down/up 通过。此前 Next build 退出0，但 standalone 运行500，根因是产物遗漏 Sharp 的匹配 DLL；2026-12-12 主 Agent确认配置修复后重建已自动包含顶层及Next内置两路径DLL，并以正确Node24.22.3在同源127.0.0.1:3100启动。此前3101与CSRF配置3100不匹配导致的媒体关系查询403，回到3100后UI已确认200；没有放宽私有媒体权限。

2026-12-12 主 Agent经本机Nginx19100重新执行 `probe-public-content.mjs`：列表、真实文章 `browser-review-942b7a97`、图片、sitemap和静态资源均200，SSR正文、来源、日期、canonical、no-store及无Set-Cookie断言通过；`probe-nginx.mjs` 的13项拒绝/跳转也通过。本机S3rver进程曾退出并令图片500（ECONNREFUSED19000），以正确Node隐藏重启后公开smoke恢复通过；正式进程托管仍待部署阶段验收。历史502仅是应用未启动时的早期转发验证，已由后续真实内容验证补齐。

包含撤回dialog、更多操作名称与favicon的production build已退出0，28项CMS单元及CMS/根typecheck均退出0；该standalone Sharp独立probe加载0.34.5/vips8.17.3并生成91字节图片，同一轮19100公开内容全200及Nginx13项断言通过。主 Agent真实浏览器已验证“更多操作”role/name、dialog标题/完整文章名、初始取消焦点、Tab循环与未提交Esc焦点恢复。独立只读源码审查发现pending时“取消”/Esc关闭弹窗但PATCH仍继续，可能被误认成取消操作；设计线程已补pending禁用取消、同步ref与Esc防护及等待反馈。权限、最新草稿作为更新基础及版本/表单同步未发现额外阻塞。

pending修复后的重建首次因本任务standalone锁住Windows libvips DLL而 `EPERM unlink`，停止已核对的本任务父/子进程后再次重建exit0（编译/TypeScript/静态生成全部通过）。复制static并在同源3100启动最新standalone后，Sharp独立probe再次退出0（0.34.5/vips8.17.3/91字节），19100列表、文章、独占PNG、sitemap和static全200，SSR/canonical/no-store/无Cookie及13项Nginx拒绝跳转断言通过；README已补Windows重建前停止当前服务的操作约束。

最终production浏览器已实测：单次PATCH延迟3500ms后JSON503，pending期间 `aria-busy=true`、取消/确认disabled且Esc不关闭；失败后保留错误、不出现成功notice且按钮恢复。移除拦截重试撤回成功，notice聚焦；匿名文章/独占图片404、列表/sitemap移除；恢复发布后四项均200。常规撤回notice30秒仍聚焦，375px dialog、取消焦点及无横向溢出通过。最新CMS单元28/28。主 Agent随后随机轮换隔离本机browser fixture密码，验证新密码登录并撤销全部session，旧/新token的 `/users/me` 均null，命令exit0且输出不含账号字段；此步骤不涉及生产账号。

浏览器线程fresh匿名公开会话确认正文/封面/CSS/JS全部200、console 0 error/0 warning，资讯目录/详情icon为 `data:,`、没有根favicon请求。CMS UI按已记录范围抽样通过；多页分页、全部上传错误及输入法/辅助技术等限制保留。CMS最终UI与查询原生200%单页任务抽样记录均已归档，查询既有组合筛选P2未通过及截图证据缺口单列。主 Agent最终只读复查本机资讯、管理端与主站入口均200，仅证明当前可访问。验收汇总见 [交付验证](../../research/subagents/2026-12-11-delivery-verification.md)；最终 UI 结论见 [浏览器报告](../../research/subagents/2026-12-11-news-ui-baseline.md)。

fast-context 缺少 Windsurf API key，已改用 rg/直接读源码，不重复失败尝试。官方文档网络失败，依赖行为以安装包源码和真实集成为证。
