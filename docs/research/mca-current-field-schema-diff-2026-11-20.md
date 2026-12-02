# 全国养老服务平台原文字段与本站模型差异（2026-11-20）

## 范围与证据

本报告只读对照已封存原件，不发官网请求，不改生产模型、网站或原始数据；业务清洗放到采集完成后。当前新统一详情批次的单家灰度原件和省级根页的 10 行原件已与此前冻结的较大样本逐路径比较：未发现此前盘点之外的新路径。此结论只针对已观察样本，不证明全国接口 schema 恒定。

- 较大冻结样本：docs/research/subagents/mca-detail-field-inventory-2026-11-20.md，列表 2,104 行、两详情端点各 64 家；该文附录对每条路径的出现/null/空串或空容器作完整统计。
- 本次复核列表原件：data/private/mca-institutions-2026-11-18/national-root-page-raw-v1/runs/rootraw-20261120-0009/pages/area-310000000000/00004.json；SHA-256 `53c101390a7894e98041c5647b23c18539c89e326fecb93ee7f8e98431763a33`；10 行。
- 本次复核详情原件：data/private/mca-unified-detail-raw-v1/runs/unifieddetail-20261120-0001/items/003eaae4d17530a1340e759dffcd25d4/details/003eaae4d17530a1340e759dffcd25d4.json；SHA-256 `249c47c93cdb3cf5131a1adff076b5c3784a05ee401b34a00cfd28f8c59dcfb4`；1 家，基本详情 44 个顶层键、养老详情 6 个顶层键。
- 合计观察 148 条 JSON 路径：列表 35、基本详情 84、养老详情 29；其中 139 条是当前路径树的叶节点，其余为对象/数组父节点。路径数不等于独立业务字段数。最新样本已覆盖这 148 条路径；字段值不进入本报告。

## 当前项目差异

- `scripts/normalize-mca-observed-private.py` 仅配置 19 条原始路径的候选**私有**结构化映射：列表 11、基本详情 6、养老详情 2；另有列表/基本详情的 2 条平台 ID 用于身份绑定。其余 127 条观察路径目前只在原件中完整保存，含嵌套对象/数组父节点，不能直接称作同数目的缺失业务字段。
- `lib/types.ts:Institution` 的广州备案床位、`lib/national-official-types.ts:NationalOfficialDetailRecord` 的地方来源字段及 QCC 登记主体字段归属不同。名称、场所地址可作为关联候选；平台列示床位、护理床位、平台评价、费用区间、联系人与别源字段不能仅因名字相近而覆盖。
- `lib/mca-filters.ts` 定义了未来已验证 MCA 快照的筛选契约，但未连接公开数据。核对时 `public/data/mca-institutions/`、`data/generated/mca-official-projection.v1.json` 和当前私有 normalized 文件均不存在。因此 **148 条观察路径尚无一条进入本站公开 MCA 档案**；配置私有映射不等于已经发布。
- 原始响应包装层也保留请求参数、请求/采集时间、HTTP/业务响应、签名时刻、响应 SHA 与 `rawBodyBase64`；详情端点另有耗时。这些是采集审计字段，不属于下面 148 条 `response.data` 路径，不应作为机构业务字段公开。

## 字段来源优先级（入库阶段执行）

- 同一平台 ID 内，列表用于检索摘要，基本详情用于机构名称、场所地址与该端点的费用原值，养老详情用于平台列示总床位与护理型床位。两端点或不同采集时间出现同义冲突时保留各自原值、采集时间和响应 SHA，先进入冲突队列，不在原件上覆盖。
- 与广州、地市或企查查记录关联时，先确认是同一养老场所；确认后，对同义且有值的机构级字段，按用户要求优先采用全国平台值作为展示候选，同时留存旧来源与日期。平台空值不等于否定旧来源，平台记录 ID 不等于工商统一社会信用代码。
- 不同口径始终并列：平台列示床位与广州备案床位、场所地址与工商注册地址、平台评价与官方星级、费用范围与当前报价均不能互相覆盖。联系人、电话、自由文本、图片及未知编码先留在私有原件。

## 后续字段落地顺序

1. 继续按机构 ID 收齐全部分页及两个详情端点；冻结原始响应、来源页、时间与 SHA。当前已保存字段原件，不需为追求“字段全”在采集期猜键义或投影网站。
2. 全量采完后，以路径盘点重跑于所有原件并比较新增/缺失/类型变化，建立独立 MCA 身份、原值/空值/零值、时间和端点来源的私有模型；不要丢嵌套数组、自由文本或未知键。
3. 按真实页面标签/字典与对应机构关系逐字段辨义。已核语义的名称、地址、独立床位/护理床位、类型、月费等进入白名单；不同定义保留两列及冲突来源。联系/个人信息、图片和自由文本需单独审查。完成后才扩展筛选、详情页与公开静态包。

