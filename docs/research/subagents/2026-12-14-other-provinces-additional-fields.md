# 其他省市公开来源字段贯通审计

日期为 2026-12-14。审计对象为当前公开 manifest `v1-e882bdd155fb5992` 中的 23 个来源版本，共 7,719 条来源观察行。静态读取截点为 2026-12-14 13:54（Asia/Shanghai）。本报告用于全国详情字段修复，不表示来源覆盖全省或机构仍在运营。

## 方法与边界

- 对照 `public/data/national-official/manifest.v1.json`、`data/raw/national-official-source-manifest.json`、各来源解析器、`scripts/build-national-official.py`、facts 注册表及已有字段审计报告。
- 读取冻结原件的结构字段，包括福建 HTML 表头、浙江 CSV 表头、高坪 XLSX 工作表表头、湖南区划路径和大竹州预览字段字典。其他来源的字段集合以其锁定解析器表头/字段白名单和现有原件研究记录交叉核对。本轮没有重新运行原件解析器或投影 builder，也没有运行 MCA 采集、探测或 check 脚本。
- “builder 基线”描述审计时读取到的 `projected_rows` 实现。全国 builder 的同步改动正在并行进行，主代理应在合并时以最终代码复核，不应把本表当作最终实现验收。
- 来源公开字段不代表自动允许公开本站持有的任意副本。仍受来源范围、授权、个人信息和字段语义约束。姓名、个人电话、联系人、法定代表人及未核实的个人联系方式不进入详情事实。

## 23 个来源逐项对照

