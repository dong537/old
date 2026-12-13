# 目录查询导航最终审查

- 日期：2026-12-11
- 范围：查询性能改动中的 `DirectoryNavigation` 结果定位、锚点及浏览器历史行为；只读审查，未修改源码。
- 结论：本次补充检查未发现阻塞问题。现有证据支持已测入口的客户端查询与历史恢复；不代表 13 个接入目录都完成浏览器验收。

## 结果定位与锚点

- `DirectoryNavigation` 在更新同路径查询参数后定位 `[data-directory-results]`、`.directory-results`、`[id$="-results"]` 或状态区。检查到文章目录、机构来源目录、MCA 预览、全国登记主体和可信工商主体使用 `.directory-results`；上门服务目录使用 `home-service-results`；其他目录通过显式结果属性或状态区定位。
- 民政部平台目录使用独立 `#directory-results` 锚点及 `McaPublicDirectoryView` 的焦点/滚动 effect。其筛选、条件移除和清除链接会把锚点留在地址中；`DirectoryNavigation` 遇到 hash 时跳过通用焦点处理，由 MCA 组件处理结果定位。
- `directoryLinkHref` 对仅切换锚点且查询不变的同路径链接不接管，保留原生锚点行为；筛选结果变化时才进入客户端导航。单元测试覆盖带 hash 的查询、跨路径链接及纯锚点。

## 浏览器原生导航补查

再次只读核对 `components/DirectoryNavigation.tsx`、`lib/directory-navigation.ts` 与对应测试：Ctrl/Meta/Shift/Alt、非左键、download、非 `_self` target（含 `<base target>`）和已阻止事件均保留原生行为；跨源、跨路径及 basePath 路径由浏览器处理。同路径且查询不变的非空 hash 保留原生锚点，查询变更带 hash 时保留目标值。GET form 保留成功控件、实际 submitter 及其 action/method/target，image submitter 保留原生提交。未发现当前接入入口的阻塞问题。

存在一个未使用的边界：空 fragment `href="#"` 被 URL 标准化为空 hash 后会进入结果定位，不能保证原生回到页首。精确检查当前接入目录未发现该写法；本次不扩大源码范围，仅记录后续新增链接时需避免或补齐。

## 浏览器历史证据

复核主 Agent 的稳定静态预览记录：MCA、上海登记主体、重庆官方来源均验证查询/分页后的 Back/Forward、URL、页码和首条记录恢复；上海与重庆还验证不同关键词之间的输入值同步。Enter 后结果区定位已在 MCA 与上海/重庆样本检查。

已有定向测试 24 项通过，涵盖链接接管边界、GET successful controls 和查询语义。本次没有重跑测试或启动服务，以免干扰并行 CMS 工作。

收到最终复核请求后再次亲自读取了目录接入和搜索计算的最新 `git diff`：目录差异集中在导航包装、结果标记和必要的关键词 form key；MCA 高级筛选现在把地区/类型约束传入同一筛选器，并通过 `acceptRecord` 在分页前应用服务/月费条件；聚合结果按 records 数组缓存、单次遍历地区/类型；企业与文章仅在关键词非空时构建小写检索字段。结合先前定向测试，未发现筛选约束、分页顺序、空关键词或匹配语义回归。根目录全量测试/typecheck 的最新通过结果由主 Agent 执行，本审查不将其列为亲自运行的证据。

## 省市切换查询条件补查（2026-12-12）

- **既有 P2／待修复，本轮未修改。** `components/McaPublicDirectoryView.tsx:44–60` 的省市选择分别重新构造仅含省、市的 `URLSearchParams`，因此已有 `q`、`budget`、`service` 不会带入目标 URL，`type` 也会清空；`:81–82` 的地区按钮直接调用这两个处理函数。用户先按名称查询再切换省市，会丢失已有名称条件。此结论为源码事实；200% zoom 抽样中的具体点击命中过程未由本审查亲自复现，不把缩放当作成因。
- 已对照 `git show HEAD:components/McaPublicDirectoryView.tsx`：`chooseProvince`、`chooseCity` 的条件构造与当前代码一致；本轮只把该入口的整页跳转改为 `navigateDirectory`。`components/DirectoryNavigation.tsx:9–17` 原样使用调用方提供的 query，不负责合并或清除条件。因此这是修改前既有语义，不是本轮查询性能改动引入的回归；性能计划保持筛选及 URL 语义，本轮不扩大到产品筛选规则修复。
- `lib/mca-preview-ui.ts:93–96` 的 `defaultCityForProvince` 仍取中文排序首城市，已核对 HEAD 的同函数与排序规则未变。只读解析本地快照 `catalog-b2a1cec3e46a468eb37f188e`，北京市共 17 个二级地区，按同一 `localeCompare('zh-CN')` 排序，首项确为“北京市经济技术开发区”。选省自动带此市也属于既有行为；是否改为全省，需在后续筛选任务中确定。
- 验证仅包含源码、HEAD 差异和现有快照字段读取；本次仅补充本文档，未改源码，未运行采集／发布脚本、构建、服务或 CMS 会话。

## 限制

- 未亲自重复真实浏览器操作；浏览器记录由主 Agent 提供并明确标为自测。
- 未覆盖跨城市切片历史恢复、完整键盘路径、真实 200% 浏览器缩放、线上/限速/低端设备或其余目录的逐页行为。
- 官方来源第 2 页存在一条约 842ms 的静态预览墙钟样本；click 至结果完成的采样为 35.5ms。证据不足以声称该翻页墙钟耗时已改善，现有记录也没有将其作为提升结论。
- MCA 目录首次加载仍需处理约 40MB 解压 JSON；本轮没有更改数据分片或生成流程。

浏览器细节和资源计量见 [browser-verification.md](./query-performance-2026-12-11/browser-verification.md)，代码与定向测试范围见 [code-review.md](./query-performance-2026-12-11/code-review.md)。
