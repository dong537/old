# 资讯管理与公开阅读 UI 基线

日期：2026-12-11（Asia/Shanghai）。范围：已批准的独立 Payload 后台与 `/zixun/` 资讯；包含编码前研究与后续实施证据。规则：项目及用户提供的 AGENTS.md；Skill：frontend-design、playwright、verification-before-completion；执行模型：GPT-6（当前运行时未暴露精确子版本）。

## 已核对的项目事实

- `components/SiteHeader.tsx`：桌面按任务分组导航、移动端原生 details；“政策资讯”组现有养老政策、长护险指南、办事指南。官方快照现有入口 `/zhengce/`，不能替换成站内自有文章。
- `app/zhengce/page.tsx`：面包屑、栏目标题/范围、列表、来源口径；`app/zhengce/[id]/page.tsx`：分类、标题、发布单位/日期、正文、来源说明、相关资料与返回路径。
- `tailwind.config.ts` 与 `app/globals.css`：白底、红色品牌 `#CF1322` / 深红 `#A80F1C`，正文 `#333333`、辅助文 `#707070`、边线 `#E5E2DF`，系统中文无衬线，2px 轻圆角、无装饰阴影。新资讯页应遵循这些语义，不从现有大型 CSS 中整包复制目录样式。
- `docs/design/content-knowledge-architecture-contract-2026-12-09.md`：来源与日期语义、稳定 ID/URL、审核状态与公开投影必须分离；核心正文初始 HTML 可读；无真实发布内容时不向主站增加不可用入口。

## 同类样本与证据边界

编码前在 2026-12-11 通过 HTTPS 请求读取官方 HTML，只有文档文字/DOM 结构证据；CUA 返回 `The browser access host is unavailable`，Brave 搜索返回 `fetch failed`。后续使用 Playwright CLI 在真实 Chrome 中补读 WordPress 两篇官方文档的操作截图及 NHS 阅读页面，得到下列亲眼观察依据。没有重试相同失败输入；同类样本不替代本项目后台的浏览器验收。