| sourceId | 冻结来源业务列 | 解析器现状 | 审计截点的 builder 投影与缺口 |
| --- | --- | --- | --- |
| `cq-mzj-20251222` | 名称、地址、入住人数、从业人员数、床位数、服务内容 | `parse_source` 解析全部业务列，序号作来源行号 | 名称、地址、`residentCount`、`staffCount`、`beds`、`services` 均已接入，无额外事实列。原文未提供逐家资料截至日。 |
| `js-zjg-20261029` | 单位名称、单位地址、机构床位数、机构联系电话 | 名称、地址、床位解析；电话列整体排除 | 名称、地址、`beds` 已接入。电话不公开。无其他业务字段。 |
| `fj-mzt-undated` | 序号、机构名称、通讯地址 | 两张分页表均只校验序号、名称、地址 | 名称、地址已接入。没有遗漏业务列；原件及 manifest 均未给发布时间和资料截至日。 |
| `hn-mzt-20260112` | 单位名称、单位所在行政区划、单位通信详细地址、法定代表人或负责人姓名、床位总数 | 保留名称、地市、地址、床位；负责人姓名排除。区划原文按“省/市/区县/更细层级”解析，但 dataclass 只留地市 | 名称、地址、地市分组、`beds` 已接入。区划列中的明确区县尚未由 parser 保留，可在确认路径层级后补 `district`；不可把乡镇、街道或社区误作区县，也不应用其覆盖地市分组。负责人姓名排除。 |
| `js-nj-20260310` | 所属区、所属街镇、服务机构名称、地址、机构性质、等级、全托床位数、入住咨询电话、内设医疗机构类型 | parser 已保留 `district`、`institutionNature`、`fullCareBeds`、可选 `grade`、可选 `medicalFacilityType`；机构性质代码带原表释义；电话排除 | builder 当时只投影名称、地址、原有 `beds`。待接 `district` string、`institutionNature` string、`fullCareBeds` integer、可选 `grade` string、可选 `medicalFacilityType` string。不得把内设医疗机构类型当作养老机构类型，普通等级不改成星级。 |
| `hb-qj-20260615` | 序号、地市、机构名称、单位通信详细地址、联系人、联系方式 | 地市、名称、地址读取；联系人及电话不离开 parser | 名称、地址、地市分组已接入。没有床位或其他业务属性列。联系人与联系方式排除。 |
| `he-sjz-20260320` | 序号、县/市/区、养老机构名称、等级及有效期限、地址、联系电话 | 现 parser 已保留 `district` 和 `grade_validity`，逐物理行读取等级，包含三个无编号院区；联系电话排除 | builder 当时只投影名称、地址。待接 `district` string、`gradeValidity` string。三个无编号院区只用各自行值，不继承主院区等级。 |
| `bj-mzj-20260210` | 五个星级分组、机构名称；附件另有独立社区养老服务驿站名单 | parser 读取名称、星级整数、行号；不读取社区驿站附件和联系方式 | builder 当时只投影名称。待接 `starLevel` string，建议保留原义如“5星”；资料截至日仍是 source `asOf`，不重复伪装为逐家更新时间。社区驿站附件不是这 459 行机构明细。 |
| `sc-ncgp-20250220` | XLSX 仅“单位名称”一列 | parser 只返回名称和行号 | 名称已接入。无地址、床位或额外业务字段可从该工作簿补出；页面发布日期不能替代资料截至日。 |
| `sc-dz-20260814` | 公开预览含名称、建立日期年/月/日、省/市/区、通信地址、全托/日托/护理/其他及总床位、建筑/占地面积、单位性质一级/二级、特困供养标记、兴办主体、入住人数、从业人员数，另含负责人姓名等私有字段 | parser 字段白名单识别整份预览，但只返回名称、地址、总床位。其他人员字段不输出 | 名称、地址、`beds` 已接入。可按原语义评估 `establishedAt` string、`district` string、`fullCareBeds` integer、`dayCareBeds` integer、`nursingBeds` integer、`buildingArea` string、`landArea` string、合并原级别的 `institutionNature` string、`hardshipSupport` string、`residentCount`、`staffCount`。单位性质不得猜测合并规则；兴办主体没有对应白名单 key，不应误映射为经营类别；“其他床位”不能冒充普通床位，可在有明确展示价值且有类型约定时使用 `bedComponentNote`。建筑/占地面积保持原值并注明原表未注明单位。负责人姓名排除。 |
| `sc-dz-xuanhan-20260722` | ID、机构名称、机构通讯地址、机构联系人、机构联系电话 | parser 只返回名称、地址、县；ID仅用于来源行序校验 | 名称、地址已接入，县用于来源地区分组。联系人和电话排除。没有床位列。 |
| `sc-dz-wanyuan-20260722` | 序号、区域、养老机构名称、详细地址、床位数、联系电话、法人或主要负责人、机构性质、登记机关、备案机关 | 当前 parser 只返回名称、地址、县，丢弃床位、性质、登记/备案机关 | 名称、地址已接入。若原件值通过联系方式检查，候选补 `beds`、`district` string、`institutionNature` string、`registrationAuthority` string、`filingAuthority` string。联系人、电话排除。 |
| `sc-dz-dazhu-20260722` | 与万源相同的通用字段 | 当前 parser 只返回名称、地址、县，丢弃床位、性质、登记/备案机关 | 名称、地址已接入。候选补 `beds`、`district` string、`institutionNature` string、`registrationAuthority` string、`filingAuthority` string。联系人、电话排除。 |
| `sc-dz-kaijiang-20260722` | 养老机构名称、地址、床位、入住 | 当前 parser 只返回名称、地址、县 | 名称、地址已接入。候选补 `beds` 和现有 `residentCount`。县作为 `district` 的映射需核对 `county_in_name` 来源规则和实际原值。 |
| `sc-pzh-20260901` | 所属区域、机构名称、机构性质、床位数 | parser 已保留 `district`、`nature`、`beds` | builder 当时只接 `beds`。待接 `district` string、`institutionNature` string。来源明确只含床位 100 张以上机构，不是全市名录。 |
| `sd-hz-luxi-20250627` | 统一社会信用代码、法人性质、机构名称、法定代表人、机构类别、机构地址、运营方式 | parser 已保留 `credit_code`、`institution_nature`、`facility_type`、`operator_category`，验证代码唯一有效；法定代表人未返回 | builder 当时只接名称、地址。待接 `creditCode` string、`institutionNature` string、`facilityType` string、`operatorCategory` string。信用代码只作来源事实，不足以单独建立跨源机构关系；法定代表人排除。 |
| `sd-taian-20250724` | 机构名称、机构详细地址、所属区划代码、所属区划名称、开办时间 | parser 已新增 `district`、`administrative_code`、`established_at` | builder 当时只接名称、地址。待接 `district` string、`administrativeCode` string、`establishedAt` string。开办时间不得当资料截至日；区划代码保持原值，不推断转换。 |
| `sd-weifang-20261110` | 所属区划、名称、地址、评估星级、床位总数、护理型床位数、入住老年人数、统计时间 | parser 已保留全部上述字段；入住人数可为空，统计时间经固定值核验 | builder 当时只接名称、地址、`beds`。待接 `district` string、`starLevel` string、`nursingBeds` integer、现有 `residentCount`、`statisticsAt` string。评估星级保留原文，统计时间独立于发布日期及资料更新时间。 |
| `tj-nankai-20220411` | 地址、联系电话、序号、名称 | parser 只返回名称、地址、来源序号；电话排除 | 名称、地址已接入。数据平台总量 42、匿名预览 20，只有实得 20 行；没有其他可读取业务字段。 |
| `zj-prov-20260902` | 所属地市、机构名称、机构地址、总床位数、更新时间 | parser 返回地市、名称、地址、床位；统一更新时间已在来源常量中，未落到逐行 dataclass | 名称、地址、`beds` 已接入。待接 `sourceUpdatedAt` string，可从已验证的 `SOURCE_UPDATED_AT` 填入每条公开记录。该值是统一原表更新时间，不是逐家资料截至日，不能写 `asOf`。 |
| `ah-sc-20261014` | 序号、登记类型代码、名称、备案机关、地址、法定代表人、联系电话、统一社会信用代码、成立时间、注册资金 | parser 当前只返回名称、地址，虽校验备案机关和信用代码格式，却不保留其他事实字段 | 名称、地址已接入。可评估补 `registrationType` string、`filingAuthority` string、`creditCode` string、`establishedAt` string、`registeredCapital` string。法人代表和电话排除。注册资金没有明确单位时原样展示并注明单位未注明。 |
| `sd-jinan-20250721` | 所属区划、机构名称、机构地址、床位数 | parser 保留名称、地址、床位；区划仅用于检查属于济南，未返回 | 名称、地址、`beds` 已接入。待由 parser 从原值可靠抽取区县后接 `district` string；未能从原文区分行政层级时不猜测。原表资料范围是历史数据时间范围，发布日期不是逐家资料时点。 |
| `zj-wz-20220826` | ID、服务场所性质、建筑面积、占地面积、普通床位、护理床位、总床位、法定代表人、服务范围、成立时间、机构类型、名称、行政区域、机构简介 | parser 只保留物理行号、名称、区域、总床位；十行普通床位与护理床位之和和总量不一致 | builder 当前投影没有行级额外事实。可评估补 `institutionNature` string、`buildingArea` string、`landArea` string、`ordinaryBeds` integer、`nursingBeds` integer、`serviceRange` string、`establishedAt` string、`facilityType` string、`district` string。总床位继续用已有 `beds`，分项差异单独用 `bedComponentNote`，不重算覆盖总床位。法定代表人排除。机构简介没有当前事实 key，不要临时扩充无关长文。原表 ID 不可靠，继续使用物理行稳定 ID。 |

