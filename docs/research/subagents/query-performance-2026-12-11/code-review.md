# 目录查询性能优化独立审查

- 日期：2026-12-11
- 审查者：独立子 Agent `query_performance_review`
- 方式：只读代码审查与定向测试；未修改前端源码。
- 结论：在已审查范围内，未发现需要阻塞交付的重要问题。

## 复核范围

1. `DirectoryNavigation` 与 `directory-navigation`：仅接管同源、同路径查询导航；保留修饰键、新窗口、下载、跨路径、跨域及纯锚点行为；GET 表单使用实际提交按钮的 action/method/target 和 successful controls。
2. 13 个目录组件的接入：检查结果定位、输入草稿与 URL/history 同步，以及跨地区加载状态。未发现明确的筛选输入或返回/前进状态回归。
3. `mca-catalog-client`：以 `manifest.snapshotId` 为版本依据；同快照合并并复用 Promise；只保留最近快照；请求或校验失败后清除对应缓存并允许重试；未引入旧快照回退。
4. MCA 目录加载与筛选：核对快照失配、重试、错误反馈、结果锚点，以及高级条件在分页前生效；结果顺序、完整范围选项及无效参数提示保持原语义。
5. `mca-preview-ui`：核对省、市、类型的一次遍历聚合及按 records 数组缓存；未发现空值、排序或选项语义变化。
6. 企业及文章搜索：核对空关键词处理、名称归一化及 Unicode 行为；未发现明确的匹配语义变化。

## 定向测试证据

在项目根目录执行：

```powershell
rtk npx tsx --test tests/directory-navigation.test.ts tests/mca-catalog-client.test.ts tests/mca-preview-ui.test.ts tests/mca-public-directory-filters.test.ts tests/directory-search-performance.test.ts
```

实际结果：退出码 `0`，**24 项通过、0 项失败、0 项跳过**，测试运行器总耗时约 `636.47ms`。

本次输出中，大量不同城市的冷查询测试耗时约 `70.52ms`，大型主体搜索测试约 `67.35ms`，文章搜索测试约 `20.45ms`。这些是本地单次测试证据，不代表真实浏览器端到端耗时或生产环境性能承诺。

## 验证限制

- 本审查未亲自执行真实浏览器流程、键盘/焦点或视觉验证。
- 本审查未执行全量测试、typecheck、完整构建或数据生成，也未启动采集进程。
- 单元测试未证明 Next.js 原生 History API 在实际页面中的集成表现；最终验收仍需引用主 Agent 的浏览器及工程检查证据。
- “无阻塞问题”仅针对上述代码与定向测试范围，不表示完整 UI 验收已经完成。

## 未来知识库兼容性

本次优化继续消费现有公开 DTO 和 `manifest.snapshotId`，未修改数据 schema、后端/API、稳定引用、初始 HTML 或上传审核关联链路。快照切换会重新请求并校验索引，不将旧快照作为失败回退。缓存与导航改动未增加未来知识库的数据契约迁移要求。

## 最终变更范围审计

2026-12-11 再次只读检查 `rtk git status --short`、`git diff --name-status`、`git diff --cached --name-status` 和 `git ls-files --others --exclude-standard`：当前为 19 个已跟踪文件修改、14 个新增文件，无已暂存变更。范围仅含本轮目录组件、客户端导航/缓存、筛选搜索计算、相关测试及计划/研究证据；未见采集器、原始或公开数据、数据生成器、后端/API、依赖或运行配置文件变更，未将构建输出纳入 Git 变更。

新增文件检查包括文本读取、常见凭据/私钥/会话标记扫描及基线 PNG 目视复核。JSON 为本地性能指标；两份 YAML 为公开目录页面的 DOM/无障碍树快照；PNG 仅显示公开目录页面，未带浏览器账户、其他标签页或桌面内容。未发现意外凭据、会话资料或不应纳入的生成物。浏览器记录中的本机临时文件路径用于定位证据，不是生产配置。

本轮范围审计未发现新增阻塞风险；没有重跑全量测试或构建，也没有修改源码。完整构建和最终浏览器验收结果仍由主 Agent 的对应记录负责。
