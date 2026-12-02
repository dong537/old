# MCA V3 首屏到后续阶段交接：离线审计（2026-11-20）

本报告只读核对本地脚本、测试和现有说明；没有访问官网，没有改运行中的 V3 脚本、私有缓存、请求账本或定时任务。目标是界定首屏完成后如何继续逐页、逐机构采集，不把“已观察”误报为“全国全量”。

## 现有能力和断点

- 已有后续链路：三级节点子级探测 → 四级 overlay 种子 → 四级首屏/小分区/大分区 → 原三级小分区/大分区后续页 → 增量详情回填和最终详情 → 私有归一化与无损导出。对应入口分别是 probe-mca-level3-children.py、build-mca-level4-overlay-seeds.py、collect-mca-level4-observed.py、run-mca-area-followup-auto.py、run-mca-observed-stage-handoff.py。
- V3 控制器只接受首屏子批次 exitCode=1 的“尚有首屏待抓”让出；当最后一批返回 exitCode=0 时会停在待审阻断，不会直接启用后续阶段。此时应核实终态首屏 manifest、原始文件、前序 V3 checkpoint 链和最终子批次状态，而不是把阻断当作站点错误或重建旧状态。
- 旧 observed 控制器的 first_ready() 和旧探针的 require_handoff_finished() 均只读取 batch-runs/stage-handoff.status.json，要求 phase=finished 且 firstPageExitCode=0。旧 stage/observed 状态仍是受审失败现场；即使 V3 首屏完成，直接启用旧入口也不能构成合格交接。
- 小分区模式只选首屏推断的 2–3 页，发现重复 ID、total/size 漂移、页长异常或区划树外代码即标为未核实。大分区模式观察 4+ 页，允许异常记录继续保存，但以“页已观察”而非“ID 集合完整”计进度。两者均不证明同一时点全国全量。

## 最小独立交接接口（拟实施，当前尚未编码）

1. 新建只读校验器生成一次性私有凭证，例如 batch-runs/v3-firstpages-to-observed.v1.json；不得编辑旧 stage-handoff.status.json、observed-stage-handoff.status.json 或 V3 状态。凭证只在 V3 子首屏终态 exitCode=0、error=null、rateLimited=false，首屏 manifest 的 allFirstPagesCached=true、completedAreaCount=seedCount，且逐页原始字节/哈希/请求参数重算通过时写入。若 V3 因终态完成而阻断，凭证仍须验证最后一个已完成 checkpoint 到终态首屏子批次的连续性；不接受凭当前 manifest 单独自证。
2. 凭证至少绑定：版本/范围、V3 恢复凭证 SHA、V3 实现 SHA、前序 checkpoint 链末 SHA、V3 状态及终态首屏子状态 SHA、官方树和三级种子 SHA、终态首屏 manifest SHA、首屏文件库存 SHA、地区种子数/完成数、终态批次 ID、生成时间，以及 nationalComplete=false、snapshotVerified=false、publishable=false。创建前后两次比对来源指纹，并使用独占写入；任一来源变化即失败。
3. 新的 observed-v3 入口先重算上述证据，再决定后续阶段，不沿用旧 main() 的状态写入。独立状态名和任务名，例如 observed-stage-v3.status.json；旧任务保持 Disabled。每个下游请求入口都要在共用站点锁和 60 次/小时账本下验证凭证及当前缓存没有漂移，失败即停止并保留原件。
4. 探针必须有新的版本化执行入口：旧 probe.run_batch() 内部硬编码调用 require_handoff_finished()，不能仅从外部“传入凭证”绕过。新入口可复用旧探针的纯函数（source_plan、scan_cache、prior_batch、checked_children）和限额/锁约束，但自行以 V3 凭证门禁替代旧状态门禁；不能 monkeypatch 旧模块或伪造旧 stage 完成状态。其余后续页采集器虽以首屏 manifest 为门禁，仍须由 observed-v3 控制器在启动前校验 V3 凭证与来源指纹。
5. 先用离线 fixture 验证终态/非终态、子批次 0/1/2、来源漂移、缺原文、重复页、账本不合规、旧 blocked 状态保留、双调度器互斥、断电后未知请求；随后人工灰度一个有界探针批次。任何 403、429、业务错误、未知请求结果均阻断，不自动重试或切换 IP。

## 后续阶段与验收

三级探针完成后才能判断四级节点数；有码四级节点进入独立 overlay，无码节点单列缺口。原三级首屏与四级页均需做后续页审计，再合并机构 ID 的所有来源页与详情队列。父级直挂记录、兄弟交集、跨页重复及 offset 漂移需逐区隔离对账；服务端没有已验证的稳定游标/冻结快照时，页码收齐也不能断言零遗漏。详情当前仅有两个已识别端点，尚未证明覆盖网页全部字段；公开页面还需字段语义、许可与隐私复核。

离线验证：2026-11-20 运行 python -m unittest tests.test_mca_area_followup_pages tests.test_mca_area_followup_auto tests.test_mca_level4_collection tests.test_mca_list_coverage -q，53 项通过。该结果只验证既有离线逻辑，不表示上述新交接接口已实现或官网稳定可抓。