## 优先处理的 parser 缺口

1. `hn-mzt-20260112` 原表行政区划有省、市、县区及可能更细的层级；现 parser 只保留市。明确县区可进入 `district`，更细层级需要层级判别，不能整体误标。
2. `sc-dz-20260814` 原件公开预览有多项机构与服务数据，现 parser 除名称、地址、总床位外均未保留。先按预览字段定义、单位和个人信息边界逐列确认，再考虑扩充。
3. `sc-dz-wanyuan-20260722`、`sc-dz-dazhu-20260722` 的床位、机构性质、登记机关和备案机关在 parser 字段字典内，但当前记录模型没有相应属性。
4. `sc-dz-kaijiang-20260722` 的床位与入住人数未进入记录模型。
5. `sd-jinan-20250721` 的区划未进入记录模型。只在原值可以稳定提取县区时补 `district`。
6. `ah-sc-20261014` 目前只把名称和地址送入公开 builder。解析器已经检查的备案机关与代码，以及原表登记类型、成立时间、资金，应分别经过事实类型和隐私校验后再投影。
7. `zj-wz-20220826` 的公开许可与字段解析分开处理。当前 parser 主动只保留总床位，其他开放表列尚需补充单位、分项不一致、历史日期、简介与个人信息处理。

## 并行投影对接提示

