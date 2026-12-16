# 内容页改版实施记录

日期：2026-12-16

## 范围

按 `docs/superpowers/plans/2026-12-16-nonhome-preview-implementation.md` 完成政策目录、指南、方法页、纠错页、机构对比页和文章选题目录的样式与少量可访问性接线。未改 `public/data/`、内容生成器、爬虫、数据模型和依赖。

## 实施

- `app/content-pages.css` 使用 `public-pages.css` 定义的品牌与布局 tokens 统一内容页样式，覆盖政策列表/详情、资讯、指南、方法、纠错、机构对比和选题库。保留已有正文、二级标题、来源日期、原文链接、表格内容和业务字段。
- 为纠错表单补齐字段布局、hover、focus-visible、invalid、disabled、错误和真实提交结果状态。接口未配置时仍按组件现有行为禁用提交。
- 为机构对比补齐横向表格、粘性表头、键盘焦点、移除/清空控件和移动端滚动提示样式。
- 为选题目录和 Suspense fallback 统一分类导航、搜索和分隔线列表样式。fallback 当前分类增加 `aria-current="page"`。
- 将政策对比表回归测试的 CSS 读取位置从旧 `globals.css` 改为 `content-pages.css`，原有粘性表头断言保持不变。
- 将指南与纠错页的 `.portal-breadcrumb` 规则限定在对应根容器，避免覆盖 `SourcePortalShell` 的共享面包屑。
- 按 `fixing-accessibility` 专项复核，将搜索、纠错、对比和选题控件的 6 处半透明焦点改为共享深红 token 的不透明轮廓。

## 验证

- 运行政策目录、政策详情、选题库、纠错表单及 UI、指南 UI、机构详情/对比和对比数据测试，共 35 项通过。
- 对本子任务修改的 `components/TopicBankFallback.tsx` 与 `tests/round3-detail-compare-ui.test.ts` 运行 `git diff --check`，通过。
- 检查 `app/content-pages.css`，未发现裸十六进制颜色。
- 全仓 `git diff --check` 当前会报告其他并行改动中 TSX 文件的 CRLF 行尾告警，未修改其他代理的文件。

## 尚未验证

- 未在真实浏览器逐页检查视觉、各断点、200% 缩放和键盘操作；由主代理在集成共享样式与其他页面后完成整体验收。
- `tests/frontend-a11y-fixes.test.ts` 仍断言旧 `globals.css` 中橙色面包屑及旧焦点规则。共享样式迁移后需由集成负责人更新到新 tokens/样式文件并保留对应断言。
