# MCA 私有原件与当前公开档案字段对照（2026-11-20）

## 范围与口径

本次**只读**检查主链已保存的 `national-area-first-pages-20261119/` 216 个首屏原件（2,104 条来源观察行、1,956 个不同平台 ID），以及旧增量 60 家、V7 1 家和 `detail-20261120-1322` 已通过独立 salvage 收据验证的 3 家，共 **64 个机构 ID × 2 个详情端点**。当前另有采集 run 运行中，不纳入本次冻结样本。没有发官网请求、输出原始字段值、联系人或姓名，也没有修改网站。列表原件、详情与 salvage 均在 `data/private/`，不是公开站点数据。

以下“出现数”按**来源行/详情记录**统计，而非独立机构数；嵌套数组路径按“至少一个元素出现”的上层记录数计，不按数组元素数计。`null 数`仅数显式 `null`；`空容器/空串数`另列。字段未出现不同于显式 `null`，`0` 也不同于两者。JSON 类型只是当前样本所见，不是平台最终 schema 或业务语义承诺。

## 公开档案现状

本站**没有 MCA 的公开投影**：`public/data/` 下无 MCA 文件，`data/generated/mca-official-projection.v1.json` 也不存在；`scripts/build-mca-public-projection.py` 仍设有覆盖和字段放行门禁。故附录中每个 MCA 原始字段目前都**未进入公开档案**。`scripts/normalize-mca-observed-private.py` 的 `LIST_FIELDS`、`BASE_FIELDS`、`CARE_FIELDS` 仅定义候选的**私有**、非联系字段映射，当前私有 normalized 产物也不存在；不可把代码中有映射误报为已经公开。

| 当前公开对象 | 已实际投影的字段 | 与 MCA 的关系 |
| --- | --- | --- |
| 广州官方名单 `lib/types.ts:Institution`、`/guangzhou/jigou/[id]/` | `id/sourceRow/name/district/address/phone/phoneHref/phoneWithheld/registeredBeds/advanceFee/deposit/membershipFee/qualityNotes`，加名单来源日期 | MCA `axbe0001` 不是 `gz-*` ID；`ahae2347` 的平台列示床位不是广州备案床位；MCA 联系字段不能直接覆盖公开电话 |
| 全国地方官方来源 `lib/national-official-types.ts:NationalOfficialDetailRecord`、`/quanguo/laiyuan/detail/` | `id/sourceId/rowNumber/name/address/beds/residentCount/staffCount/services`，来源清单含发布/资料日期 | 地方来源行和 MCA 平台记录不是同一身份；同名地址/床位只可作待核对的语义候选 |
| 广东来源 `lib/province-types.ts:ProvinceSourceRecord`、`/guangdong/jigou/[id]/` | `id/city/name/evidenceType/sourceUrl/sourcePublishedAt/sourceAsOf/sourceStatusNote` | 主要是带来源的线索记录，不应把 MCA 详情当作已核同一场所 |
| 全国企查查线索 `lib/institution-reference-types.ts:ReferenceDetailRecord`、`/quanguo/cankao/detail/` | 11 个原表字段、来源行及候选关联 | 登记主体/商业工作表线索与 MCA 场所列表分属不同来源和身份 |

## 可比较字段与缺口

`normalize-mca-observed-private.py` 当前仅给列表 11 个、基本详情 6 个、养老详情 2 个原始键配置私有映射：平台 ID 另作来源绑定；名称、类型代码/标签、地区代码/标签/路径、场所地址、平台列示床位、护理型床位、列表月费上下限，以及基本详情面积等，可成为将来独立 MCA 档案的候选字段。即使这些键在当前样本非空，仍需来源时间、类型/单位、跨端点冲突、场所身份及再发布审查；**未发布**。