全国 facts 注册表已有 `district`、`institutionNature`、`facilityType`、`starLevel`、`grade`、`registrationType`、`creditCode`、`filingAuthority`、`registrationAuthority`、`establishedAt`、`registeredCapital`、`buildingArea`、`landArea`、`ordinaryBeds`、`nursingBeds`、`fullCareBeds`、`dayCareBeds`、`serviceRange`、`medicalFacilityType`、`operatorCategory`、`hardshipSupport`、`gradeValidity`、`sourceUpdatedAt`、`statisticsAt`、`administrativeCode`、`bedComponentNote`。

在本报告读取截点，主代理分配给 `/root/builder_facts` 的投影正在进行，builder 尚未显示其提交差异。与该代理已同步的确定映射为：

- `zj-prov-20260902` → `sourceUpdatedAt` string。
- `sd-weifang-20261110` → `district` string、`starLevel` string、`nursingBeds` integer、`statisticsAt` string；`residentCount` 用既有字段。
- `sd-hz-luxi-20250627` → `creditCode`、`institutionNature`、`facilityType`、`operatorCategory`，均为 string。
- `sd-taian-20250724` → `district`、`administrativeCode`、`establishedAt`，均为 string。
- `he-sjz-20260320` → `district`、`gradeValidity`，均为 string。
- `js-nj-20260310` → `district`、`institutionNature`、可选 `grade`、可选 `medicalFacilityType` 为 string，`fullCareBeds` 为 integer。
- `bj-mzj-20260210` → `starLevel` string，原始整数须带星级语义格式化。

本清单未把潜在 parser 扩展直接实现进 `build-national-official.py`，也未改原件。主代理最终应以 builder 回归测试和实际投影事实覆盖检查确认字段已落盘，避免仅 parser 存在字段就宣称详情展示完成。

## 核对限制

本报告是源码、锁定表头和既有冻结来源记录的静态审计。没有重新解包/导入所有来源，也没有逐行统计所有候选字段的空值、取值分布或联系方式命中情况；表中建议映射仍须经相关 parser 测试、隐私检查及 builder 输出检查确认。浙江统一更新时间、潍坊统计时间、各来源发布日期、开办/成立时间保持互相独立。

## 后续验证补记

在原静态审计截点之后，石家庄 parser 已增加逐物理行 `grade_validity`，保留等级与有效期原文，三个无编号院区只读取各自行值；泰安 parser 已增加原表 `district`、`administrative_code`、`established_at`。定向运行 `uv run --with pdfplumber --with lxml python -m unittest tests.test_shijiazhuang_official_rows tests.test_shandong_taian_official_rows -v`，12 项通过。依赖只进入 uv 临时运行环境，没有改动项目依赖文件。

全国 builder 的最终事实映射、构建产物覆盖和公开详情读取尚待主代理依据合并后的代码及回归结果确认。本补记不替代对 23 个来源的逐行候选值/隐私分布检查，也不把 parser 测试通过等同于公开投影验收完成。
