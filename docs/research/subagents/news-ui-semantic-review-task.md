# 公开资讯 UI 只读审查委派

日期：2026-12-11。

## 范围与限制

- 只读审查 `cms/src/app/(public)/**`、`cms/src/components/news/**`、`cms/tests/news-ui.test.ts`。
- 不改源码、不启动/停止服务、不运行根 build、不读 `data/private/`。
- 仅新增结果文档 `docs/research/subagents/news-ui-semantic-review.md`。

## 审查目标

核对目录、详情、404、错误恢复、category/page 校验、skip link 与键盘焦点的真实缺陷。给文件行号、触发条件、影响和最小修复建议；没有缺陷也说明核查范围与限制。

父 Agent 正在做真实浏览器自测，本次独立审查源码，不重复浏览器操作。重要结果写入文档，避免仅在协作消息里传递。
