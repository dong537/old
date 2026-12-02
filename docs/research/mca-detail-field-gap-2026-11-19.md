# MCA 详情字段离线缺口清单（2026-11-19）

本报告只读取本地已保存的 36 份双端点详情 JSON；没有访问民政部网站，也没有改动采集状态、原件或公开站点。全部计数只是北京东城、河南杞县和一条广东既有样本的路径盘点，不能外推为全国机构字段覆盖或最新状态。

## 样本与口径

- 详情文件：36 份；来源切片：area-110101000000-check-sort-1 16 份、area-410221000000-check-sort-1 19 份、area-440000000000 1 份。两类端点均已存在于每个文件。
- 观察到 113 条详情 JSON 路径，其中 orgBaseDetail 84 条、yangLaoOrgDetail 29 条；包含对象和数组父节点，不等于独立业务字段数。
- 101 条至少一次非 null，12 条在本样本中仅有 null；58 条每份文件均出现。旧列表另有 93 份文件、894 条跨切片观察行，其路径不计入下表。
- 文件集指纹 SHA-256：`931eae61e3f16aa15e93fb0b0ff910aea58f21c220b0e86c0626adac2e5a037f`（按相对路径和文件 SHA-256 排序拼接）；可用 `scripts/audit-mca-fields.py` 离线复算字段路径。
- “出现”按文件计一次；数组有任一成员返回该路径才算出现。非 null 仍可为空字符串、空数组/对象或数值零；表中“仅 null”不含缺键。

## 与当前平台字段的差距

当前私有规范化读取 11 个列表键、6 个基本详情键和 2 个养老详情键；详情直接读取 8 条路径，其余 105 条路径含嵌套父节点，不能当成 105 个独立业务字段。新增的两条顶层月费字段依据已保存列表页的“元/月”直标及 36 对列表/详情同键值核对，仅保留平台列示范围、来源与零值状态，不证明费用构成、有效期或公开再展示许可。详见 `mca-frontend-field-semantics-2026-11-19.md`。旧私有预览不等于公开站点字段。

| 来源含义 | 当前站点对应 | 合并边界 |
| --- | --- | --- |
| 平台机构名称、地址 | `Institution.name/address` | 须核对为同一设施后逐字段关联；来源与采集时间保留。 |
| 平台列示机构床位、护理型床位 | `registeredBeds` 仅是地方备案床位 | 定义不同，不能用平台床位覆盖备案床位；护理型床位需独立字段。 |
| 平台记录 ID | 现有机构 ID、企业统一社会信用代码 | 三类 ID 不等价，不能凭同名自动合并。 |
| 来源地区、设施类型及页面评价 | 现有 `district`、`facilityType` 候选 | 地区层级、类型代码/标签、星级/用户评价各自保留，不混用。 |
| 联系资料、图片、服务自由文本 | 站点联系出口和服务展示 | 逐项核对归属、公开权利、个人信息及内容时效前不自动投影。 |

## 投影顺序

1. 先完成全国列表/分页/详情覆盖与逐家 ID 校验，再对名称、地址、来源地区、列示床位及护理型床位做有来源的私有字段层。
2. 已对顶层月费取得列表页“元/月”展示口径；费用构成、零值商业含义及有效期仍待核。类型、服务功能、星级及其字典也须逐项核实；字段定义不同则并列展示冲突。
3. 联系资料、图片、自由文本和嵌套子记录需要独立隐私、版权及逐叶语义审查；未知、null、空白、零与失败必须分开。当前全国快照与公开发布门槛仍为 false。

## 全部详情路径

下表“非 null / 出现”以 36 份详情为分母；“仅 null”=出现－非 null，“缺键”=36－出现。路径含 `[]` 表示数组成员；语义未证实的路径保持原键，不从编号猜测。