| 原始路径 | 当前样本发现 | 与现有公开字段的区别/后续判断 |
| --- | --- | --- |
| `list.axbe0001`、`orgBaseDetail.axbe0001` | 64 个详情的基础端点均显式返回同一字符串 ID；补充端点没有该键，由请求/checkpoint 绑定 | 单列 `mcaId`，不覆盖广州、地方来源或工商主体 ID |
| `list.axbe0003` / `orgBaseDetail.axbe0003`、`axbe0013`、`areaCode` | 64 家与对应首屏的名称、地址、地区代码一致 | 可建候选关联，不能凭一致就自动合并现有来源行；注册地址也不能当服务地址 |
| `list.axbe0004`、`list.axbe0004Name` 与基本详情同名键 | 64 家 `list.axbe0004` 与基本详情 `axbe0004` 全部不同，基本详情 `axbe0004Name` 64/64 为 `null` | 端点键语义不同；列表代码与详情文本不可共用一个 enum/字段，类型筛选须先按页面字典校验 |
| `list.ahae2347`、`list.ahae2323` 与补充详情同名键 | 64 家列表与补充详情同值；2,104 行中总床位 3 行为 0，护理床位 144 行为 0 | 与广州 `registeredBeds`、地方来源 `beds` 分开标注口径；均不代表实时空床 |
| `list.axbe8004`、`list.axbe8003` / 基本详情同名键 | 64 家列表与基本详情同值；全样本上下限分别有 334/329 行为 0 | 先核货币、计费周期、价格适用条件与有效期；0 不可静默解释成免费 |
| `list.overallEvaluation` / `evaluationCount` | 2,104 行中两者各 1,916 行为 0；基本详情 64 家中各 61 家为 0 | 平台评价不等于官方星级或服务质量认证，不据此生成排名 |
| `list.bedCost/careCost/eatCost` | 三键在 2,104 行均显式 `null` | 不用 0 补值，也不能推出没有收费；公开档案目前没有 MCA 分项费用 |
| `orgBaseDetail.orgBaseInfo`、`orgServiceInfo`、`hae5List`、`yangLaoOrgDetail.hae4List/hae8List` | 嵌套结构不稳定，含自由文本和创建/更新元数据 | 原文私有保存，逐子键辨义、隐私审查与 HTML 安全处理；不能把整个对象直接公开 |
| `list.ahae0012`、`orgBaseDetail.ahae2572/ahae2573` | 有联系/个人信息风险，样本中多为字符串 | 当前只留私有；区分机构公开总机、个人联系人和时效，完成授权/隐私复核后才考虑最小展示 |

## 公开决策边界

1. **现在可做内部对照、不公开**：平台 ID、来源 URL/请求参数/获取时间/原始 SHA；名称、场所地址、地区代码；平台列示床位与护理床位、类型及费用的非空原值。记录每个字段来自列表还是哪个详情端点，保留 `null`、0、冲突与时间，先做人审候选关联。
2. **需等覆盖、字典和单位核验**：类型/服务功能、网络层级、补贴相关码、总/护理床位筛选、月费上下限、面积、评价数和评分。当前只覆盖 216/3,289 个地区首屏，无后续分页；不能在全站提供看似完整的 MCA 筛选或缺失即否定。
3. **需等逐字段隐私及业务语义审查**：联系字段、自由文本、坐标/内部管理元数据、`hae4List/hae8List` 和其收费/设施含义、风险及星级相关码。当前没有可证明的实时在营、空床、可约时间或法定星级字段；不把这些词写成已核事实。
4. **真正对外投影前**：按 `build-mca-public-projection.py` 的覆盖/字段门禁核对同一口径分页、完整详情、身份关联、来源时间、冲突、公开范围及敏感字段白名单。若仅能发布局部观察，应另立明确的局部来源目录与文案，不能复用“全国完整官方机构库”的承诺。

附录以下逐项列出本次**观察到的全部原始 JSON 路径**、类型及空值统计；它是私有字段目录，不包含原始值。

## 运行时检查补充（不改变冻结样本）

北京时间 2026-11-20 14:10:39，批次 detail-20261120-135351 结束；独立 `--verify-run` 返回 verified=true、runCommitted=true，5 家完整详情、15 个请求槽。14:12:23 已启动下一批 detail-20261120-141223，其状态在只读复核时为 running。因此随后 `--check` 返回 blocked or incomplete prior run 是入口在另一批运行期间的互斥检查结果，不能推断首批损坏或详情数清零。下一批未纳入本报告 64 家冻结字段样本。

## 附录：原始 JSON 路径逐项统计

每个出现数以来源记录计。列表 2,104 行；两个详情端点各 64 家。数组元素以 `[]` 表示，一条记录中不同元素的类型、null 和空串/空容器可能并存；0、false 和缺失键不计为空。

### 列表（35 路径；2104 条记录）

