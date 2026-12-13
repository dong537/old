# 查询优化与资讯后台交付验证

日期：2026-12-11；2026-12-12 跨日补验。范围：分支 `feat/query-performance-news-admin` 中的目录查询优化，以及用户已批准的独立 Payload + PostgreSQL + 私有对象存储资讯后台。本文为汇总记录，证据按执行线程归属列出；文档整理线程未重新运行测试、构建、服务或浏览器。

**当前状态：代码已实现；最终 production build、standalone、公开代理与CMS UI抽样验收通过，包含撤回/恢复、503失败重试、pending取消/Esc防护及fresh公开资源/favicon补验，最终UI记录已归档。本机浏览器测试账号已轮换密码并撤销全部session。查询原生200%已完成全国机构单页任务抽样；省市组合条件存在既有P2未通过，完整布局截图另有空白/裁切证据缺口，不能宣称完整查询UI通过。没有正式部署。**

## 目标与实际行为

- 查询：13个目录采用同路径 URL 客户端导航，复用已加载索引，保留 GET 表单、浏览器返回/前进、清空条件和结果焦点语义；全国平台筛选聚合和文字规范化减少重复计算。没有修改采集器、原始数据或公开数据生成契约。
- 资讯：管理端上传 PDF/DOCX 私有参考原件与正文图片，编辑富文本、保存草稿、登录预览、发布和撤回。PDF/DOCX 不自动转换为正文。
- 权限和版本：编辑者不能发布/撤回/升权；发布者可发布和撤回；所有者管理账号。Payload 原生 drafts/versions/_status 是唯一发布状态源。已发布文章的新草稿不覆盖网站旧公开版；上传文件不可删除或原位替换，避免破坏历史版本。
- 公开：`/zixun/` 列表、详情和 sitemap 服务端渲染；图片每次核对当前已发布引用，参考原件不进入公开读取边界。主站导航默认关闭，待真实内容及正式访问验收后启用。

## 查询验证

| 项目 | 已执行结果 | 执行归属/证据 |
| --- | --- | --- |
| 完整单元 | 596/596通过，0失败 | 主 Agent；[实施记录](../../plans/2026-12-11-directory-query-performance.md) |
| 类型 | 目录与 prototype 两套 typecheck通过 | 主 Agent |
| 隔离静态产物 | Next构建 exit0；43,058页；sitemap 43,054 URL/3分片；123,609文件公开隔离扫描通过 | 主 Agent；未运行根 `data:build`，未覆盖既有输出 |
| 关键浏览器路径 | 查询/分页不重载同页 document、不新增已载入索引请求；历史输入同步、无匹配/清除、详情返回及真实网络失败/重试通过 | 浏览器线程；[逐项记录](query-performance-2026-12-11/browser-verification.md) |
| 独立审查 | 未发现阻塞问题，定向测试24/24通过 | [代码复核](query-performance-2026-12-11/code-review.md)、[最终复核](query-review-final.md) |
| 原生200%单页抽样 | Chrome inner720×500、CSS zoom1、document712无横溢；全国机构名称查询、清除、分页与Back/Forward的URL/状态同步，console0/0。既有省市组合P2未通过；截图空白/裁切，未完成完整视觉复核 | 浏览器线程；[最终UI记录](2026-12-11-news-ui-baseline.md)、[既有语义复核](query-review-final.md) |

同口径本机热编译单次样本：全国平台关键词1,439→90ms，翻页1,403→72ms。该样本只说明本机该次交互，不能据此宣称全部页面或线上达到同样速度。官方来源翻页单次842ms没有证明提速。

查询剩余限制：全国平台首访仍约40MB未压缩JSON，首次读取/解析瓶颈未分片；13个目录未逐页穷举，原生200%只覆盖全国机构单页，跨城市切片恢复及完整键盘路径未全面验证。该页从 `?q=养老` 精确点击“北京市”或focus+Enter会丢q并默认选“北京市经济技术开发区”；源码与HEAD对照确认清除q/budget/service/type及默认首城市是既有行为，本轮保留原筛选/URL语义，登记P2待修复，不能视作本次性能回归或完整UI通过。200% viewport截图空白、fullPage只捕获左侧，实际role/键盘/URL及几何检查有效，完整可见布局视觉复核仍有工具证据缺口。未测线上、低端设备、冷网络或其他浏览器。

## CMS 工程与真实集成

固定工具链 Node24.22.3、Payload3.96.0、Next16.4.5、PostgreSQL16。主 Agent已在最终后端源码上独立执行：

| 验证 | 结果与范围 |
| --- | --- |
| TypeScript | exit0，无类型错误 |
| 单元 | 28/28通过 |
| 资讯真实集成 | 12/12通过，含原生multipart、S3适配器真实对象字节、分页、草稿/公开版本、撤回和缺失对象 |
| 账号真实集成 | 5/5通过，随机隔离PostgreSQL库应用正式迁移，含两名owner时拒绝bulk、并发降权只成功一次、过期actor拒绝及最后owner保留 |
| 首迁移 | 独立空库up→down→up，public表0→22→0→22，状态No→Yes→No→Yes；UUID/版本表/发布状态/索引核验通过 |
| 代码审查 | 保留slug与PDF编码名称两项P2经RED/GREEN修复；最后owner锁及bulk边界独立源码复核无阻塞发现 |