| JSON 路径 | 类型 | 出现 | 非 null | 仅 null | 缺键 | 语义状态 | 隐私/投影状态 |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `orgBaseDetail.ahae0021` | float | 36/36 | 36/36 | 0 | 0 | 面积候选；单位和对象未独立核实 | 语义/隐私待审 |
| `orgBaseDetail.ahae0633` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0633Name` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0635` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0642` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0643` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0644` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0645` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0701` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0702` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae0702Name` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae2572` | str | 36/36 | 36/36 | 0 | 0 | 联系方式候选，具体归属待核 | 联系/个人信息限制 |
| `orgBaseDetail.ahae2573` | str | 36/36 | 36/36 | 0 | 0 | 联系人或联系方式候选，具体归属待核 | 联系/个人信息限制 |
| `orgBaseDetail.ahae2574` | str | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.ahae2592` | str | 36/36 | 36/36 | 0 | 0 | 图片文件标识候选，非公开图片 URL | 图片与版权待审 |
| `orgBaseDetail.ahae2601` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae2602` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae3075` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae3076` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.ahae3077` | null/str | 36/36 | 9/36 | 27 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.areaCode` | str | 36/36 | 36/36 | 0 | 0 | 来源地区代码，按字符串保留 | 低敏候选；尚非公开批准；当前私有投影 |
| `orgBaseDetail.areaCodeName` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.assessmentOrgDetailVo` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.axbe0001` | str | 36/36 | 36/36 | 0 | 0 | 平台记录 ID，非统一社会信用代码 | 语义/隐私待审 |
| `orgBaseDetail.axbe0003` | str | 36/36 | 36/36 | 0 | 0 | 机构名称，已见列表同义字段 | 低敏候选；尚非公开批准；当前私有投影 |
| `orgBaseDetail.axbe0004` | str | 36/36 | 36/36 | 0 | 0 | 样本中为机构类型标签，不当作列表代码 | 语义/隐私待审 |
| `orgBaseDetail.axbe0004Name` | null | 36/36 | 0/36 | 36 | 0 | 类型标签候选，样本为空 | 低敏候选；尚非公开批准；当前私有投影 |
| `orgBaseDetail.axbe0013` | str | 36/36 | 36/36 | 0 | 0 | 机构地址，已见列表同义字段 | 低敏候选；尚非公开批准；当前私有投影 |
| `orgBaseDetail.axbe0017` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.axbe8003` | float | 36/36 | 36/36 | 0 | 0 | 平台列示月费上限；列表页直标元/月，详情同键值配对 | 当前私有投影；费用构成/时效/公开许可待审 |
| `orgBaseDetail.axbe8004` | float | 36/36 | 36/36 | 0 | 0 | 平台列示月费下限；列表页直标元/月，详情同键值配对 | 当前私有投影；零值含义/时效/公开许可待审 |
| `orgBaseDetail.axbe9003` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.axbe9004` | float | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.chuangXiOrgVo` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.evaluationCount` | int | 36/36 | 36/36 | 0 | 0 | 平台评价次数候选；不等于星级 | 语义/隐私待审 |
| `orgBaseDetail.hae5List` | list | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[]` | dict | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2317` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2369` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2371` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2372` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2374` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2375` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2376` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].ahae2377` | int | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].axbe0001` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].createBy` | str | 35/36 | 35/36 | 0 | 1 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `orgBaseDetail.hae5List[].createTime` | str | 35/36 | 35/36 | 0 | 1 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].delFlag` | int | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.hae5List[].updateBy` | null | 35/36 | 0/36 | 35 | 1 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `orgBaseDetail.hae5List[].updateTime` | str | 35/36 | 35/36 | 0 | 1 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `orgBaseDetail.homeServiceOrgDetailVo` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.orgBaseInfo` | dict | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15` | dict/null | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.ahae2317` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe0001` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1501` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1502` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1503` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1504` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1505` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1506` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1507` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1508` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1509` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.axbe1510` | str | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.createBy` | str | 35/36 | 35/36 | 0 | 1 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `orgBaseDetail.orgBaseInfo.hae15.createTime` | str | 35/36 | 35/36 | 0 | 1 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.delFlag` | int | 35/36 | 35/36 | 0 | 1 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.hae15.updateBy` | null | 35/36 | 0/36 | 35 | 1 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `orgBaseDetail.orgBaseInfo.hae15.updateTime` | str | 35/36 | 35/36 | 0 | 1 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.infoDetail` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgBaseInfo.point` | str | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo` | dict | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo.serviceDetail` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo.serviceRadius` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo.serviceRadiusExplain` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo.serviceTeam` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.orgServiceInfo.serviceTime` | null/str | 36/36 | 35/36 | 1 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `orgBaseDetail.overallEvaluation` | float | 36/36 | 36/36 | 0 | 0 | 平台评价分值候选；量表及时间窗未核 | 语义/隐私待审 |
| `orgBaseDetail.riskLevel` | null/str | 36/36 | 35/36 | 1 | 0 | 风险字段原码；评价主体和方法未核 | 语义/隐私待审 |
| `orgBaseDetail.riTuoOrgVo` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.tag` | str | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `orgBaseDetail.yangLaoOrgVo` | null | 36/36 | 0/36 | 36 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `yangLaoOrgDetail.ahae0019` | int | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `yangLaoOrgDetail.ahae2323` | int | 36/36 | 36/36 | 0 | 0 | 页面列示护理型床位，非空床 | 低敏候选；尚非公开批准；当前私有投影 |
| `yangLaoOrgDetail.ahae2343` | int | 36/36 | 36/36 | 0 | 0 | 仅见原键，缺逐字段权威定义 | 语义/隐私待审 |
| `yangLaoOrgDetail.ahae2347` | int | 36/36 | 36/36 | 0 | 0 | 页面列示机构床位，非备案或空床 | 低敏候选；尚非公开批准；当前私有投影 |
| `yangLaoOrgDetail.hae4List` | list | 36/36 | 36/36 | 0 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[]` | dict | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].ahae2317` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe0001` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4001` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4002` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4003` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4004` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4005` | null | 31/36 | 0/36 | 31 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].axbe4006` | str | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].createBy` | str | 31/36 | 31/36 | 0 | 5 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `yangLaoOrgDetail.hae4List[].createTime` | str | 31/36 | 31/36 | 0 | 5 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].delFlag` | int | 31/36 | 31/36 | 0 | 5 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae4List[].updateBy` | null | 31/36 | 0/36 | 31 | 5 | 操作标识；身份与含义待核 | 操作员标识待审 |
| `yangLaoOrgDetail.hae4List[].updateTime` | str | 31/36 | 31/36 | 0 | 5 | 子记录时间；不能当机构档案更新时间 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List` | list/null | 36/36 | 34/36 | 2 | 0 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[]` | dict | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].ahae2317` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].ahbx4901` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe0001` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe8001` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe8002` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe8003` | float | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe8004` | float | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |
| `yangLaoOrgDetail.hae8List[].axbe8005` | str | 33/36 | 33/36 | 0 | 3 | 嵌套记录原键；逐叶业务定义待核 | 嵌套/自由文本待审 |

