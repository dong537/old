# 三来源统一详情 ID 队列（2026-11-20）

## 目标与边界

只合并已封存的旧地区首屏详情队列、新地区续页详情候选队列，以及调用方明确指定的一份不可变省级 root 详情快照。以机构原始 axbe0001 字符串为键，只排除经现有双端点详情收据审计确认已完成的 ID。产物是私有、不可覆盖的待抓 ID 快照；不请求官网、不清洗业务字段、不写网站、不宣布全国完整。

## 权威来源与数据流

旧首屏候选与完成收据来自 run-mca-detail-collection.py 的只读 checked_queue/inspect；新增地区页候选与完成收据来自 area handoff_preview 及 newpage candidate_queue/inspect；指定 root 快照来自 build-mca-root-detail-queue-v1.py 的 verify_snapshot。统一构建器重读上述私有证据，以原始 ID 合并，保留每个来源族的全部 sourcePages，并固定各输入摘要与完成 ID 集 SHA。随后创建唯一快照目录，写 queue.json 和 SHA 收据；check 与 verify-snapshot 只读。

## 接口与失败

输入必须显式提供 rootqueue-YYYYMMDD-NNNN 的 root 快照 ID。build 还须给 unifiedqueue-YYYYMMDD-NNNN 的输出 ID，同名目录存在即拒绝覆盖。输出 items 按 ID 排序，每项保留 institutionId 和 sourceFamilies；家族条目保留 lane 与原 sourcePages，不假设不同来源的元数据同一 schema。任一来源审计失败、快照哈希不符、ID 类型或重复冲突、路径异常、输出已存在时都失败且不发布。后续详情请求前仍须重新排除新增完成 ID，避免不可变快照变旧后重复抓取。

## 估算与验证

目前三队列待抓项为 1,920、702、361；旧首屏与 root 重叠 307 家，统一后为 2,676 家。每家两个必需 POST，最多避免 614 次重复 POST；若每家另做一次校时 HEAD，可避免 921 个共享请求槽。数字仅适用于 rootqueue-20261120-0001。断网测试覆盖跨路重叠、完成排除、来源保留、损坏或缺失来源、不可覆盖快照。公开项目入库前另做字段语义、状态与授权核验。
