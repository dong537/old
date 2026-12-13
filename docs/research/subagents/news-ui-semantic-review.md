# 公开资讯 UI 语义审查

日期：2026-12-11

## 范围与验证方式

只读检查了 `cms/src/app/(public)/**`、`cms/src/components/news/**`、`cms/src/features/news/projection.ts`、`cms/src/features/news/public.ts` 和 `cms/tests/news-ui.test.ts`。按委派要求未改产品源码、未启动服务、未运行构建或浏览器检查；共享工作区中的 UI 测试有其他改动，本报告没有重新运行。

## 发现

### P1：深页请求在 404 前执行昂贵的分页查询

`cms/src/app/(public)/page.tsx:28-29` 先调用 `listNews(query)`，再根据 `result.totalPages` 判断页码是否越界。`parseDirectoryQuery` 在 `cms/src/features/news/projection.ts:29` 允许页码达到 100000，因此对远超实际页数的请求，仍会先触发 Payload 分页查询；深 offset/count 查询可能拖慢或放大数据库负载。

建议由查询层以可证明的高效方式处理越界页，或将接受的页码范围收窄到产品实际需要；不要仅依赖查询后判断。验证应覆盖边界页、越界页，并确认越界请求不产生高成本深分页查询。

### P2：通用 404 文案与目录参数错误不匹配

`cms/src/app/(public)/not-found.tsx:3-4` 把所有未找到状态写成“未找到这篇资讯”，并称文章可能尚未发布或已撤回。该页面也处理非法分类、非法页码及越界页，这些情况下并没有一篇文章可供查找。当前 `cms/tests/news-ui.test.ts:51-56` 已新增覆盖这两类错误的通用文案断言，但该断言与组件现状不符，预期会失败。

建议将通用 404 标题和说明改为兼容目录、文章两类入口的表述，并保留返回目录链接；分别以非法目录参数和不存在文章验证文案。

## 已核查且没有发现问题的行为

- `cms/src/app/(public)/layout.tsx:24,31` 提供 skip link 和 `tabIndex={-1}` 的 main 目标，fragment 导航后可将焦点落到正文区域。
- `cms/src/components/news/NewsDirectory.tsx:21-24,36-40` 分类和分页使用原生链接；当前分类通过 `aria-current="page"` 标示，分页保留分类查询参数，并使用 `rel="prev/next"`。
- `cms/src/app/(public)/page.tsx:12` 对非法/重复的 page 与 category 参数走 404；`cms/src/app/(public)/[slug]/page.tsx:16,27` 未发布或不存在的文章走未找到状态。
- `cms/src/app/(public)/error.tsx:3-8` 保留重试和返回目录入口；资讯读取异常没有被静默转换为空目录。
- `cms/src/components/news/NewsDirectory.tsx` 和 `cms/tests/news-ui.test.ts` 覆盖目录链接、分类、分页、长标题和空态。静态渲染测试不能替代真实浏览器中的键盘焦点、窄屏溢出和错误恢复验证。

## 尚未验证

本审查没有独立运行测试，也没有真实浏览器验证 skip-link 焦点、键盘顺序、移动视口或运行时错误。父 Agent 的浏览器验证不属于本子任务范围。
