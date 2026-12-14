# 其他省市公开字段契约与发布检查

日期为 2026-12-14。本报告由 TS 契约子任务生成，验证范围为字段注册表、客户端读取和公开输出检查器。

## 实现

- 新增 `lib/national-official-facts.ts`，集中定义固定事实字段及中文标签、类型和单位。主任务另补入原件审计确认的“原表等级”“内设医疗机构类型”“统计时间”三个独立字段，当前注册表共 26 项。床位分项采用非负安全整数，保留零。文本保留原表值，面积和资金未明确单位时提示“原文未注明单位”。
- `NationalOfficialDetailRecord.facts` 为必填数组。客户端读取和公开输出检查器共用同一验证函数，拒绝未知字段、重复字段、额外属性、空白值、类型不符以及电话和邮箱。18 位大写信用代码按独立规则校验。
- 公开详情白名单包含 `facts`。检查器在完整核对 manifest、index 和 chunk 的关联后，才处理官方静态详情中的“登记机关”标签。仅同一来源行的已验证登记机关值、精确结构和精确路径可通过，该值自身仍参与私有标记检查。
- Next Flight 数据仅解码标准 `self.__next_f.push([1, ...])` 字符串片段，支持跨片段拆分。普通 script 保留原有扫描语义。
- 列表测试同步稳定静态详情路由，来源区测试分别检查资料时点未知时的可见文本。

## UI 消费契约

`NationalOfficialFacts` 必须按下列结构输出，标签不添加冒号。此属性是发布检查器定位经核验字段的边界。

```tsx
<div data-official-fact={fact.key}>
  <dt>{fact.label}</dt>
  <dd>{fact.value}</dd>
</div>
```

## 行为验证

已观测 RED/GREEN 的回归包括缺少事实字段的旧详情、合法官方登记机关被私有标记阻拦，以及普通 script 借用登记机关结构绕过扫描。对应实现后均通过。

最新执行 `rtk npx tsx --test tests/national-official-facts.test.ts tests/national-official-search.test.ts tests/national-official-output.test.ts`，46 项通过，0 项失败。

此前执行 `rtk npx tsx --test tests/mca-catalog-output.test.ts`，16 项通过，0 项失败。此后增加普通 script 保护，又执行相关 5 项 MCA 输出回归，5 项通过，0 项失败。

执行 `rtk npm run typecheck:directory`，退出码为 0。最后一次类型检查后仅调整测试的静态链接和来源日期断言。

覆盖范围包括字段白名单、信用代码、零床位、未知日期、错误类型、联系人文本、同 ID 关联、HTML 和 TXT Flight 输出、跨 script 片段、普通 script、不匹配来源值和其他私有标记。

## 集成状态

达州县区检查器与 fixture 已改用精确短语 `仅展示原表已核验业务字段，不含联系人与电话`。该回归先因旧范围检查失败，再修改检查器后 1 项通过。保留县区、冻结位次、非全量范围及来源 URL/title/date 的严格检查，builder 需同步采用同一短语。

已读取确认 `NationalOfficialFacts` 输出包含 `data-official-fact={fact.key}`。本子任务未修改页面、Python、原件或采集器，未执行完整生产构建、浏览器检查、提交或部署。生产输出和全部静态详情覆盖由主任务验证。

## 温州物理行号修复

主任务后续审查发现温州归档共有 196 条数据行，物理行号是 2–197。`public/data/national-official/manifest.v1.json` 将来源 ID 标为 `zj-wz-20220826`、rowCount 为 196。

客户端原逻辑仅对浙江省稀疏 CSV 设原始序号上界，温州序号 197 因大于 rowCount 而不能加载。现增加来源物理行起点规则，温州为 2，普通来源为 1，末行按 `rowCount + start - 1` 计算；详情和索引共用相同范围。浙江省 CSV 仍按锁定原件的 1,147 个物理数据行处理。

公开输出检查器此前已按温州起始行为 2、上界按 196 条记录计算。本次将边界回归扩展到完整 196 行，验证物理行 2 和 197 接受，行 1 和 198 拒绝。客户端回归覆盖索引和详情物理行 197。

首轮新增客户端测试在实现前实际失败，确认行 197 被旧校验器拒绝。修复后执行温州专项测试 2 项通过，随后执行 facts/search/output TS 套件 47 项通过，0 项失败。

## 其他来源字段扩展

原件字段盘点发现南京来源的养老机构等级、内设医疗机构类型，潍坊来源的统计时间等字段不应误映射到已有语义。注册表和单测现增加 `grade`、`medicalFacilityType`、`statisticsAt`，分别显示“原表等级”“内设医疗机构类型”“统计时间”。新增测试先确认旧注册表因缺 key 与 label 失败，再执行 `rtk npx tsx --test tests/national-official-facts.test.ts`，5 项通过。builder 和来源解析器的公开详情投影仍在主任务处理中，完整投影覆盖待生产构建后检查。
