# 全国平台已观察数据的私有 JSON 目录

目标：把已封存的列表页、双端点详情离线整理成可检索的 JSON；不改官网采集器、原件和公开投影门禁。当前采集未完成，不能把结果称为全国全量、当前在营或可直接发布的数据。

Source of Truth：采集器原件及收据；newdata/mca-private-raw-20261119 保存其不可变 SHA-256 镜像。构建器固定读取主镜像和 province-root-pages、area-page-observations、detail-collection、newpage-detail-collection、unified-detail-collection 五个 sidecar 的 latest 快照，不访问官网。按平台原始 ID 连接，名称相同不合并主体。

输出：Git 忽略的 data/private/generated/mca-observed-catalog/snapshots/输入指纹/ 下有 manifest.json、index.json、field-catalog.json 和 details/<平台ID的SHA-256>.json。成功后才原子更新 current.json。下次镜像后重跑构建器，新旧快照并存，可回指旧版回滚。

index 仅含初步可解释的名称、类型、地区、地址、平台列示床位与护理床位、平台月费范围、平台星级原码、评价次数与分值、功能定位原标签、平台标签原文、是否有双端点详情、观察次数及冲突字段。基本详情优先提供名称、地址、月费、评价、功能定位及标签，养老详情优先提供床位；同级按采集时间排序。缺失是 null，零保留为零。不同非空值留在冲突证据中，不把平台床位称为空床或地方备案床位。

新增字段以 `docs/research/mca-frontend-field-semantics-2026-11-19.md` 的逐键证据为限：`platformStarCode` 只取列表 `ahde8404` 原码（如 `00`，保留前导零），不解读星级评定主体或有效期；`evaluationCount` 和 `overallEvaluation` 取列表/基本详情同名数值，零次评价不能解释成零分差评；`functionPositioningLabel` 取列表/基本详情 `ahae0702Name` 原标签，null 不能解释成无功能；`platformTagsRaw` 取列表/基本详情 `tag` 原文，不拆成公办、医养或长护资质。跨来源非空值不一致时 index 值为 null，差异留在逐家原始观察及 `conflictFields` 中。

details 的 listObservations.sourceFields 及 detailObservations.endpoints 两端点的 sourceFields 保留 response.data 的全部键、null、零、数组和嵌套对象。来源含镜像、相对路径、文件 SHA、时间及列表行号。field-catalog.json 汇总字段路径、类型及出现/null/空值次数。未知字段与联系人等可能含个人资料，仅供私有字段审查，不能原样送进公开静态包。

失败时不移动 current.json：快照/对象 SHA 不符、非法 ID、响应形状错误和写入中断均显式报错。测试用断网合成快照覆盖双端点、列表独有记录、null/零、冲突及损坏对象。正式公开仍遵守既有发布投影的覆盖、字段语义、隐私、授权与批量再展示门禁。

## 本轮实际产物与更新

在项目根目录运行：python scripts/build-mca-observed-catalog.py。镜像继续增量更新后重复运行同一命令即可生成新快照；不应在采集期间运行任何 run-mca、collect-mca、fetch-mca、probe-mca 或 recapture-mca 前缀的 CLI，包括 check。2026-11-20 本轮第二次快照为 observed-cf070790c702aaadeeff357c：3,639 个原始 ID，4,407 条列表观察，131 个有双端点详情的 ID；3,508 个 ID 只有列表观察。覆盖 31 个省级地区。field-catalog 的 151 路径包含既有报告中的全部 148 条原始路径，另有 3 个端点顶层对象节点。所有文件位于 data/private/generated/mca-observed-catalog；不随 Git 或正式网站构建发布。采集与镜像仍在增长，实时数量以 current.json 指向的 manifest 为准。

原始列表中观察到一个 6 位纯数字 ID 116010。目录构建器允许 4–6 位数字并保留原样；正在运行的采集器及其旧 ID helper 没有在本轮改动，后续阶段须独立核对该 ID 的跨队列兼容性。

2026-11-21 字段映射更新将构建转换版本提升为 4；离线 fixture 测试覆盖星级前导零、评价零值、null、原文标签（保留外侧空白）和冲突。已重建并切换 `current.json` 至 `observed-4f69d0484f5c26b1d8e27798`：3,726 个原始 ID、4,507 条列表观察、131 家双端点详情、3,595 家仅列表观察、151 条 JSON 路径。新增摘要字段非 null 的记录数：星级原码 3,716、评价次数 3,726、综合评价原值 3,726、功能定位原标签 58、平台标签原文 3,726。该统计仅代表当前已观察快照，不据此放宽公开发布门禁；以 `current.json` 指向的 manifest 为准。
