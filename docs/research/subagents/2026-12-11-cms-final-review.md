# CMS 独立最终审查

日期：2026-12-11。审查 Agent：`cms_final_review`。基线为当前未提交的 `cms/`、`components/SiteHeader.tsx` 和 `deploy/nginx-zixun-public.conf`，对照已批准的资讯后台设计与实施计划；不审查其他目录查询改动。原审查时后端仍在修复原生版本恢复；下方保留原始发现及当时证据，最新主 Agent 回归状态另列于文末。

本轮未访问 `data/private/`、环境文件、账号或凭据，未运行采集器或根项目 build。fast-context 缺少 Windsurf key 已由前序任务记录，本轮采用 `rg`、直接源码、安装版本源码和纯函数验证。没有生产资源、DNS/TLS 或部署操作。

## 发现

### P2（已修复）：允许保存与公开路由冲突的永久 slug

- 位置：`cms/src/features/news/validation.ts:19–20`；对照 `deploy/nginx-zixun-public.conf:12–13`、`cms/src/collections/News.ts:53–54`。
- 触发：首次创建稿件使用 `admin`、`api` 或 `preview` 作为 slug。它们符合现有小写字母规则，纯函数 `assertNewsContent({ slug })` 均接受；公开代理却明确返回 404。
- 影响：文章能够进入发布数据和 sitemap，读者打开链接得到 404；slug 首次保存后不可修改，普通编辑流程无法修正该 URL。`media`、`_next` 等基础设施名称也应保留，避免未来路由冲突。
- 建议：服务端拒绝保留的单层路由名称；保留草稿未填写 slug 的能力，发布时继续拒绝空 slug。覆盖合法相似词（例如 `admin-guide`）以免过度封禁。
- 证据：内存纯函数执行输出 `acceptedSlugs: ["admin","api","preview","media"]`，退出 0；未为复现写入数据库。

### P2（已修复）：PDF 名称转义绕过受限动作筛选

- 位置：`cms/src/features/uploads/validation.ts:74–76`。
- 触发：标准 PDF 名称可用 `#HH` 编码字符；`/J#61vaScript` 与 `/JavaScript` 语义相同。现有校验只对原始字节使用正则，完整一页 PDF 中的 `/OpenAction` 指向 `/S /J#61vaScript` 时被接受。
- 影响：校验对外声称拒绝脚本/启动动作，但上传者能用标准编码绕过这一限制。原件仍是私有的，本轮没有发现该缺陷会使匿名访客读到原件；是否执行取决于管理员使用的 PDF 阅读器。
- 建议：筛选前对 PDF 名称 token 的标准 `#HH` 编码规范化，拒绝原有受限动作及嵌入文件名称；保留明确边界：此措施不解析压缩对象流，不等于完整 PDF 安全解析或全面恶意文件扫描。
- 证据：使用真实 xref/offset 的内存 PDF，`/JavaScript` 被拒绝，等价 `/J#61vaScript` 被 `validateUpload('references', ...)` 接受。未打开或执行 PDF。

### P2（已由后续修复和真实集成关闭）：最后一名 owner 保护存在竞争窗口

- 位置：`cms/src/collections/Users.ts:29–31`。
- `count(owner) >= 2` 与修改角色之间没有显式串行化；两个 owner 同时降级不同账号时，可能分别读到 2，最终没有 owner。配置未指定串行化事务隔离或为该不变量加锁。
- 原审查未操作数据库或账号，不能把当时风险表述为已复现。后端随后以真实 PostgreSQL 复现并增加事务锁、锁后 actor 重读及 bulk 拒绝；主 Agent 对最终源码复跑5/5通过，详见文末。本审查 Agent 不改 collections。

## 已核对的边界

