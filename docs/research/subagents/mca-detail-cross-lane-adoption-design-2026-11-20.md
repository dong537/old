# MCA 详情跨队列归属：单 ID 核销方案（2026-11-20）

## 范围和结论

本研究只核对本地封存证据，不请求全国养老服务信息平台，也不改正在运行的地区页扫描器、详情调度器或镜像器。以下数量是本轮快照；继续扫描后必须重新只读计算，不能把它们当成全国机构总数。

山东 370500、370600、370700、370800、370900 五个 live2 首屏各有 10 行，合计 **50 个不重复机构 ID**。这 50 个 ID 都进入了旧首屏详情队列，使旧队列由 1,956 增为 2,006；本轮只读核对时，旧详情实际完成 85、待完成 1,921。旧详情封存 run 与这 50 个 ID 没有交集。新页详情批次 newpage-20261120-151243 已经完成其中 **1 个** ID 2f2bbd6ad4d7d7f70a3370b15889cf7c（370900000000 第 1 页）；另 **49 个**仍应由旧队列采集。已采详情的原件归属应留在新页 run，旧队列仅登记“经核验从另一队列取得”，不得再发详情请求，也不得伪造一条旧 run 完成记录。

## Source of Truth 和证据

- 机构 ID 必须保持原始字符串；一条列表页观察与一条详情完成分开计数。旧首屏 manifest、地区页的原始列表文件、各自收据和原件是来源权威；新页详情的 plan.json、status.json、run/item 收据、source.json、两个端点 checkpoint、合成详情和共享请求账本是这一条详情的权威。跨队列核销单只能引用原件，不能替换它。
- 新页 run 的 phase=finished、completedIds 仅含上述 ID、requestsThisRun=3、maxIds=1、maxRequests=6。run 收据与文件清单吻合，现有 CORE.verify_item 对冻结单项来源验收通过。run 收据 SHA-256 为 ed1c6cbdaf6b95f80c3b3936432356f8d8a721e69359e5c2b2e4ce3f92a2e80f；item 收据 SHA-256 为 bc17485af6e0bea20fb00b4a3c0e8cc5cdac2fbfd621d27ebe0a01b003135ee8；合成详情原件 SHA-256 为 78fd64430a9341c4fd1802925d2aea98f62450309a45335a80f8f8d93b0f3c93。实现时仍须重新逐字节验收端点、原始响应、ID、时间窗和三个请求槽，不能只凭摘要采纳。
- 冻结计划写有旧详情队列的 legacySourceInventorySha256=b53fa527ae22c708a2e4b1a438f64a420079110c08517cad491ac4a96fddc0f6。从当前旧队列剔除上述 50 个新首屏 ID 后，可重建 1,956 项 inventory，SHA 与冻结值相同。冻结计划的旧首屏 manifest SHA 是 577655f0385ad6580fb20906dcfbe2984e91f77628093ec0886d974e40ac26d6，但本轮**未找到旧 manifest 的原始字节**，无法重新哈希验证该历史 manifest；不能写成“旧 manifest 原件已复验”。
- run-mca-newpage-detail-collection.py 的 _verify_run() 把历史 plan 的旧 manifest SHA、旧 inventory SHA、候选 source 集合与**当前** checked_queue() 比较。旧首屏单调增加 50 个 ID 后，这些动态值改变、已采 ID 又不在当前“旧队列之外”的新候选里，所以历史 run 的只读检查被阻断。这是历史验收耦合当前候选快照的问题，并非本轮已证明的原详情损坏。run-mca-detail-collection.py:inspect() 的完成集合目前只看旧历史与旧 run，不看新页 run；若不核销，会重抓该 ID。运行中的 area-20261120-live2-f0002 尚未封存时也会先阻断新页全局 --check，不能把该中间态当作最终验证结果。

## 一次性跨队列核销设计

