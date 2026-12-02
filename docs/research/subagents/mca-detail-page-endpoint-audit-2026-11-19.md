# 全国养老平台详情端点与剩余阶段：离线核对（2026-11-19）

本核对只读本机代码、缓存与现有审计报告；没有访问官网，也没有修改采集器、私有原件、账本或运行状态。下列计数是各文件自己的审计时点，不是同一时点的全国快照。

## 本地证实

- `scripts/fetch-mca-institutions.py:32` 把当前机构详情定义为 `orgBaseDetail` 与 `yangLaoOrgDetail` 两个端点。`national-incremental-details-20261119/detail-checkpoints/` 在本次读取时各有 28 个双端点 JSON；两类响应的 `response.data` 分别有 44、6 个顶层键，且样本均完整保留解析响应、原始 HTTP 字节的 Base64 和 SHA-256。28 个样本没有出现新的顶层键；既有 `docs/research/mca-detail-field-gap-2026-11-19.md` 从早期 36 对详情归纳出 113 条含嵌套父节点的 JSON 路径。路径数不是业务字段数，也不证明所有机构字段相同。
- 本机仅缓存一份 `static-js/chunk-3d5896b7.22ca4f71.js`（23,972 字符）。其中 `orgServicesDetail` 仅出现于**列表卡片的路由跳转**；同一文件定义了 26 个 `/ylfwpt/ylfw/` 接口路径，包括两个已采详情端点、`queryOrgServicePackage` 和 `queryOrgServicePackageDetail`。接口定义不等于详情页实际调用；本地没有证据表明已缓存详情页自身的 JS 分包或捕获其完整请求序列。因此只能称“已识别的两个详情端点”，不能称“官网每家机构所有详情字段已抓全”。
- `national-area-first-pages-20261119/manifest.json` 在 2026-11-19 15:57:05 UTC 记载 3,289 个种子地区中首屏完成 147、待完成 3,142；`allFirstPagesCached=false`。`national-incremental-details-20261119/manifest.json` 在较早的 15:37:33 UTC 记载首屏完成 139、当前局部观察 ID 1,285、双详情 28，且 `detailsCompleteForCurrentPartialObservation=false`。两个 manifest 审计时点不同，不能相减得出当前缺详情总数；首屏条数也不能当作机构全量。
- 现有后续链路分别包括：地区首屏、低量分区后续页、大分区的拆分与残差核对、三级子节点探测及可能的四级增量、最终已观察 ID 去重队列及双端点详情、字段语义/来源/公开边界验收。`docs/research/mca-area-followup-pages-runbook-2026-11-19.md` 仅支持满足条件的小分区后续页；`docs/research/mca-level4-coverage-gap-2026-11-19.md` 明确父级页不保证覆盖四级记录和父级直属记录。两份 manifest 的 `nationalComplete`、`snapshotVerified`、`publishable` 均为 `false`。

## 未知与建议验收

1. 未知详情路由是否还请求服务套餐、评价、图片或其他接口；应在可访问的真实详情页用 Network 逐个记录请求与页面板块，再对照缓存响应键和来源许可。只读静态 JS 的接口名称不足以认定需要批抓全部 26 个端点。
2. 未知所有分区后续页、四级区域与父级直属残差是否已穷尽，也没有同一时点稳定分页或冻结快照证明。应按 `mca-full-coverage-method-2026-11-19.md` 逐地区核对页码、total、唯一 ID、跨页重复及父子集合后，再冻结最终详情队列。
3. 私有原始字段保存不等于公开站点字段可直接展示。当前语义投影只取列表 11/35、基本详情 6/44、养老详情 2/6 个顶层键；嵌套数组、联系资料、自由文本、图片、费用和时间语义仍按 `mca-field-dictionary-followup-2026-11-19.md` 逐字段复核，不能凭编号键猜测含义。
