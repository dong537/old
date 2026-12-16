# 非首页机构目录实施记录

日期 2026-12-16。实施子代理 `/root/implement_directories`，模型 GPT-6。依据 `docs/superpowers/plans/2026-12-16-nonhome-preview-implementation.md`，本记录只覆盖机构及服务目录，集成和发布由主代理负责。

## 改动

- 全国养老线索、线索省级静态页、全国工商登记、全国官方来源、广东官方来源与登记主体、广州机构与上门服务、可信主体目录采用顶部条件、下方结果的连续布局。
- 统一使用 `directory-flow`、`directory-filter-panel`、`data-directory-results`、`directory-result-card` 和 `directory-pager`，供主代理的共享样式呈现分隔线列表。真实结果才添加结果样式，空态和来源范围继续保留其语义。
- 全国工商目录清除原两列工作区类名。全国平台和上门服务页面以语义页面标题替换装饰 hero。可信主体列表去除普通用户可见的内部行号。
- 机构及服务目录统一每页 10 条。搜索切片、总页数、越界归一化、线索省级静态路由和广州 Suspense fallback 同步。全国上门服务由 12 条同步为 10 条。政策、选题等内容目录和 MCA 数据分片尺寸继续使用其独立契约。
- URL、GET 表单、DirectoryNavigation、真实来源、日期、原文入口、名称加地区聚合、冲突并列与地址保护逻辑均沿用既有实现。本轮没有修改数据文件、生成器、爬虫、后台或依赖。

## 验证

运行时使用 `C:\Program Files\nodejs\node.exe` 与仓库已有 tsx。`rtk` 的未安装 hook 提示没有影响退出码，本轮没有安装 hook。

1. 核心目录回归 57 项全部通过，0 失败。

   `rtk proxy 'C:\Program Files\nodejs\node.exe' node_modules/tsx/dist/cli.mjs --test tests/institution-reference-layout.test.ts tests/institution-reference-static.test.ts tests/qcc-national-layout.test.ts tests/qcc-national-search.test.ts tests/national-directory-redesign.test.ts tests/service-search.test.ts tests/qcc-search.test.ts tests/search.test.ts tests/province-search.test.ts tests/directory-search-performance.test.ts`

2. 第二批回归初次运行 55 项中 53 项通过，2 项失败来自旧视觉断言，分别要求 `directory-hero` 和连写的缺失字段文本。断言同步为页面标题与 `dt/dd` 后，上门服务页面用例通过，全国官方来源用例暴露的旧联系电话标点断言也已同步并通过。新增的上门服务 21 条 fixture 验证结果为 10/10/1，越界页码归最后页。

   初次批次为 `tests/institution-reference-search.test.ts`、`tests/institution-reference-aggregation.test.ts`、`tests/national-official-search.test.ts`、`tests/national-official-presentation.test.ts`、`tests/national-home-services.test.ts` 和 `tests/directory-navigation.test.ts`。真实企石医院、名称加地区聚合、地址保护、跨 chunk 读取、旧链接和 GET 导航契约均通过。

   修正后分别执行 `--test-name-pattern='home service page exposes|official source pages expose'` 与 `--test-name-pattern='home service filtering retains|official source pages expose'`。最终三个相关用例均已有通过结果，未将分次验证描述为单次全绿批次。

3. `rtk proxy 'C:\Program Files\nodejs\node.exe' node_modules/typescript/bin/tsc --noEmit` 退出码 0，无类型错误。该检查运行时间较长，最终正常完成，没有终止进程。

4. 目录负责文件的 `rtk git diff --check -- <明确文件列表>` 退出码 0。

## 集成验收与限制

本子任务没有独立浏览器验收，主代理负责各目录在真实浏览器中的筛选、分页、详情返回、Back/Forward、刷新、键盘、窄屏与 200% 缩放检查，也负责全量测试、正式构建和 CD 发布。截图与自测结果以主代理验收记录为准，不能只据本记录声称 UI 验收完成。

未来知识库兼容性通过保留稳定机构 ID、关系、来源日期、内容模型和初始 HTML 入口保持。本轮没有新增知识库上传、审核、自动关联或自动生成页面。机构详情的数据关联仍由既有 loader 和聚合规则负责。

本子任务没有创建提交，所有改动交由主代理统一审查、提交和发布。
