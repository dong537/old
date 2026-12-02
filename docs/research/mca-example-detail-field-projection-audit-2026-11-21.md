# MCA 示例详情字段链路审计（2026-11-21）

## 范围与口径

- 本次只读比对本机快照 observed-4f69d0484f5c26b1d8e27798、公开 JSON 与现有代码；没有请求官网，也没有验证官网今天的实时值。
- 私有指针：data/private/generated/mca-observed-catalog/current.json。公开清单：public/data/mca-observed/manifest.v1.json。两者快照 ID 一致。公开清单记载 3,726 个平台 ID、3,716 个有列表观察、131 个有双端点详情、10 个仅有详情；nationalComplete=false。来源快照最晚采集时间为 2026-11-20T15:59:44.890710+00:00，公开导出时间为 2026-11-21T06:14:32.481Z。
- 示例 A：AD3777D91BEC1D21E053E897A6C077E1，暮年华企业管理（北京）有限公司，4 次列表观察、1 次双端点详情观察。示例 B：AD3777D9200E1D21E053E897A6C077E1，北京市东城区银杏舍养老服务中心，6 次列表观察、1 次双端点详情观察。两条的设施类型原标签都是“养老机构”；列表服务类别包含“社区养老服务”并不意味着记录来自 communityServiceList。
- 数据链：原始响应/收据 → 私有观察快照 details/<ID 的 SHA-256>.json → lib/mca-preview-dto.ts 的 mapMcaPreviewDetail → scripts/build-mca-observed-export.ts 生成公开详情 JSON → lib/mca-public-static.ts → app/quanguo/pingtai/[id]/page.tsx → components/McaPublicDetailView.tsx。公开页不会读取私有原始字段。

## 131 份已公开详情的字段状态

以下是读取 public/data/mca-observed/index.v1.json 中 hasDetail=true 的 131 个 detailPath 文件，对 platformDetail.state 逐项计数；“observed”只表示快照有值，不代表实时准确或资格已核实。

| DTO 字段 | 有值 | 缺失 | 解释 |
| --- | ---: | ---: | --- |
| introduction | 128 | 3 | 基本介绍；原件缺失时页面显示采集快照未提供 |
| service.content / team / hours / scope / explanation | 各 128 | 各 3 | 五项服务描述来自基本详情，同批三家缺失 |
| beds.total / dayCare / fullCare / nursing | 各 131 | 0 | 数字 0 仍算已观察，非实时空床 |
| areaSqm | 131 | 0 | 单位平方米 |
| contactName / contactPhone | 各 130 | 各 1 | 联系信息为历史快照 |
| pointRaw / photoCount | 各 130 | 各 1 | 坐标未核验；只有图片记录数量，没有图片 URL |
| charges | 130 | 1 | 已观察的空数组仍是“已观察 0 项”，不等于缺失 |
| feeSummary 01 / 02 / 03 | 各 122 | 各 9 | 分别对应护理、床位、膳食费用的已观察类别码 |
| feeSummary 04 | 131 | 0 | 月总费用可从索引范围回退；不能据此认定 131 家都有分项费用原件 |

## 两条示例的原件 → DTO → 页面矩阵

“A / B”列表示当前快照的实际状态；金额均为来源列示的元/月。“列表”与“双端点详情”是不同来源观察，不互相冒充。主要映射代码见 lib/mca-preview-dto.ts:100-111,177-185,312-379；公开导出见 scripts/build-mca-observed-export.ts:99-180,185-224；UI 见 components/McaPublicDetailView.tsx:25-47。