- 角色由服务端 access/hooks 执行；匿名注册、编辑者直接发布/撤回/升权均有拒绝路径。上传删除和原位替换默认关闭，文件身份字段不能从普通 API 修改。首次 owner 创建仅允许空库和专用脚本 context。
- 公开读取集中在 `features/news/public.ts`：固定 `draft:false`、发布过滤、`depth:0` 与字段白名单。正文、摘要、来源映射不包含私有参考原件、账号或后台元数据；公开页采用服务器初始 HTML。
- 公共媒体每次查当前已发布文章的派生引用，再读取私有对象；未引用或撤回的独占图片不获得匿名读取权限。媒体响应为 `no-store`，没有公开桶副本或匿名预签名 URL。S3 adapter 保留 Payload 文件读取权限检查；原件没有自建公开下载路由。
- `projectBody` 只投影允许节点，React 输出文本；没有任意 HTML 注入。正文和来源链接仅允许无凭据的 HTTP(S)，公开图片使用本站 UUID 路径。未发现可直接利用的公开 XSS 路径。
- 主站 Nginx 仅代理 GET/HEAD 的列表、文章、sitemap、UUID 图片与静态资源，拒绝管理/API/预览路径，去掉 Cookie/Authorization 与 Set-Cookie。独立 CMS 域保留认证；主站导航默认关闭，启用时使用原生 `/zixun/` 链接避免根应用 basePath。
- 生产 schema push 关闭，有官方首个 migration、types/import map 与锁定依赖；没有手造第二套发布状态表。README 明确迁移/备份/回滚顺序，不能以应用降版替代数据恢复。

这些结论来自代码和固定安装包行为核对，不替代真实数据库、对象供应商、浏览器或生产代理验证。

## 未来知识库兼容性

- 文章内容存储在独立结构化集合，列表和详情复用模板，没有把内容硬编码进组件；UUID、不可变 slug、来源及日期语义能供后续 adapter 稳定引用。
- Source of Truth 仍是 Payload 原生文档、drafts/versions；公开 DTO 按需映射，没有重复保存发布投影。后续知识库可在 adapter 增加 `kind: 'news'` 与 schema 映射，无需先统一所有内容模型。
- 机构/服务关联为显式 ID 字段，未按名称推测；接入时仍需人工确认和目标数据源校验。当前字段没有实现跨系统引用完整性，不能把“已预留”宣称为“已集成”。
- 公开动态读取支持独立增量发布，不触发既有静态机构目录全量构建。原件保持私有、正文为人工编辑，不把上传文档自动解析为权威知识条目。

## 验证限制与交付门槛

- 本轮最初为独立只读审查，仅执行两组无环境依赖的纯函数复现；没有自行运行集成测试或浏览器，不以其他 Agent 报告代替本轮亲自执行结果。
- 本机 S3rver 不完整执行私有 ACL/签名，前序报告已明确匿名原始对象可能 200。真实供应商桶隐私、服务账号权限与匿名原件拒绝仍须发布前验证；当前实现配置私有不等于该验证已通过。
- 生产域名/TLS、正式 Nginx 完整配置顺序、生产迁移与备份恢复、真实邮件/密码恢复未完成，均已在方案或 README 中公开；本轮没有发现被隐藏成成功的实现。
- 原生历史版本查询/恢复由后端 Agent 修复；需要主 Agent 最终合并确认真实 REST、登录预览、草稿保留旧公开版、恢复成草稿、发布、撤回和媒体授权的最新结果。

## 修复授权与状态

主 Agent 在本报告完成前明确扩大授权：只修上述两项已复现 P2 的纯校验与行为测试，不改 collections。修复已完成：

- `assertNewsContent` 拒绝 `admin`、`api`、`preview`、`media`、`_next`；测试同时保留空 slug 草稿、发布必填校验和 `admin-guide` 等合法相似词。
- PDF 检查先对名称 token 的 `#HH` 仅解码一次，再执行已有受限名称筛选。完整 PDF fixture 覆盖 `JavaScript`、`JS`、`Launch`、`EmbeddedFile`、`RichMedia` 的编码形式，以及不得二次解码的字面量名称。未引入完整 PDF 解析器，仍不检查压缩对象流，不代表全面恶意文件扫描。
- RED：在修复前执行 `rtk proxy ../output/tools/cms-node/node_modules/node/bin/node.exe --import tsx --test tests/validation.test.ts tests/uploads.test.ts`，15 项中 13 通过、2 失败，分别命中两项已复现缺陷，退出 1。
- GREEN：最新执行 `rtk proxy ../output/tools/cms-node/node_modules/node/bin/node.exe --import tsx --test tests/*.test.ts`，27/27 通过，退出 0；包含后续补充的嵌入文件、RichMedia 和仅解码一次用例。
- 类型检查：`rtk proxy ../output/tools/cms-node/node_modules/node/bin/node.exe node_modules/typescript/bin/tsc --noEmit`，退出 0。命令均在 `cms/` 执行，固定 Node 24.22.3；项目无独立 lint 脚本。