| 样本、页面、角色 | 可核验内容 | 采用 / 调整 / 不采用 |
| --- | --- | --- |
| [WordPress Block Editor](https://wordpress.org/documentation/article/wordpress-editor/)，官方文档，文章编辑者；HTTP 200 | 文档说明编辑 workspace、顶部工具栏、设置侧栏；明确区分保存草稿与发布，成功保存变为 Saved；发布后可打开前台查看 | 采用“编辑→保存草稿→预览→发布→查看公开页”路径及真实完成反馈。实现用 Payload 原生界面，不引入 WordPress 编辑器、主题、插件或块体系 |
| [WordPress Posts screen](https://wordpress.org/documentation/article/posts-screen/)，官方文档，回访运营者；HTTP 200 | 文档说明标题链接进入编辑；状态、作者、分类和日期列；列表上方搜索、状态及日期/分类过滤；发布与最后修改日期区分 | 采用紧凑列表、标题入口、状态/分类过滤与明确日期列。首版保留 Payload 原生筛选；不扩展批量发布、Sticky、密码文章、公开注册与排期 |
| [NHS Care homes](https://www.nhs.uk/conditions/social-care-and-support-guide/care-services-equipment-and-care-homes/care-homes/)，官方养老照护阅读页，家属/照护者；HTTP 200 | DOM 含 Home→Social care and support guide→上级栏目面包屑、返回上级链接、Care homes H1、按实际决策分节的 H2（何时考虑、类别、费用、支付）及同主题出口 | 采用面包屑、可扫描标题、正文内相关出口、返回上级的阅读路径。资讯根据真实稿件组织标题，不复制 NHS 医疗建议、品牌蓝色、英国费用与服务规则，也不冒充临床审核 |
| [Payload Admin overview](https://payloadcms.com/docs/admin/overview)，目标后台，编辑者 | 直连失败：`无法连接到远程服务器`。没有获得在线官方 UI 截图 | 保留已批准的 Payload 原生 Admin+Lexical 技术方向；运行本地真实实例后补证默认列表、表单、保存/发布和文件管理行为 |

2026-12-11 补证截图：

- `output/playwright/reference-wordpress-editor.png`：官方文档中的编辑器操作截图。亲眼可见顶部 Save draft / Publish、中央正文、右侧文章设置；这是文档图片，不是登录后的 WordPress 交互测试。
- `output/playwright/reference-wordpress-posts.png`：官方文档中的文章列表操作截图。亲眼可见左侧内容导航、Add Post、状态链接、搜索、日期/分类过滤、标题/作者/分类/日期列；同样不代表测试过 WordPress 后台。
- `output/playwright/reference-nhs-care-homes.png`：真实阅读页 1440×1000 视口截图。拒绝分析 cookie 后，可见主导航、面包屑、大标题、导语、单栏正文和 H2/列表；正式地址重定向为 `https://www.nhs.uk/social-care-and-support/care-services-equipment-and-care-homes/care-homes/`。

据此采用熟悉的内容导航、状态/分类过滤、正文与元数据分区，以及阅读页的面包屑和分节正文。公开页保留项目红白品牌和来源列表；后台保留 Payload 原生工作区。后续已补本项目 Payload 真实界面与角色流程自测；同类产品的触屏和键盘行为仍未验证。NHS 是照护指导阅读场景，不能推断其是资讯运营后台，亦不能据三个样本声称“多数竞品”。

## 任务路径与线框

首次运营：在 CMS 域登录 → 资讯列表 → 新建 → 输入标题/稳定 slug/摘要/分类/来源 → 上传参考资料、选择封面 → Lexical 编辑正文 → 保存草稿 → 身份校验的预览 → 发布 → 查看正式公开页。

回访运营：登录 → 按标题/状态找稿 → 编辑已发布文章 → 保存草稿（旧版仍公开）→ 预览 → 更新发布；撤回操作明确文章对象与公开影响，完成后确认目录、详情与 sitemap 状态。

首次访客：主站明确启用且已有真实发布内容的“站内资讯”链接 → 目录判断主题和发布日期 → 进入正文 → 核对来源/日期 → 返回目录。回访可直接打开稳定文章 URL，或保留目录分类/page 查询参数。

```text
后台列表（Payload 原生）
[内容导航]  资讯文章                         [新建]
            [搜索] [状态/分类过滤]
            标题链接 | 状态 | 分类 | 发布/更新日期
            分页

后台编辑（Payload 原生 + Lexical）
[返回列表]  文章标题       [保存草稿] [预览] [发布]
            标题 / 摘要 / 正文编辑器      状态/稳定 slug
            来源、日期语义               分类/封面
            私有参考资料                 版本历史

公开目录 /zixun/
[养老信源] [返回机构查询] [官方政策]
首页 / 站内资讯
站内资讯
[分类筛选，若真实分类已启用]
标题链接                 分类 · 发布时间
摘要（有值才显示）
------------------------------------------------
[上一页] 当前页 [下一页]

文章 /zixun/{slug}/
[同一公开导航]
首页 / 站内资讯 / 分类
分类
文章标题（完整换行）
摘要（可选）
发布时间 / 更新日期（按真实语义）
封面（有值才显示）
正文：真实 H2/H3、段落、列表、引用和已授权图片
来源：名称 / 类型 / 日期语义 / 原文链接
[返回资讯目录]
```

首屏判断：后台先辨认文章和公开状态；目录先辨认栏目范围和文章主题/发布时间；正文先确认标题、日期、来源，不加入营销 hero、四卡 KPI 或无来源的权威徽章。普通后台的主动作位置与标签沿用 Payload；发布权限由服务端执行。

## 两轮视觉判断

第一轮：公开页采用既有红白信源门户方向。色彩角色使用品牌红 `#CF1322`、交互深红 `#A80F1C`、正文 `#333333`、辅助文 `#707070`、边线 `#E5E2DF`、白底 `#FFFFFF`。标题和正文均用项目中文系统 sans fallback，标题靠字号/字重区分，日期使用等宽数字。目录是清晰的文章行，详情保持约 42–48rem 阅读列；留白用于分节和来源分界，无动画装饰。识别点为正文后的真实来源列表与清晰日期语义。

第二轮：该需求是已有站点增加内容渠道，独特新视觉会破坏跨页一致性，因此不为“可识别”另造字体、编号、渐变、品牌图案或编辑器外壳。来源列表仅在存在真实来源时呈现，不用装饰框冒充信任。后台默认 UI 的价值是熟悉任务布局与成熟控件，首版只设置中文字段/栏目名和必要说明，不做后台换肤。

## 编码前 manifest

| 项目 | 冻结基线 |
| --- | --- |
| 用户 / 频率 | owner/publisher 定期发文；editor 持续编辑；公众按需阅读。首版不提供公开账号注册 |
| 主任务 / 成功标准 | 管理者完成上传→编辑→保存→发布→公开阅读→更新/撤回；公众初始 HTML 读到已发布文章正文与来源，知道返回哪里 |
| Source of Truth | PostgreSQL 的 Payload 原生 drafts/versions；S3 私有文件；公开读取只映射已发布内容。组件不写死文章、来源或关联关系 |
| 路由 / 权限 | 独立应用 `basePath: /zixun`；公开 `/zixun/`、详情、sitemap、受授权媒体；CMS 域管理/预览鉴权，主站屏蔽管理/API；所有公开 canonical 指向主站 |
| 主站发现入口 | 现有 `/eldercare/` 保持静态；部署开关明确启用且至少有一篇真实公开稿后，增加普通 `<a href="/zixun/">站内资讯</a>`。不能用自动继承主站 basePath 的 Link，也不能展示空栏目/建设中链接 |
| 控件契约 | 导航、文章标题、分类筛选与分页为可抓取的真实 a；保存/发布/撤回是 button；原件上传与发布结果分别反馈；来源仅允许 http/https |
| 初始 / 空 / 错误 | 目录为空需诚实说明“暂无已发布资讯”并给返回入口，主站不挂入口；找不到/草稿/撤回为不可索引404；DB/存储失败保留真实错误与恢复路径，不能伪装空目录 |
| 管理状态 | 初始、编辑、保存中、已保存、校验错误、上传中/失败、无权限、预览、发布中/失败/成功、并发冲突、撤回确认/完成；已发布稿的新草稿不得替换公开旧稿 |
| 极值 fixture | 80字中文标题、无空格长英文、180字摘要、长来源名/URL；无封面、无摘要、未知来源日期；长正文/嵌套列表；图片窄屏；0/1/13+篇；未登录/越权；上传超限与伪装文件；同稿并发保存 |
| 视口 | 公开列表/详情 320/375/768/1024/1440px；管理端至少375/768/1440并覆盖小屏长表单；桌面真实200%浏览器缩放（不是CSS zoom） |
| 可访问性 | skip link、单一主 H1、正文标题层级、time/dateTime、来源语义；焦点清晰；Tab/Shift+Tab/Enter/Esc；中文输入法；长标题完整换行；无横向页面溢出；默认 AA 对比；不依赖 hover |
| 验证命令 | 独立 cms 的真实 package scripts 确立后运行 typecheck、行为/集成测试、production build/start；根项目只运行 typecheck/test验证导航影响，不调用含 data:build 的根 build；HTTP读取SSR、媒体及404、Nginx路由smoke；真实浏览器角色任务自测 |

## 验证状态与补证要求

2026-12-11 已使用 Playwright CLI 控制真实 Chrome，自测本机 `http://127.0.0.1:3100/zixun/`。数据库及对象存储均为本机隔离测试环境，文章、账号、PDF/DOCX/PNG 均为验收 fixture，不是正式资讯。未读取或输出开发环境密钥；账号值不写入本报告。没有真实用户参与；本记录是浏览器自测与截图 self-review。

**本机 CMS 核心运营流程与定向修复的浏览器抽样已通过**：上传→草稿→登录预览→发布→新草稿→再次发布→撤回已闭环；最新3100生产版本补证确认框名称/文章对象、更多菜单名称、焦点恢复、延迟503失败及重试、撤回后的匿名公开隔离和重新发布。封面关系/文件/缩略图已恢复，fresh匿名目录与详情console均0 errors/0 warnings。此结论限于下列实测范围，不等同于所有UI状态、真实用户或线上部署验收；历史3101 403与本机存储500仍保留为历史证据。

### 完整运营流程

测试文章 ID：`1d0d323a-65af-40ef-9acd-e12c2b85e777`；slug：`browser-ui-flow-20261211`。角色为 publisher，使用真实后台表单与原生 filechooser。

1. 上传 PDF、DOCX、PNG 均成功；新建资讯，填写标题、slug、摘要、Lexical 正文、分类、来源，关联私有参考文件和封面。
2. 点“保存草稿”后状态为草稿；实际打开登录预览，出现“草稿预览，仅登录后可见”，正文、来源和私有图片正常。独立无 cookie 浏览器 context 请求草稿公开页与匿名预览均为404。
3. 点“发布修改”后状态已发布；公开详情200、目录出现文章，第一版正文与图片可读。
4. 修改第二版正文并“保存草稿”：公开详情仍200且只包含第一版，登录预览实际显示第二版。随后再次发布，公开详情包含第二版。
5. “更多→取消发布→确认”后文章回到草稿；公开详情404，目录200且不含该 slug，sitemap200且不含该 slug。验收 fixture 最终保持撤回状态。

截图：`output/playwright/cms-draft-1440.png`、`cms-preview-1440.png`、`cms-edit-{375,768,1440}.png`。参考文件为本地测试资料；封面为浅绿测试图，不冒充业务照片。发布、草稿隔离和撤回结果由真实页面及独立匿名 context 核对，不仅依据 toast 文案。

### 公开阅读、URL 与恢复

公开阅读 fixture 为 `browser-review-942b7a97`，长中文标题、中英文正文、来源、日期与1200×600图片均正常。目录及该详情200；非法分类 `?category=invalid`、不存在的文章 URL 均404，通用文案“未找到该页面”适用于目录与文章；点击“返回资讯目录”能恢复。

实际点击“照护知识”后 URL 为 `?category=care`，相应分类具有 `aria-current="page"`；点击文章进入稳定 slug 详情，浏览器 Back 返回该分类，Forward 返回详情，刷新详情内容仍正常。点击“返回资讯目录”回全部资讯；直接输入分类 URL 与刷新均保留分类选择。当前仅1篇公开 fixture，真实13+篇、多页分页的浏览器流程未覆盖；分页链接语义与保留分类由 SSR 行为测试覆盖，不能称为多页浏览器验收通过。

来源名称、日期未知语义与正文真实显示；公开页面中没有私有参考文件下载链接。公开 header/footer 的 `/eldercare/` 返回链接目标已核对，但本机3100只运行独立 CMS；主站与反向代理跨应用往返由整合部署 smoke 验证，本子任务未将目标链接存在等同于该流程通过。

### 响应式与真实浏览器缩放

目录及详情逐一设置下列视口，document/body 宽度均等于 viewport，单一主 H1，长标题完整换行，图片无页面溢出。

| 视口宽度 | 目录 document/body | 详情 document/body | 截图 |
| --- | --- | --- | --- |
| 320 | 320/320 | 320/320 | `news-directory-320.png` / `news-story-320.png` |
| 375 | 375/375 | 375/375 | `news-directory-375.png` / `news-story-375.png` |
| 768 | 768/768 | 768/768 | `news-directory-768.png` / `news-story-768.png` |
| 1024 | 1024/1024 | 1024/1024 | `news-directory-1024.png` / `news-story-1024.png` |
| 1440 | 1440/1440 | 1440/1440 | `news-directory-1440.png` / `news-story-1440.png` |

截图均位于 `output/playwright/`。开发模式 Next 浮标在320px详情遮挡过一处正文；已补生产模式 `production-news-directory-{320,375,768,1024,1440}.png` 与 `production-news-story-{320,375,768,1024,1440}.png`。320px生产截图复核未出现开发浮标，长标题完整换行，分类自然折行，正文与来源、返回出口均可见；不把开发工具影响认定为生产缺陷。

后台375px初测 document/body 为383，账号入口右缘382.95，证实为 header flex 宽度未扣除账号按钮。最小局部修复 `.app-header__step-nav-wrapper { min-width:0; flex:1 1 0 }` 后刷新复验：inner/document/body 均375，账号入口右缘359；未使用隐藏页面溢出的方式。768与1440原本无页面横向溢出。修复截图 `cms-edit-375-after-header-fix.png`、底部 `cms-edit-375-bottom.png`。

375×812后台长表单约1901px（2.34屏）。首屏标题、保存与发布动作可见；滚动到来源、私有附件、关联ID及首次发布时间，字段和操作可达，保存/发布在顶部 sticky 保持可见。来源和附件位于约第2屏至底部，运营需要纵向滚动；保留框架任务顺序与熟悉布局，不另造窄屏多步表单。标题H1使用后台原生ellipsis，完整值在标题输入框可编辑；私有附件chip截断，媒体编辑入口可用，此为保留的原生显示限制。

另用专用 headed Chrome persistent profile，在 `chrome://settings/appearance` 的“网页缩放”combobox实际选择200%。固定 Playwright viewport1440×1000，缩放前 inner1440×1000/DPR≈1，缩放后 inner720×500/DPR≈2，CSS zoom仍为1，证明为浏览器原生缩放。目录、详情、后台编辑 document/body 宽712，无页面横向溢出；后台“发布修改”首屏可见。截图 `chrome-native-zoom200-setting.png`、`news-{directory,story}-native-zoom200.png`、`cms-edit-native-zoom200.png`。该设置仅影响专用 profile，不修改用户真实浏览器偏好。

### 键盘与原生控件问题

公开页实际 Tab 聚焦“跳到正文”，3px深红焦点轮廓清晰；Enter 后 URL 带 `#main-content` 且 `document.activeElement` 为 `MAIN#main-content`。Shift+Tab可返回主导航最后一个链接，再Tab进入面包屑首页，无键盘陷阱。截图 `news-skip-link-focus.png`、`news-main-focus.png`。

原生撤回确认框开发初测：初始焦点“取消”，Tab→“确认”→“取消”循环，Esc能关闭。初测Esc关闭后焦点落BODY，没有恢复触发控件；更多动作按钮无accessible name；确认框name为内部ID，文案只有“您即将取消发布这个文档。您确定吗？”，未明确文章标题及公开影响。均已报主Agent，未修改 `node_modules`。生产模式定向复验结果见下表，不能将历史失败一并推定修复。

开发会话在多次截图和热更新后出现一次 hydration attribute mismatch，仅显示输入框额外 `style="caret-color:transparent"`；该属性与Playwright截图隐藏光标有关，尚不能判为产品问题或忽略。新的生产浏览器会话未复现该 hydration 日志。先前Gravatar外网请求超时由主Agent安排本地默认头像。3101生产后台曾有下述真实403；后续3100同源新会话的封面恢复与console结果单独记录，不覆盖历史失败证据。

### 生产模式定向复验（23:45–23:54）

本轮为本机 standalone `http://127.0.0.1:3101`。使用两个独立 Playwright CLI session：后台已认证会话 `cms-prod-ui-20261211` 与未加载任何认证状态的公开会话 `cms-prod-public-20261211`。仅打开并取消撤回确认框，未确认撤回、保存或发布。测试文章为已发布的 `browser-review-942b7a97`，ID `6d0d9608-40e6-4728-a8d6-31c24f2de248`。

| 检查 | 实际证据与结果 |
| --- | --- |
| 撤回触发控件 | 快照为 `button "撤回发布"`，DOM `#action-unpublish`，名称通过 |
| 初始焦点与关闭恢复 | 两次打开均默认聚焦“取消”；Escape关闭与点击“取消”关闭后，`document.activeElement` 均回到 `#action-unpublish`，通过 |
| 确认框语义 | 仍为 `dialog "confirm-un-publish-6d0d9608-40e6-4728-a8d6-31c24f2de248"`，未采用可见“确认撤回发布”标题作为name，未通过 |
| 破坏性操作说明 | 已说明撤回后目录/详情不再显示、正文与版本保留、可重新编辑发布；仍未显示具体文章标题，未通过对象辨认门槛 |
| 更多菜单 | 编辑页顶部相邻原生更多按钮仍在快照中呈现无名称 `button`，未通过 |
| 后台封面读取 | 进入已发布文章即出现 `POST /zixun/api/media/` 403；请求为该封面ID的 `depth=0&draft=true&limit=1&where[and][0][id][in][0]=8d19ff3e-22c6-4a75-9950-ec535fe5a8ed` 查询，响应 `{"errors":[{"message":"您无权执行此操作。"}]}`。封面字段显示“无标题 - ID: …”且无缩略图，文章其他字段可加载；已交主Agent排查。未输出认证header或token |
| 匿名公开目录 | 新会话初始导航 `/zixun/` 为200；CSS/JS均200；console仅1条根路径 `/favicon.ico` 404；没有hydration或运行时异常日志。根favicon未出现在CLI静态请求列表中，错误证据来自console |
| 匿名公开详情 | 通过目录文章链接进入稳定slug，详情200；CSS/JS与 `/zixun/media/{id}/` 均200，fresh navigation console 0 errors/0 warnings；图片 `complete=true`、natural尺寸1200×600。1280px下document/body均1280，无页面横向溢出 |
| 截图自评 | `production-cms-unpublish-dialog.png` 可见取消焦点轮廓与公开影响文案，亦证实缺少文章标题。已复核320px生产目录/详情截图：无开发浮标遮挡，阅读顺序、完整标题、图片与来源分界符合既有红白站点方向 |

本轮结束后已通知主Agent可切换仓库声明支持的Node运行时并重启3101；运行时切换、实现修复及后续定向复验另记，不把上述进程的结果冒充后续版本验证。CLI误用 `network` 子命令后按帮助改为 `requests --static`；一次只读DOM eval因Windows引号传递失败，修正无字符串参数后成功，二者均不是产品运行错误。

### 3100同源运行时与封面恢复复验（2026-12-12，约00:02）

主Agent将standalone生产服务切回 `http://127.0.0.1:3100`，与 `CMS_SERVER_URL` 同源，使用项目声明支持的Node `24.22.3`。使用全新Playwright session `cms-prod3100-review` 实际重新登录并打开同一篇已发布文章；本轮仅查看，未保存、发布或撤回文章。

| 检查 | 实际证据与结果 |
| --- | --- |
| 封面关系查询 | `POST /zixun/api/media/` 返回200；之前3101会话的403未再出现 |
| 封面文件 | `/zixun/api/media/file/deed74fa-eeac-49e3-80e3-b9df02e6d10e.png` 请求先308规范化，随后200 |
| 图片与可见结果 | 唯一封面图 `complete=true`，natural尺寸1200×600；字段显示浅绿色缩略图、文件名、10KB、1200×600与image/png。完整页面截图 `output/playwright/production3100-cms-cover-restored.png` 已人工复核，缩略图实际可见 |
| 新导航日志 | fresh navigation console为0 errors / 0 warnings，未出现hydration或运行时错误 |

切回3100后的首次文件读取曾500；主Agent定位到本机隔离对象存储退出、连接19000被拒绝，并恢复存储进程。上述200与可见缩略图来自存储恢复后的全新登录会话，不能推导为已经验证生产部署的存储故障恢复机制。确认框、更多按钮与favicon的后续修复证据见下一节，不覆盖本轮历史结果。

### 最终3100生产版本：撤回、失败恢复与匿名隔离（2026-12-12）

同一长标题fixture `browser-review-942b7a97`（文章ID `6d0d9608-40e6-4728-a8d6-31c24f2de248`，独占封面ID `8d19ff3e-22c6-4a75-9950-ec535fe5a8ed`）完成以下定向复验。没有扩展正式内容或线上发布范围。

| 检查 | 实际证据与结果 |
| --- | --- |
| 撤回确认对象与语义 | 原生dialog的accessible name为“撤回资讯”；可见H2、完整文章标题及目录/详情撤回影响说明正确；顶部菜单按钮名称为“更多操作” |
| 初始焦点与背景隔离 | 初始焦点“取消”；Tab经过“确认撤回”及浏览器viewport后回到取消；背景textbox的trial click超时，modal背景不可交互。Escape取消后焦点回“撤回发布” |
| 撤回完成反馈 | 正常确认撤回成功，`role=status`反馈获得焦点，30秒后仍保持；文案为“资讯已撤回，公开页面不再展示；草稿和历史版本已保留。” |
| 撤回后的匿名结果 | 详情404；目录200且不含slug；sitemap200且不含slug；独占媒体404。404详情的Next路由数据仍含slug，不代表文章正文泄漏，未将hasSlug作为详情泄漏判据 |
| 延迟503 pending | 仅测试浏览器拦截真实PATCH URL `/zixun/api/news/{id}/?depth=0&fallback-locale=null&unpublishAllLocales=true`，延迟3500ms返回JSON503。pending时`aria-busy=true`、取消/确认disabled、“正在撤回，请等待…”可见，Escape不关闭 |
| 失败与真实重试 | 503后dialog保留、`aria-busy=false`、按钮恢复，真实错误附“可以重试，或取消后处理。”；无成功notice。注入期间匿名详情/目录/sitemap/媒体仍200。移除route后点“确认撤回”真实重试成功，再次发布恢复四项200 |
| 375×812确认框 | inner/document宽375；dialog x15、width345、y289.86、height232.28，两按钮完整可达；取消后焦点恢复、notice清除 |
| 全新匿名会话 | `cms-fresh-public-final`的详情/封面/CSS/JS均200，封面complete且natural1200×600；目录/详情favicon为`data:,`，不再请求根favicon；两页console均0 errors/0 warnings |
| 截图self-review | 已实际查看 `production3100-unpublish-dialog-375.png`、`production3100-delayed-503.png`、`production3100-withdrawn-focus.png`；文章对象、错误恢复、完成反馈可辨认，按钮未裁切 |

辅助脚本为 `output/playwright/withdraw-delayed-503.cjs`、`withdraw-public-check.cjs`、`native-dialog-check.cjs`。首次503匹配pattern漏掉API路径的斜杠，未命中而实际撤回；已立即重新发布恢复，修正为`**/zixun/api/news/{id}**`后完成上表验证。这是测试工具修正，不作为产品故障。所有注入route均已移除；长标题fixture最终为已发布，匿名详情、目录、sitemap、独占媒体均200。主Agent随后完成测试密码轮换与全部session撤销，本子任务不再使用旧认证session。

### 全国机构页原生200%补充抽样（2026-12-12）

仅使用主Agent提供的既有静态产物 `http://127.0.0.1:3011/eldercare/quanguo/pingtai/`，未执行根build/data命令。专用Chrome profile沿用原生网页缩放200%；截图设置证据 `output/playwright/query-chrome-native-zoom200-setting.png`。Playwright viewport1440×1000，对应inner720×500、DPR≈2、CSS zoom=1、document宽712，无横向溢出。此为全国机构单页抽样，不能推断其他12个查询入口均完成200%任务验证。

| 行为 | 实际结果 |
| --- | --- |
| 名称查询 | 填“养老”并点“查询机构”，URL q=养老，匹配14,141条、第1/1415页 |
| 省份组合条件 | **P2既有缺陷，未通过**：从明确初始URL `?q=养老`，点击前q=养老、province/city均空；role=button/name=北京市/exact，DOM为`<button type="button" class="directory-filter-choice">北京市</button>`、无href。捕获的click event.target确为同一北京市按钮；点击后URL丢q并带入city=北京市经济技术开发区，匹配1条。focus+Enter同样复现，排除200%坐标误点。主Agent核对git diff确认清q/默认首城市均为修改前既有行为，本轮性能计划保留筛选/URL语义，登记待修，不临时改产品规则 |
| 清除与分页 | “清除条件”链接→`/#directory-results`，q清空、31,582条第1/3159页；“下一页”链接→`?page=2`、第2/3159页 |
| 浏览器返回/前进 | Back恢复无筛选的第1/3159页；Forward恢复`?page=2`与第2/3159页，URL和状态同步 |
| 日志与范围 | 本轮console为0 errors/0 warnings；200%布局/清除/分页/历史导航抽样通过，省市组合语义失败，不能写查询完整UI通过 |

该抽样没有修改查询源码。Playwright在本profile原生200%下的viewport截图输出空白，fullPage输出 `query-national-native-zoom200-page2.png` 只捕获左侧内容，已亲眼复核，不作为完整视觉通过证据；DOM几何与实际role/键盘/URL状态验证有效。查询原生200%的截图视觉复核因此仍有工具证据缺口，不能以DOM几何或空白截图代替完整可见布局验收。本轮按主Agent收尾要求停止扩测。

### 证据限制

未覆盖真实中文输入法候选/组合输入、触屏设备、屏幕阅读器、操作系统高对比、真实用户任务、全部上传错误态、浏览器断网恢复及并发编辑。本机API/权限/文件/并发集成测试由主Agent统一运行并记录，不冒称本UI子任务已用浏览器覆盖。公开品牌色与主要文字在白底符合既定AA方向，但没有对全部Payload状态做自动化对比度扫描。异常DB/对象存储真实故障恢复也未由本浏览器会话注入。

## 未来知识库兼容性

文章/来源/列表职责与已有内容契约一致；保持稳定 ID、日期语义、地区和明确关联字段；正文由 SSR 输出；文章增量发布不触发目录全站构建；不向公众暴露后台字段、私有附件路径或未可用功能。官方政策快照与站内编辑资讯保持清楚来源边界。当前没有预造知识库聚合存储；未来统一检索可通过模块适配器接入。

## 实施与阶段验证证据

- 公开路由位于 `cms/src/app/(public)/`：目录、slug 详情、404/错误恢复、授权媒体流、动态 sitemap；正文由服务端组件输出。公开请求无跨请求缓存，React `cache` 仅去重同一详情请求的 metadata/page 读取。
- 展示组件位于 `cms/src/components/news/`：分类/分页链接、来源与日期、Lexical 白名单节点渲染、中文日期、正式主站索引规则与共享样式；预览复用同一正文组件但使用私有预览图片路径。首版全部角色不能删除或原位替换上传文件，换文件须新上传改引用。
- `cms/tests/news-ui.test.ts` 当前共7项：安全SSR、可抓取分类/分页及完整长标题、诚实空态、目录/文章通用404、来源/未知日期、CMS与主站索引隔离、预览图片与无虚假发布时间。新增预览/来源标签断言先出现1项失败；修正标签后阶段6/6，补通用404后阶段7/7通过。
- 阶段测试命令：`output/tools/cms-node/node_modules/node/bin/node.exe cms/node_modules/tsx/dist/cli.mjs --test cms/tests/news-ui.test.ts`；CMS完整typecheck命令 `output/tools/cms-node/node_modules/node/bin/node.exe cms/node_modules/typescript/bin/tsc --noEmit -p cms/tsconfig.json` 阶段退出0。最终统一测试、生产构建和真实依赖报告由整合阶段记录，本子任务遵守“不重复主Agent测试/构建”。
- 定向 `git diff --check` 无错误；本记录不把纯 SSR 测试当作浏览器或真实用户验证。