| 路径 | 出现 | 显式 null | 空串/空容器 | JSON 类型 |
| --- | ---: | ---: | ---: | --- |
| `list.ahae0012` | 2104 | 24 | 0 | null, str |
| `list.ahae0019` | 2104 | 0 | 0 | int |
| `list.ahae0633` | 2104 | 2 | 66 | null, str |
| `list.ahae0633Name` | 2104 | 68 | 0 | null, str |
| `list.ahae0635` | 2104 | 0 | 0 | str |
| `list.ahae0701` | 2104 | 0 | 0 | str |
| `list.ahae0702` | 2104 | 2083 | 0 | null, str |
| `list.ahae0702Name` | 2104 | 2006 | 77 | null, str |
| `list.ahae2323` | 2104 | 0 | 0 | int |
| `list.ahae2343` | 2104 | 0 | 0 | int |
| `list.ahae2347` | 2104 | 0 | 0 | int |
| `list.ahae2592` | 2104 | 25 | 59 | null, str |
| `list.ahde8404` | 2104 | 0 | 0 | str |
| `list.areaCode` | 2104 | 0 | 0 | str |
| `list.areaCodeName` | 2104 | 0 | 0 | str |
| `list.areaCodeNameFiveLevel` | 2104 | 0 | 0 | str |
| `list.axbe0001` | 2104 | 0 | 0 | str |
| `list.axbe0003` | 2104 | 0 | 0 | str |
| `list.axbe0004` | 2104 | 0 | 0 | str |
| `list.axbe0004Name` | 2104 | 0 | 0 | str |
| `list.axbe0013` | 2104 | 0 | 0 | str |
| `list.axbe0017` | 2104 | 0 | 0 | str |
| `list.axbe0019` | 2104 | 0 | 0 | str |
| `list.axbe0021` | 2104 | 24 | 0 | null, str |
| `list.axbe8003` | 2104 | 0 | 0 | float |
| `list.axbe8004` | 2104 | 0 | 0 | float |
| `list.bedCost` | 2104 | 2104 | 0 | null |
| `list.careCost` | 2104 | 2104 | 0 | null |
| `list.eatCost` | 2104 | 2104 | 0 | null |
| `list.evaluationCount` | 2104 | 0 | 0 | int |
| `list.hae5List` | 2104 | 2104 | 0 | null |
| `list.infoDatail` | 2104 | 2104 | 0 | null |
| `list.overallEvaluation` | 2104 | 0 | 0 | float |
| `list.point` | 2104 | 34 | 0 | null, str |
| `list.tag` | 2104 | 0 | 0 | str |

### 基本详情（84 路径；64 条记录）