| 原始路径或类别 | 投影 / DTO | 页面位置 | A / B 实际状态 |
| --- | --- | --- | --- |
| 列表 axbe0001；详情请求参数 axbe0001 | mcaId | 原页链接、来源区、详情路由 | 两者一致且已生成详情页 |
| 列表 axbe0003、axbe0004Name | name、identity.facilityType | 标题、设施类型 | 两者有值；两条基本详情的 axbe0004Name 自身均为 null，展示值来自列表 |
| 列表 areaCodeNameFiveLevel、axbe0013 | identity.region、identity.address | 基本位置 | 两者有值 |
| 列表 ahde8404、tag、ahae0702Name | identity.starCode、tags、identity.functionPositioning | 顶部标签 | 星级原码与标签两者有值；功能定位两者均为 null，页面正确显示“未提供” |
| 列表 ahae0633Name、ahae0012、ahae0635 | serviceCategoryLabel、listedContactPhone、subsidyCode | 列表补充字段 | 两者有值；类别是服务类型，不是目录来源类型 |
| 基本详情 ahae2572、ahae2573 | contactName、contactPhone | 顶部联系信息 | 两者有值；导出保留历史快照语义 |
| 基本详情 ahae0021、orgBaseInfo.point | areaSqm、pointRaw | 基本信息 | A 为 1893.1㎡，B 为 1166㎡；坐标两者有原值但未定位核验 |
| 基本详情 orgBaseInfo.infoDetail | introduction | 基本信息正文 | A 为 279 字，B 为 342 字，均有值 |
| 基本详情 orgServiceInfo.serviceDetail / serviceTeam / serviceTime / serviceRadius / serviceRadiusExplain | service.content / team / hours / scope / explanation | 服务信息五行 | 两者五项均有值；A 各 4/33/4/3/202 字，B 各 233/44/8/20/481 字 |
| 基本详情 hae5List[].ahae2372 | photoCount | 顶部“图片记录”说明 | 两者均有 4 个文件标识；原件未给直接可展示 URL，当前只有数量，不能生成图片 |
| 养老详情 ahae2347、ahae0019、ahae2343、ahae2323 | beds.total / dayCare / fullCare / nursing | 床位与机构养老区 | A 为 64/0/64/64；B 为 37/0/37/37；0 不是缺失 |
| 养老详情 hae8List[].axbe8002 + axbe8004/axbe8003 + axbe8005 | feeSummary 各类别的区间与说明 | 床位与月费用 | A 的 hae8List 是空数组，01/02/03 缺失；B 有 01/02/03/04 四行，区间分别为 2700–8800、3500–5500、1800–1860、8860–22160 |
| 列表 axbe8004/axbe8003；基本详情同名字段 | feeSummary[04] 月总费用回退 | 床位与月费用 | A 原值 0–0，页面应提示“0 不代表免费”；B 8860–22160，与养老详情 04 行一致 |
| 养老详情 hae4List[].axbe4001–4004 | charges 的 ID/名称/说明/标准 | 机构养老收费项目 | A 1 项，B 7 项；其他原键没有自动解释 |
| 列表 evaluationCount、overallEvaluation | evaluation.count / score / text | 平台评价 | 两者评价数均为 0、分值原值 0；页面写“暂无平台评价”，不能解读成“没有差评”或评分零分 |

## 原件有值但当前未作为业务字段投影

以下仅说明两条示例里原值的**存在状态**，不猜测未确认的官方字段含义，也不把同名或数值相近字段并入床位、收费、资质。

