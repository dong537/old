# 机构文章页 UI manifest（2026-11-23）

- 用户与主任务：家属从机构档案进入文章，快速看清资料结论、时点和可核验来源，再返回机构档案；回访时通过同一稳定 URL 阅读。
- 同类证据：2026-11-23 读取养老信息网机构相关文章页 /shtml/20250408/1744071695252035.html，可见面包屑、标题与发布信息、正文、相关入口及侧栏。浏览器宿主不可用，未取得该页的视觉截图；只把已观察结构作为布局参考，不声称像素复刻。
- 首屏判断：文章标题、摘要、整理者、发布日期、资料观察时点和机构档案出口应同时可辨；资料时点不能冒充机构当前状态。
- 真实内容：content/institution-articles/*.json 经 lib/institution-articles.ts 校验后提供标题、作者标签、日期、章节、逐段来源及同机构其他文章；mcaCatalogLoader 提供机构名称和地区。无可公开图片 URL 时不制造封面。
- 路由与权限：保留 /quanguo/pingtai/[id]/wenzhang/[slug]/ 静态预生成、sitePath() 前缀以及公开可读；草稿不生成页面，无站内投稿或预约权限。
- 控件：面包屑和机构档案是链接；章节目录是页内锚点；来源脚注定位文末外部原文链接；无同机构其他文章时不显示空卡片。
- 状态与极值：长中文标题、长 URL、无图、仅一篇文章、多篇文章、不同发布日期/更新日、正文多来源、窄屏及 200% 缩放；未知价格和状态不以零或在营文案代替。
- 视口与验证：320、375、768、1024、1440px；tsx --test tests/institution-article-ui.test.ts、npm run typecheck:directory、正式构建和真实浏览器首屏/返回/页内跳转检查。当前仓库公开产物扫描有独立失败，须由主任务排查，不以此文章视觉修改规避扫描。

设计选择：保留目标站“文章正文 + 右侧机构/相关入口”的任务布局，改用本站真实来源与机构数据。目标站的登录联系方式、长者登记、图片和原文内容不复制到本站。

验证记录（2026-11-23）：文章路由独立 SSR 渲染成功，页面约 10.7 KB，包含机构侧栏、章节目录和档案返回链接；本地开发服务 `/eldercare/quanguo/pingtai/BA7E6A754BB0A66AE053E897A6C0B507/wenzhang/longtan-zhaoru-bed-fee-source-guide/` 返回 HTTP 200；`tsx --test tests/institution-article-ui.test.ts` 4/4 通过，`npm run typecheck:directory` 通过。计算机浏览器宿主返回 `The browser access host is unavailable`，因此本轮尚未获得截图、键盘和视口实测。