## 全路径对照

“出现/null/空”分别来自上述较大冻结样本，列表分母 2,104 行、每个详情端点分母 64 家；嵌套数组路径出现数按上层记录计。类型是观察值而非最终接口契约；0 与 null、空串不同。以下所有路径的公开 MCA 状态均为“未接入”。

| 原始 JSON 路径 | 出现 | 显式 null | 空串/容器 | 观察类型 | 当前私有处理 | 与已有公开字段关系 |
| --- | ---: | ---: | ---: | --- | --- | --- |
| `list.ahae0012` | 2104 | 24 | 0 | null, str | 仅原件；未做结构化投影 | 广州 phone 归属/时效不同，涉及联系信息 |
| `list.ahae0019` | 2104 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `list.ahae0633` | 2104 | 2 | 66 | null, str | 仅原件；未做结构化投影 | — |
| `list.ahae0633Name` | 2104 | 68 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `list.ahae0635` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `list.ahae0701` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `list.ahae0702` | 2104 | 2083 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `list.ahae0702Name` | 2104 | 2006 | 77 | null, str | 仅原件；未做结构化投影 | — |
| `list.ahae2323` | 2104 | 0 | 0 | int | 候选映射：nursingBeds（beds） | 无独立护理型床位字段 |
| `list.ahae2343` | 2104 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `list.ahae2347` | 2104 | 0 | 0 | int | 候选映射：listedBeds（beds） | 广州 registeredBeds/地方 beds 口径不同 |
| `list.ahae2592` | 2104 | 25 | 59 | null, str | 仅原件；未做结构化投影 | — |
| `list.ahde8404` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `list.areaCode` | 2104 | 0 | 0 | str | 候选映射：areaCode（text） | — |
| `list.areaCodeName` | 2104 | 0 | 0 | str | 候选映射：regionLabel（text） | 广州 district 仅区级；层级不同 |
| `list.areaCodeNameFiveLevel` | 2104 | 0 | 0 | str | 候选映射：regionPath（text） | — |
| `list.axbe0001` | 2104 | 0 | 0 | str | 平台 ID 身份绑定 | 既有 gz-/地方/QCC ID 不同；独立 MCA ID |
| `list.axbe0003` | 2104 | 0 | 0 | str | 候选映射：facilityName（text） | 其他来源的 name；需确认同一场所 |
| `list.axbe0004` | 2104 | 0 | 0 | str | 候选映射：facilityTypeCode（text） | 其他来源的设施类型不可共用代码 |
| `list.axbe0004Name` | 2104 | 0 | 0 | str | 候选映射：facilityTypeLabel（text） | — |
| `list.axbe0013` | 2104 | 0 | 0 | str | 候选映射：facilityAddress（text） | 其他来源的 address；不得当工商注册地址 |
| `list.axbe0017` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `list.axbe0019` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `list.axbe0021` | 2104 | 24 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `list.axbe8003` | 2104 | 0 | 0 | float | 候选映射：listedMonthlyFeeMax（monthly_fee） | — |
| `list.axbe8004` | 2104 | 0 | 0 | float | 候选映射：listedMonthlyFeeMin（monthly_fee） | — |
| `list.bedCost` | 2104 | 2104 | 0 | null | 仅原件；未做结构化投影 | — |
| `list.careCost` | 2104 | 2104 | 0 | null | 仅原件；未做结构化投影 | — |
| `list.eatCost` | 2104 | 2104 | 0 | null | 仅原件；未做结构化投影 | — |
| `list.evaluationCount` | 2104 | 0 | 0 | int | 仅原件；未做结构化投影 | 平台评价数不等于机构质量认证 |
| `list.hae5List` | 2104 | 2104 | 0 | null | 仅原件；未做结构化投影 | — |
| `list.infoDatail` | 2104 | 2104 | 0 | null | 仅原件；未做结构化投影 | — |
| `list.overallEvaluation` | 2104 | 0 | 0 | float | 仅原件；未做结构化投影 | 平台评价不等于官方星级 |
| `list.point` | 2104 | 34 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `list.tag` | 2104 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0021` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0633` | 64 | 0 | 1 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0633Name` | 64 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0635` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0642` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0643` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0644` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0645` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0701` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0702` | 64 | 63 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae0702Name` | 64 | 63 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae2572` | 64 | 1 | 0 | null, str | 仅原件；未做结构化投影 | 广州 phone 归属/时效不同，涉及联系信息 |
| `orgBaseDetail.ahae2573` | 64 | 1 | 0 | null, str | 仅原件；未做结构化投影 | 可能涉及联系人，不能直接投影 |
| `orgBaseDetail.ahae2574` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae2592` | 64 | 1 | 1 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae2601` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae2602` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae3075` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae3076` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.ahae3077` | 64 | 53 | 10 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.areaCode` | 64 | 0 | 0 | str | 候选映射：areaCode（text） | — |
| `orgBaseDetail.areaCodeName` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.assessmentOrgDetailVo` | 64 | 64 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.axbe0001` | 64 | 0 | 0 | str | 平台 ID 身份绑定 | 既有 gz-/地方/QCC ID 不同；独立 MCA ID |
| `orgBaseDetail.axbe0003` | 64 | 0 | 0 | str | 候选映射：facilityName（text） | 其他来源的 name；需确认同一场所 |
| `orgBaseDetail.axbe0004` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | 与列表同键语义不同，不能共用代码 |
| `orgBaseDetail.axbe0004Name` | 64 | 64 | 0 | null | 候选映射：facilityTypeLabel（text） | — |
| `orgBaseDetail.axbe0013` | 64 | 0 | 0 | str | 候选映射：facilityAddress（text） | 其他来源的 address；不得当工商注册地址 |
| `orgBaseDetail.axbe0017` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.axbe8003` | 64 | 0 | 0 | float | 候选映射：listedMonthlyFeeMax（monthly_fee） | — |
| `orgBaseDetail.axbe8004` | 64 | 0 | 0 | float | 候选映射：listedMonthlyFeeMin（monthly_fee） | — |
| `orgBaseDetail.axbe9003` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.axbe9004` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.chuangXiOrgVo` | 64 | 64 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.evaluationCount` | 64 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List` | 64 | 1 | 1 | list, null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[]` | 62 | 0 | 0 | dict | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2317` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2369` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2371` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2372` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2374` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2375` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2376` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].ahae2377` | 62 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].axbe0001` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].createBy` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].createTime` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].delFlag` | 62 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].updateBy` | 62 | 62 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.hae5List[].updateTime` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.homeServiceOrgDetailVo` | 64 | 64 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo` | 64 | 1 | 0 | dict, null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15` | 63 | 1 | 0 | dict, null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.ahae2317` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe0001` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1501` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1502` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1503` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1504` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1505` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1506` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1507` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1508` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1509` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1510` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.createBy` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.createTime` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.delFlag` | 62 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.updateBy` | 62 | 62 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.hae15.updateTime` | 62 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.infoDetail` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgBaseInfo.point` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo` | 64 | 1 | 0 | dict, null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo.serviceDetail` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo.serviceRadius` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo.serviceRadiusExplain` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo.serviceTeam` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.orgServiceInfo.serviceTime` | 63 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.overallEvaluation` | 64 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.riTuoOrgVo` | 64 | 64 | 0 | null | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.riskLevel` | 64 | 1 | 0 | null, str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.tag` | 64 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `orgBaseDetail.yangLaoOrgVo` | 64 | 64 | 0 | null | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.ahae0019` | 64 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.ahae2323` | 64 | 0 | 0 | int | 候选映射：nursingBeds（beds） | 无独立护理型床位字段 |
| `yangLaoOrgDetail.ahae2343` | 64 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.ahae2347` | 64 | 0 | 0 | int | 候选映射：listedBeds（beds） | 广州 registeredBeds/地方 beds 口径不同 |
| `yangLaoOrgDetail.hae4List` | 64 | 1 | 9 | list, null | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[]` | 54 | 0 | 0 | dict | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].ahae2317` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe0001` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4001` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4002` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4003` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4004` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4005` | 54 | 54 | 0 | null | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].axbe4006` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].createBy` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].createTime` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].delFlag` | 54 | 0 | 0 | int | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].updateBy` | 54 | 54 | 0 | null | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae4List[].updateTime` | 54 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List` | 64 | 2 | 2 | list, null | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[]` | 60 | 0 | 0 | dict | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].ahae2317` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].ahbx4901` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe0001` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe8001` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe8002` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe8003` | 60 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe8004` | 60 | 0 | 0 | float | 仅原件；未做结构化投影 | — |
| `yangLaoOrgDetail.hae8List[].axbe8005` | 60 | 0 | 0 | str | 仅原件；未做结构化投影 | — |

说明：对象/数组父节点在表中也占一行；同一字段在不同端点出现时按不同路径分别计数。所有原文字节仍保留在私有采集目录，逐家属性是否可信、现时有效及可公开发布均待后续阶段判断。