1. **先修历史新页验收，不更改原件。** 对封存 run 使用 plan 冻结的 selectedItems、selectedItemsSha256、当时来源页路径与文件/响应 SHA、run/item 收据及请求账本验收；允许后续列表页只新增观察。当前队列只用于确认来源仍存在、同一 ID/页元组没有变异，以及没有出现额外冲突，不能要求当前 inventory SHA 等于旧计划。原来源页若消失、ID 不在原始响应、页字段或哈希不符，立即拒绝。旧 manifest 历史原字节缺失的证据缺口须保留显式标志，不通过重算新 manifest 掩盖。
2. **固定核销对象。** 私有核销收据绑定这一组精确键：institutionId=2f2bbd6ad4d7d7f70a3370b15889cf7c、fromRunId=newpage-20261120-151243、原来源页 areaCode=370900000000/pageNumber=1、storedFileSha256=30ad296e59c398c919507ae1d0449b8052211df1647d033a5f3b7ac3e5ee1e9c、原响应 SHA=be2f6437cd57b041b6093a2b073feb47cd2f9be7199ca1d0512381b3b18880c4，并引用冻结 plan、run/item 收据及详情原件 SHA。字段值必须由原文件重新读取，不能凭文档常量直接写入。收据应有 schemaVersion、kind、核销时间、旧队列当前 ID/source 摘要和三个 false 发布标志；目录和写入采用现有私有路径安全、独占锁与原子落盘约定。
3. **旧详情调度只消费核销结果。** 在旧 inspect() 的旧历史完成和旧 run 完成以外，读入且重新验收这一个跨队列收据，将该 ID 并入“已取得详情”集合。先检查 ID 确在旧队列且来源仍匹配，再检查它不在旧历史/旧 run，也未被另一核销单采用；交集非空即失败。旧 run 的完成数与跨队列采用数分别报告，最终待采数按两者去重并集计算。新页 run 保留独立来源和请求槽，旧队列不记新请求槽。
4. **串行交接。** 只有地区页 run 已封存、相关 sidecar 校验通过且所有 MCA 请求进程静默后，持有现有 stage/tree/site 锁进行一次性核销；先只读复验两队列、run 和 SHA，原子写收据，再重新运行两入口的只读检查。若任一环节失败，保留原件及失败证据，旧队列不跳过该 ID；切勿在失败时“先跳过后补收据”。核销成功后该 ID 不再被选入旧详情请求，其他 49 个按原队列和共享限额继续。

建议把封存 run 验收与调度时的候选选择解耦：verify_frozen_run(plan, originals, receipts) 负责历史事实，checked_queue(now) 负责当前新任务，verify_adoption(frozen_run, legacy_item, receipt) 负责跨队列不变量。不要仅靠扩大当前候选过滤器、硬编码完成 ID 或直接复制详情到旧缓存来消除报错。镜像器应消费已经验收的历史 run，而不因单调增长的当前候选 SHA 拒绝已封存原件。

## 测试与验收门槛

- 断网 fixture 重现旧队列从 1,956 增至 2,006、历史新页 ID 转入旧队列：冻结 run 仍可验收；旧队列将其计作跨队列采用，实际旧 run 完成数不增加，也不调用 transport；另外 49 个仍待采。
- 原页面/响应/收据/合成详情任一字节漂移、ID 或来源页身份变化、计划与来源不一致、冻结 run 未完成、请求槽不符时拒绝核销；新增非白名单重叠或第二个被采用 ID 时拒绝，而非悄悄扩展例外。
- 同一 ID 在旧历史、旧 run 或第二张核销单中已完成时拒绝双计；新增地区页正常单调增长不使原历史 run 失效，但原有来源丢失或变异必须失败。
- 测试镜像器只在已验收的封存批次推进 sidecar；进行 py_compile、相关 unittest、git diff --check、只读 --verify-run/--check，最后核对实际进程、终态收据和请求账本。仅通过 --check 不等于已发起或完成采集。