| 原始路径 | A / B 原值状态 | 处理意见 |
| --- | --- | --- |
| orgBaseDetail.axbe0017 | 两者均为 19 字符日期时间字符串 | 未核对字段定义与日期口径；暂不命名为开业日期 |
| orgBaseDetail.ahae0633、ahae0633Name | 两者均非空，原码分别 5/7 字符，标签分别 16/25 字符 | 当前列表标签已投影；详情原码/原标签尚未单列，不能据此推断来源目录 |
| orgBaseDetail.ahae0642–0645 | A 四项均为 0；B 分别为 400、20、0、0 | 单位和业务语义未核，不当作空床或价格 |
| orgBaseDetail.ahae0701、ahae2574、ahae2592、ahae2601/2602、riskLevel | 两者均有非空原码或标识 | 字典、时效与隐私/资格语义待核；riskLevel 不能直接展示成风险结论 |
| orgBaseDetail.ahae3075/3076 | 两者原值均为 0 | 0 与 null 不同；字段语义未核 |
| orgBaseDetail.axbe9003/9004 | A 为 0/0，B 为 1500/1000 | 尚无确认的费用类别及单位；不并入现有收费表 |
| orgBaseDetail.orgBaseInfo.hae15.axbe1502–1509 | 两者均有值，且逐项与 infoDetail、联系人/电话、服务五项相等 | 属同一观察的重复承载，不能当作八条新增独立内容；原件继续保留 |
| orgBaseDetail.orgBaseInfo.hae15.axbe1501/1510 及审计元数据 | 两者有内部 ID/原码、创建更新字段；updateBy 为 null | 不当作面向家属的业务字段 |
| orgBaseDetail.hae5List 中除 ahae2372 外的标识、排序/状态及审计元数据 | 两者均有四条记录；没有直接 HTTP 图片 URL | 需单独确认可用文件 URL、来源和展示权限后才可做图库 |
| yangLaoOrgDetail.hae4List[].axbe4005/4006 | 两者的 4005 全为 null；4006 每行原码均为“3” | 4005 是原件空值；4006 语义未核，不应给它编造标签 |
| yangLaoOrgDetail.hae8List 的内部 ID 与关联码 | A 无行；B 四行均有 | 不在页面重复显示技术标识，保留原件追溯 |

原件本身无值的主要路径：两条示例的 orgBaseDetail.ahae0702 / ahae0702Name 均为 null；assessmentOrgDetailVo、homeServiceOrgDetailVo、riTuoOrgVo、chuangXiOrgVo、yangLaoOrgVo 均为 null；A 的养老详情 hae8List 是空数组；基本详情 ahae3077 为 A null、B 空串。这些不是导出器遗失的值。

## 最小变更建议与验证

1. **先解决页面来源问题。** 两条示例当前公开 MCA 详情 JSON 和 /quanguo/pingtai/{ID}/ 页已有介绍、服务和收费的真实快照值；若用户看到的是全国 QCC/机构档案页面，应先核对 URL 与是否存在人工审核的机构关联。不能把同名主体自动当成同一养老场所，然后用 MCA 值覆盖另一来源。
2. **只对语义已核的新增字段扩 DTO。** 为每个新增字段明确原路径、单位、有效期、缺失/0/冲突状态及来源观察时间，先补 mapMcaPreviewDetail 与公开导出校验，再在 McaPublicDetailView 加相应展示。上述尚未释义原码不应为了“字段全”直接公开为资格、风险或费用断言。
3. **图片单独走素材链。** 现有文件 ID 仅支持 photoCount。没有已核、可用且有授权的图片 URL 时，继续显示数量而非空图框。
4. **社区服务另建来源维度。** 当前所有有列表观察的 3,716 条均为“养老机构”类型，采集/导出/原页链接只使用 institutionList；1,296 条服务类别含“社区养老服务”并非 communityServiceList 的采集证据。新增目录先取得该来源的真实响应，再在来源记录、DTO、筛选与详情导航中保留来源类型，不用服务类别冒充来源。
5. **测试路径。** 在 tests/mca-preview-dto.test.ts 验证两条实际形态的 0/null/空数组、嵌套服务文本与四类费用；tests/mca-observed-export.test.ts 验证双端点门禁、来源时间和只发布白名单；tests/mca-public-static.test.ts、tests/mca-public-route.test.ts、tests/mca-public-ui.test.ts 验证公开 JSON/静态路由/页面。若新增字段，补明确正反例后再运行项目既有构建和本地浏览器 smoke check。

本审计仅做离线 JSON 读取与代码审查；没有运行采集器、发官网请求或修改 DTO/UI。当前 131 份详情不是全国全量，字段 observed 也不证明当前在营、实时床位或最新报价。