本 Agent 仅修改两项纯校验、三份测试/fixture 和本报告；未改 collections、owner 保护或版本恢复，未自行运行集成、浏览器或构建。上面的27/27为该次纯校验修复时的执行结果；最终源码的后续回归见下，不追改原始证据。本次纯校验修复不消除前述真实供应商、生产与端到端验证限制。

## 主 Agent 后续回归状态

本节由交付文档线程根据主 Agent 已执行结果补记，区别于 `cms_final_review` 的亲自源码审查和纯函数命令：

- 最终源码的 CMS TypeScript 退出0、纯单元28/28、资讯真实集成12/12、账号真实 PostgreSQL 集成5/5均通过。账号测试在随机隔离库应用正式迁移，覆盖两名 owner 时拒绝 bulk、并发降权只成功一次、过期 actor 拒绝和最后 owner 保留；源码独立复核见 [并发审查](2026-12-11-owner-concurrency-review.md)。
- 原生 multipart 上传、真实对象字节、公开 DTO、分页、草稿不覆盖旧公开版、撤回及缺失对象已纳入资讯真实集成。UI 线程已实际走通上传、编辑、草稿、登录预览、发布、新草稿保留旧公开版、再发布和撤回；完整键盘/响应式最终结论以 [浏览器报告](2026-12-11-news-ui-baseline.md) 为准。
- 本机 Nginx 公开代理的13项拒绝/跳转，以及列表/详情/sitemap/media/static的真实200、SSR正文/来源/日期、canonical与响应头检查通过；未作为正式域名/TLS验收。
- 首次最终 Next build 退出0，但 standalone 路由500，已由独立进程单变量实验定位为 Sharp/libvips DLL 遗漏。主 Agent加入精确文件追踪配置后，包含dialog、更多操作、favicon及pending取消/Esc防护的production重建已退出0（编译/TypeScript/静态生成全部通过）。独立standalone Sharp probe加载0.34.5/vips8.17.3并生成91字节图片；最新产物经19100的列表/文章/独占PNG/sitemap/static全200，SSR/canonical/no-store/无Cookie及13项Nginx拒绝跳转断言通过。
- pending修复重建首次因本项目运行中的standalone锁住Windows libvips DLL而 `EPERM unlink`，停止已核对的本任务进程后重建通过，README已记录操作顺序。基础dialog名称、初始取消焦点、Tab及未提交Esc恢复已经production浏览器验证。
- 主 Agent已补齐最终产物真实浏览器：单次PATCH延迟3500ms后JSON503时，pending `aria-busy=true`、取消/确认disabled且Esc不关闭；503后保留错误、无成功notice且按钮恢复。移除拦截后重试撤回成功、notice聚焦，匿名文章/独占媒体404且列表/sitemap移除；恢复发布后四项200。常规成功notice30秒后仍聚焦，375px dialog、取消焦点及无溢出通过；最新CMS单元28/28。
- 隔离本机browser fixture账号已由主 Agent随机轮换密码，验证新密码登录并撤销全部session；旧/新token的 `/users/me` 均null，命令exit0，输出不含账号字段。没有记录凭据或触及生产账号。
- 浏览器线程fresh匿名公开补验确认正文/封面/CSS/JS全200、console 0 error/0 warning；目录/详情icon为 `data:,`、无根favicon请求。CMS UI最终记录已归档，按已记录范围抽样通过，多页分页、全部上传错误及输入法/辅助技术等未全面覆盖。
- 查询原生200%已由浏览器线程补全国机构单页任务抽样：inner720×500、CSS zoom1、document712无横溢，名称查询、清除、分页与Back/Forward的URL/状态同步。经源码/HEAD复核的既有省市组合P2仍未通过；viewport截图空白、fullPage裁切使完整视觉复核仍有工具证据缺口，不宣称完整查询UI通过。范围和证据见 [交付验证](2026-12-11-delivery-verification.md) 与 [浏览器报告](2026-12-11-news-ui-baseline.md)，不声称正式部署或全部UI状态通过。

实际供应商私有桶、邮件/密码恢复、生产备份恢复、正式代理/DNS/TLS与部署仍未验收；本次只交付本机代码和已记录证据。