## 复核结论

风险分组：语义/隐私待审 35 条；联系/个人信息限制 2 条；嵌套/自由文本待审 63 条；图片与版权待审 1 条；低敏候选；尚非公开批准 6 条；操作员标识待审 6 条。这个分组只指当前样本的处理优先级，不能当作字段许可或真实机构资质结论。每次新增原件后需重算表格和指纹，再核对字段类型漂移、数组子记录与公开许可。

## 20:25 增量采集字段复核（只读快照）

截至 2026-11-19 20:25（北京时间）的读取窗口，本地有 212 份列表页、2,067 条列表原始行及 61 份完整双端点详情。列表观察到 35 个顶层键；详情仍为 113 条 JSON 路径（orgBaseDetail 84、yangLaoOrgDetail 29），与上方旧 36 份样本的路径集合相同。文件集指纹按相对路径及文件 SHA-256 拼接为 fc4c371cdb0db48d3f835a771d5bdd06fa169cccd971a9a01eff7540a5df7b33；正在运行的采集器会继续改变它。路径数包含对象/数组父节点，不等于独立业务字段数。

新样本使 10 条既有路径的类型集合扩大：orgBaseDetail.ahae2572、ahae2573、ahae2592、ahae0633Name 从 str 增加 null；orgBaseDetail.hae5List 从 list 增加 null；orgBaseDetail.orgBaseInfo、orgServiceInfo 从 dict 增加 null；orgBaseDetail.ahae0702、ahae0702Name 从仅 null 增加 str；yangLaoOrgDetail.hae4List 从 list 增加 null。并未观察到新路径。旧表中各路径的出现/非 null 计数仍以 36 份为分母，不应误读为本次 61 份的频率。

现行 observed-private 语义投影只读取列表 11/35 个顶层键、基本详情 6/44 个、养老详情 2/6 个；其中平台 ID 另在来源绑定和身份校验中使用。其他键不是采集缺失：新采集的 wrapper 保留完整 response、原始 HTTP Base64 与 SHA-256；现有 lossless 私有构建器可原样保留已返回的嵌套字段、null、零和未知键，但其正式派生文件目前尚未生成，须待来源队列冻结后构建。当前 119 份现代列表页及 25 份增量详情的 50 个端点原始字节可复验；93 份早期列表页和 36 份早期详情的 72 个端点缺原始 HTTP 字节，仅有解析后的本地副本，不能追溯证明原响应未丢字段。公开投影仍受全国覆盖、字段语义与隐私门禁阻断；不要把未解释的编号键直接赋予业务含义或转入公开页面。

### 已返回的顶层键与 observed-private 投影状态

- 列表 queryOrganizationDataList（35 个）：已投影 ahae2323、ahae2347、areaCode、areaCodeName、areaCodeNameFiveLevel、axbe0003、axbe0004、axbe0004Name、axbe0013、axbe8003、axbe8004；未做语义投影 ahae0012、ahae0019、ahae0633、ahae0633Name、ahae0635、ahae0701、ahae0702、ahae0702Name、ahae2343、ahae2592、ahde8404、axbe0001、axbe0017、axbe0019、axbe0021、bedCost、careCost、eatCost、evaluationCount、hae5List、infoDatail、overallEvaluation、point、tag。
- 基本详情 orgBaseDetail（44 个）：已投影 areaCode、axbe0003、axbe0004Name、axbe0013、axbe8003、axbe8004；未做语义投影 ahae0021、ahae0633、ahae0633Name、ahae0635、ahae0642、ahae0643、ahae0644、ahae0645、ahae0701、ahae0702、ahae0702Name、ahae2572、ahae2573、ahae2574、ahae2592、ahae2601、ahae2602、ahae3075、ahae3076、ahae3077、areaCodeName、assessmentOrgDetailVo、axbe0001、axbe0004、axbe0017、axbe9003、axbe9004、chuangXiOrgVo、evaluationCount、hae5List、homeServiceOrgDetailVo、orgBaseInfo、orgServiceInfo、overallEvaluation、riTuoOrgVo、riskLevel、tag、yangLaoOrgVo。
- 养老详情 yangLaoOrgDetail（6 个）：已投影 ahae2323、ahae2347；未做语义投影 ahae0019、ahae2343、hae4List、hae8List。上述嵌套对象及数组的逐叶路径见上方完整 113 路径表；平台 ID axbe0001 在数据源绑定中使用，不是工商登记代码。