命令和细节见 [本机运行时报告](2026-12-11-cms-runtime-report.md)、[独立审查](2026-12-11-cms-final-review.md)、[owner并发审查](2026-12-11-owner-concurrency-review.md)。预期权限/格式拒绝会记录APIError，不属于测试失败。未配置邮件、pg同client并行query的未来弃用提示仍保留，没有通过吞错或升级传递依赖隐藏。

## 运行产物与公开代理

- 主 Agent前次 `next build` exit0；standalone启动后 `/zixun/` 返回500。独立进程对比和单变量复制实验定位为生成产物遗漏Sharp/libvips匹配DLL，而非编译错误。源码已加入顶层及Next内置Sharp的精确Windows DLL追踪glob；2026-12-12 主 Agent确认重建产物已自动包含这两条路径的DLL，使用固定Node24.22.3启动standalone通过。
- standalone实际运行于 `127.0.0.1:3100`，与本机 `CMS_SERVER_URL` 同源。此前3101测试与3100的CSRF允许来源不匹配，导致Payload忽略Cookie、媒体关系查询403；回到3100后，后台媒体关系查询已由主 Agent在UI确认200，无需放宽媒体权限或关闭CSRF。
- 2026-12-12 主 Agent通过本机Nginx19100重新执行 `probe-public-content.mjs`：列表、真实已发布文章 `browser-review-942b7a97`、图片、sitemap和静态资源均200；SSR正文、来源、日期、主站canonical、no-store与无Set-Cookie断言通过。`probe-nginx.mjs` 的13项拒绝/跳转断言通过。早期upstream502只作为历史诊断，不再代表当前公开内容验证状态。
- 本轮曾因本机S3rver进程退出，图片返回500并记录 `ECONNREFUSED 127.0.0.1:19000`；主 Agent以正确Node隐藏重启对象服务后，公开smoke再次通过。该失败属于本机依赖进程不可用，未通过返回假图或吞错掩盖；进程托管仍是正式部署门槛。
- 2026-12-12 主 Agent补验：包含撤回 dialog、更多操作名称与 favicon 的production build退出0；CMS 28项单元与typecheck、根typecheck均退出0。standalone Sharp独立probe成功，版本0.34.5、vips8.17.3，实际生成91字节图片；同一轮19100公开列表、文章、图片、sitemap与静态资源均200，13项Nginx拒绝/跳转断言全部通过。
- pending取消/Esc防护完成后，主 Agent再次production build退出0，编译、TypeScript与静态生成均通过；复制static并在同源3100启动standalone后，独立Sharp probe再次退出0（0.34.5/vips8.17.3/91字节），19100列表、文章、独占PNG、sitemap与static均200，SSR、canonical、no-store及无Cookie断言通过，13项Nginx拒绝/跳转再次退出0。最终产物的撤回/恢复、503失败重试及pending边界已通过下述真实浏览器补验。
- 此次重建首次因仍运行的本项目standalone锁住Windows libvips DLL，清理时出现 `EPERM unlink`；主 Agent停止已核对的本任务父/子进程后重建通过。这是重建操作顺序问题，没有修改源码规避；README已补充重建前停止当前测试服务的说明。
- Nginx本机wrapper已 `nginx -t` 和reload通过；正式宿主的完整配置、路径顺序、DNS/TLS与进程托管没有验证。Windows产物含平台依赖/目录junction，正式目标平台需重新构建和运行验收。
- 主 Agent最终只读入口复查：`http://127.0.0.1:3100/zixun/`、`http://127.0.0.1:3100/zixun/admin/`、`http://127.0.0.1:3011/eldercare/` 均200；此项仅确认当前入口可访问，不替代上述任务验收。

## 浏览器与 UI

浏览器线程已实际完成：publisher登录→上传PDF/DOCX/PNG→新建正文、分类及来源→保存草稿→登录预览→发布→保存第二版草稿但公开仍第一版→预览第二版→再次发布→撤回后详情404、列表和sitemap移除。匿名预览和公开草稿404。公开列表/详情320/375/768/1024/1440未见横向溢出，未捕获新增JS runtime error。

真实Chrome200%已通过原生设置建立（1440×1000外部视口，布局视口720×500、DPR2、CSS zoom1），资讯目录、详情与后台编辑无页面横向溢出。公开分类→详情→Back/Forward、分类直达/刷新和skip link焦点路径通过。后台375px标题区8px溢出经最小flex修复后复验document/body均375、账号入口可见。CMS UI按记录范围抽样通过；多页分页、全部上传错误、真实中文输入法、触屏、屏幕阅读器及并发编辑等未全面覆盖。