本研究没有改采集代码、没有执行上述核销，也没有向官网发请求。旧 manifest 历史原字节缺失是当前证据链的明确限制；在获得该原件前不得宣称历史 manifest 已被密码学复核，更不能据此宣布全国采集完成或数据可以公开投影。

## 实施补记（同日，离线修复）

后续按本方案修改了 scripts/run-mca-newpage-detail-collection.py 与 scripts/run-mca-detail-collection.py。前者将历史批次的冻结来源验证与当前新候选选择分开，已转入旧队列的来源从当前已核验的 overlapObservations 找回；当前新候选的完成数只统计仍属该候选集的 ID，并单列历史完成数。后者新增一次性私有核销收据、重验新页批次及原列表页的只读路径，将核销 ID 与旧历史/旧 run 完成集做冲突检查，再用于旧队列选取。生产核销被固定为上述唯一 ID/run 及冻结 SHA；其他 ID 不自动核销。收据明确写 historicalLegacyManifestOriginalRehashed=false，不把原字节缺失伪装成验收完成。没有改 area scanner、sync-mca-newdata.py 或公开字段。

生产只读证据函数在本地对旧队列 2,006 ID、上述唯一新页批次、原列表页和冻结 SHA 验收通过；并未因此修改运行中扫描器或请求官网。生产核销落盘需等待 MCA 采集进程静默，然后执行：

    python -B scripts/run-mca-detail-collection.py --adopt-newpage --run-id newpage-20261120-151243 --institution-id 2f2bbd6ad4d7d7f70a3370b15889cf7c

随后应只读检查旧队列的 crossLaneAdoptedIds=1、原旧 run 完成数未被伪增，以及新页批次仍通过冻结原件验收。若扫描进程仍活跃，入口应拒绝核销，不能绕过运行时闸门。断网测试在实现后完成：新页详情 13/13、旧详情 17/17；镜像相关定向测试 7/7；三份变更 Python 文件 AST 解析通过。项目目录当前没有 Git 元数据，无法运行 git diff --check；交付者需在具备版本控制的工作区核对 diff。以上补记不改变前文作为“实施前研究”的历史描述。

## 生产核销后的二次边界

生产核销已由主 Agent 落盘，旧详情只读统计成为 2,006/86/1,920，crossLaneAdoptedIds=1。随后新页详情全局检查仍 blocked 的持久原因不是核销收据失效：已核销的 370900 第 1 页同时存在旧首屏文件与隔离采集文件。地区页 scan_runs 对这对已核销重叠保留旧首屏作为 source=legacy；handoff_preview 只汇总 source 非 legacy 的页，于是该 ID 从当前 newCandidates 和 overlapObservations 均消失。新页 inspect 验历史 run 时从当前候选找不到冻结来源，触发 frozen candidate source differs。断网 fixture 先复现该异常，再将新页历史验证收窄为：当前仍可见来源时逐字段比对；来源已不在当前候选时，只有旧队列跨通道收据重新验收通过、且收据指向**同一冻结 run** 的 ID 可继续用原新页批次收据与原列表页验收。无收据、额外 run 冒用收据或现有来源字段漂移均拒绝。未更改地区扫描器、同步器或公开投影，也未发官网请求；旧详情模块仅增加已验收收据 ID→run 映射的可选只读返回形式，原默认集合接口不变。

另有独立的暂态阻断：后续新启动的 rawarea-20261120-0001 当时处于 running 且尚无 receipt；地区页 scan_runs 对未封存 run 一律拒绝。因此在它终态之前，不能用生产新页 --check 的 blocked 推断上述持久修复失效；应先核对该地区 run 收据，再做只读端到端验证。

二次修复后断网回归：新页详情 14/14、旧详情 17/17、独立镜像 6/6；变更 Python 文件 AST 解析通过。没有运行生产 MCA --check、--run 或发官网请求。上述最初的 blocked/RuntimeError 与历史来源验收边界一致；当新的地区 run 缺 receipt 时，另会先出现缺文件的暂态阻断，须区分两者。