| 路径 | 出现 | 显式 null | 空串/空容器 | JSON 类型 |
| --- | ---: | ---: | ---: | --- |
| `orgBaseDetail.ahae0021` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae0633` | 64 | 0 | 1 | str |
| `orgBaseDetail.ahae0633Name` | 64 | 1 | 0 | null, str |
| `orgBaseDetail.ahae0635` | 64 | 0 | 0 | str |
| `orgBaseDetail.ahae0642` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae0643` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae0644` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae0645` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae0701` | 64 | 0 | 0 | str |
| `orgBaseDetail.ahae0702` | 64 | 63 | 0 | null, str |
| `orgBaseDetail.ahae0702Name` | 64 | 63 | 0 | null, str |
| `orgBaseDetail.ahae2572` | 64 | 1 | 0 | null, str |
| `orgBaseDetail.ahae2573` | 64 | 1 | 0 | null, str |
| `orgBaseDetail.ahae2574` | 64 | 0 | 0 | str |
| `orgBaseDetail.ahae2592` | 64 | 1 | 1 | null, str |
| `orgBaseDetail.ahae2601` | 64 | 0 | 0 | str |
| `orgBaseDetail.ahae2602` | 64 | 0 | 0 | str |
| `orgBaseDetail.ahae3075` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae3076` | 64 | 0 | 0 | float |
| `orgBaseDetail.ahae3077` | 64 | 53 | 10 | null, str |
| `orgBaseDetail.areaCode` | 64 | 0 | 0 | str |
| `orgBaseDetail.areaCodeName` | 64 | 0 | 0 | str |
| `orgBaseDetail.assessmentOrgDetailVo` | 64 | 64 | 0 | null |
| `orgBaseDetail.axbe0001` | 64 | 0 | 0 | str |
| `orgBaseDetail.axbe0003` | 64 | 0 | 0 | str |
| `orgBaseDetail.axbe0004` | 64 | 0 | 0 | str |
| `orgBaseDetail.axbe0004Name` | 64 | 64 | 0 | null |
| `orgBaseDetail.axbe0013` | 64 | 0 | 0 | str |
| `orgBaseDetail.axbe0017` | 64 | 0 | 0 | str |
| `orgBaseDetail.axbe8003` | 64 | 0 | 0 | float |
| `orgBaseDetail.axbe8004` | 64 | 0 | 0 | float |
| `orgBaseDetail.axbe9003` | 64 | 0 | 0 | float |
| `orgBaseDetail.axbe9004` | 64 | 0 | 0 | float |
| `orgBaseDetail.chuangXiOrgVo` | 64 | 64 | 0 | null |
| `orgBaseDetail.evaluationCount` | 64 | 0 | 0 | int |
| `orgBaseDetail.hae5List` | 64 | 1 | 1 | list, null |
| `orgBaseDetail.hae5List[]` | 62 | 0 | 0 | dict |
| `orgBaseDetail.hae5List[].ahae2317` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2369` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2371` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2372` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2374` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2375` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2376` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].ahae2377` | 62 | 0 | 0 | int |
| `orgBaseDetail.hae5List[].axbe0001` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].createBy` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].createTime` | 62 | 0 | 0 | str |
| `orgBaseDetail.hae5List[].delFlag` | 62 | 0 | 0 | int |
| `orgBaseDetail.hae5List[].updateBy` | 62 | 62 | 0 | null |
| `orgBaseDetail.hae5List[].updateTime` | 62 | 0 | 0 | str |
| `orgBaseDetail.homeServiceOrgDetailVo` | 64 | 64 | 0 | null |
| `orgBaseDetail.orgBaseInfo` | 64 | 1 | 0 | dict, null |
| `orgBaseDetail.orgBaseInfo.hae15` | 63 | 1 | 0 | dict, null |
| `orgBaseDetail.orgBaseInfo.hae15.ahae2317` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe0001` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1501` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1502` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1503` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1504` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1505` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1506` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1507` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1508` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1509` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1510` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.createBy` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.createTime` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.hae15.delFlag` | 62 | 0 | 0 | int |
| `orgBaseDetail.orgBaseInfo.hae15.updateBy` | 62 | 62 | 0 | null |
| `orgBaseDetail.orgBaseInfo.hae15.updateTime` | 62 | 0 | 0 | str |
| `orgBaseDetail.orgBaseInfo.infoDetail` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgBaseInfo.point` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgServiceInfo` | 64 | 1 | 0 | dict, null |
| `orgBaseDetail.orgServiceInfo.serviceDetail` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgServiceInfo.serviceRadius` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgServiceInfo.serviceRadiusExplain` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgServiceInfo.serviceTeam` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.orgServiceInfo.serviceTime` | 63 | 1 | 0 | null, str |
| `orgBaseDetail.overallEvaluation` | 64 | 0 | 0 | float |
| `orgBaseDetail.riTuoOrgVo` | 64 | 64 | 0 | null |
| `orgBaseDetail.riskLevel` | 64 | 1 | 0 | null, str |
| `orgBaseDetail.tag` | 64 | 0 | 0 | str |
| `orgBaseDetail.yangLaoOrgVo` | 64 | 64 | 0 | null |

### 养老详情（29 路径；64 条记录）

| 路径 | 出现 | 显式 null | 空串/空容器 | JSON 类型 |
| --- | ---: | ---: | ---: | --- |
| `yangLaoOrgDetail.ahae0019` | 64 | 0 | 0 | int |
| `yangLaoOrgDetail.ahae2323` | 64 | 0 | 0 | int |
| `yangLaoOrgDetail.ahae2343` | 64 | 0 | 0 | int |
| `yangLaoOrgDetail.ahae2347` | 64 | 0 | 0 | int |
| `yangLaoOrgDetail.hae4List` | 64 | 1 | 9 | list, null |
| `yangLaoOrgDetail.hae4List[]` | 54 | 0 | 0 | dict |
| `yangLaoOrgDetail.hae4List[].ahae2317` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe0001` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe4001` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe4002` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe4003` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe4004` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].axbe4005` | 54 | 54 | 0 | null |
| `yangLaoOrgDetail.hae4List[].axbe4006` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].createBy` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].createTime` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae4List[].delFlag` | 54 | 0 | 0 | int |
| `yangLaoOrgDetail.hae4List[].updateBy` | 54 | 54 | 0 | null |
| `yangLaoOrgDetail.hae4List[].updateTime` | 54 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List` | 64 | 2 | 2 | list, null |
| `yangLaoOrgDetail.hae8List[]` | 60 | 0 | 0 | dict |
| `yangLaoOrgDetail.hae8List[].ahae2317` | 60 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List[].ahbx4901` | 60 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List[].axbe0001` | 60 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List[].axbe8001` | 60 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List[].axbe8002` | 60 | 0 | 0 | str |
| `yangLaoOrgDetail.hae8List[].axbe8003` | 60 | 0 | 0 | float |
| `yangLaoOrgDetail.hae8List[].axbe8004` | 60 | 0 | 0 | float |
| `yangLaoOrgDetail.hae8List[].axbe8005` | 60 | 0 | 0 | str |