2026-12-12 主 Agent在production浏览器中确认：“更多操作”的role/name、撤回dialog标题与完整文章名、初始焦点在取消、Tab循环及未提交时Esc关闭后焦点恢复均通过。独立源码审查确认撤回请求与原生Payload全部语言撤回一致，权限由服务端执行，更新基于最新草稿，版本与表单同步无额外阻塞发现；审查另发现处理中“取消”/Esc关闭弹窗仍让请求继续，容易被误认成操作已取消。设计线程已增加pending禁用取消、同步ref守卫、`onCancel.preventDefault()`和等待反馈，源码、typecheck、新构建及HTTP补验通过。此问题不等于已证实丢稿，也未被基础Esc焦点检查覆盖。

主 Agent已在最终产物真实浏览器复验：单次PATCH延迟3500ms并返回JSON503时，dialog为 `aria-busy=true`，取消与确认按钮disabled，Esc不能关闭；503后dialog保留错误、没有成功notice，按钮恢复。移除拦截后重试撤回成功，成功notice获得焦点；匿名文章与独占图片404，列表及sitemap移除；恢复发布后四项均200。常规撤回成功notice在30秒后仍保留焦点。375px dialog、初始取消焦点与无横向溢出也通过；最新CMS单元28/28。

浏览器线程最新fresh匿名公开会话已确认正文、封面、CSS、JS全部200，console为0 error/0 warning；资讯目录/详情的icon为 `data:,`，没有根favicon请求。CMS UI最终记录与全国机构原生200%补充抽样均已归档，查询既有组合筛选P2与截图证据缺口单独保留。参见 [UI基线与验收记录](2026-12-11-news-ui-baseline.md)。本轮是开发者自测，没有真实用户参与；截图不替代任务和状态验证，不将本机抽样外推为生产或所有状态完成。

主 Agent已完成隔离本机browser fixture账号收尾：随机轮换密码、新密码登录验证成功，再撤销全部session；旧/新token访问 `/users/me` 均返回null，命令exit0，输出未含账号字段。本操作只影响本机测试账号，文档不记录凭据，不作为生产账号或邮件恢复验证。

## 未部署及生产门槛

本机对象服务是S3rver落盘服务，匿名原始对象可能200；它只能证明SDK/HTTP/持久化及应用层授权，不能证明生产私有桶或签名安全。真实供应商私有桶、最小权限与匿名原件拒绝尚未验收。

邮件adapter未配置，邮件送达和密码恢复未验收。生产数据库与对象一致备份/恢复、正式迁移、正式Nginx/DNS/TLS、进程托管、监控与部署均未完成；没有购买或创建生产资源。首迁移down会删除CMS表，不得当作有内容生产库的常规回滚方案。

没有提交或正式部署；不得把本机性能、空库迁移或代理wrapper结果表述为线上提速或生产安全通过。操作步骤与恢复路径见 [CMS README](../../../cms/README.md)。

## 未来知识库兼容性

本轮改善了文章上传/编辑、原生版本审核边界、独立增量发布、结构化来源及日期、初始HTML和稳定UUID/URL引用。内容与页面模板分离，公开DTO可在adapter边界替换，未引入重复发布状态。机构/服务的显式ID关联仅预留，未实现跨系统引用完整性或自动关联，不把预留字段宣称为知识库集成。查询缓存按快照身份读取和失效，只是加速副本，不改变权威数据源或来源语义。

## 最后核对

- [x] 文档区分源码事实、独立审查、主 Agent测试和UI自测。
- [x] 明示首访索引、抽样范围、S3rver、邮件和未部署限制。
- [x] 主 Agent补齐Sharp DLL自动追踪、同源standalone、公开内容及Nginx拒绝/跳转证据。
- [x] 主 Agent补齐dialog/更多操作/favicon版本的构建、28项单元、CMS及根typecheck、Sharp独立probe、代理补验与基础弹窗键盘证据。
- [x] 主 Agent补齐pending取消/Esc修复后的再次构建、独立Sharp probe、standalone及公开代理证据。
- [x] 主 Agent补齐最终产物的撤回/恢复、503重试、pending边界和375px弹窗证据。
- [x] 主 Agent完成本机browser fixture密码轮换与全部session撤销，旧/新token失效验证通过。
- [x] 浏览器线程补齐fresh public/favicon与CMS UI抽样结果；覆盖边界如实记录。
- [x] 浏览器线程归档最终CMS UI与全国机构原生200%任务抽样；既有省市组合P2未通过及截图空白/裁切缺口分别记录，未宣称完整查询UI通过。
- [x] 主 Agent最终核对汇总、UI报告与既有查询P2证据；`rtk git diff --check`退出0，包含未跟踪文件的106个改动路径中105个文本文件空白/冲突问题为0，未忽略敏感路径为0；环境文件、依赖、构建产物和本机测试凭据/轮换脚本的忽略规则已核对。最终仅同步文档，未重复已通过的构建或测试。
