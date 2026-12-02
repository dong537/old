# 全国平台首屏与详情交替采集设计（2026-11-19）

状态：2026-11-19 已实现未启用的单轮交替候选；未修改 Windows 任务或站点账本，未因本实现请求官网。现有生产 Stage 仍是 reviewed -0005 的 waiting 状态。是否启用以私有 `batch-runs/interleave-enable-20261119.json` 存在及其哈希为准；代码、测试通过不代表全国采集已开始。

## 目标与现状

目标是在全国地区首屏仍增长时，为已经由官方原始列表响应核验的机构 ID 获取 orgBaseDetail 和 yangLaoOrgDetail 两端点详情。每次只运行一个站点采集子进程，共用每小时 60 请求槽、至少 60 秒间隔、429 冷却和控制器/站点锁；异常保留现场，不补零、不跳过来源审计。早取的详情在最终固定 ID 队列建立后须以来源哈希核对并晋升，不另算全国机构数。

目前 run-mca-area-first-pages-auto.py 在整个 3,289 地区的多日循环里持有 controller_lock。run-mca-stage-handoff.py 等待这个长进程退出；观察阶段只在全部首屏完成后启动。新增 collect-mca-incremental-details.py 也要取得同一锁，所以不能与当前控制器并发；放置 stop 文件会使旧 Stage 标记 blocked，不能作为常规轮换方法。当前 -0005 失败的精确恢复链及原始脚本哈希也不允许运行中热改。

## 方案比较与选择

1. **采用：Stage 持单例锁，每次只运行一轮首屏＋详情。** 首屏控制器显式单批 yield，完整核对后返回 clean-yield 码 5；Stage 再串行运行增量详情，冻结不可变 checkpoint，写 waiting 并退出。下一次启动先重验 checkpoint 和启用文件 SHA，再把 Stage 写 running，随后才调用旧首屏恢复 verifier。首轮最多 1 地区/2 请求槽和 1 ID/6 请求槽；后续每轮最多 20 地区/20 槽与 12 ID/30 槽。站点锁、控制器锁、60 秒＋抖动及共享滚动小时 60 槽均未放宽。
2. 两个 Windows 任务加 stop 文件互相让路：现有 stop 语义是人工停机，Stage 将其视为失败；若改变它为成功则容易掩盖中断，故不采用。
3. 等 3,289 个首屏全完成再抓详情：改动最少，但无法提前补齐任何逐家详情，不满足本次早抓详情的目标。

## Source of Truth 与接口

- 首屏来源：national-area-tree-seeds-20261119.json、每区第一页的 rawBodyBase64 与 SHA-256，以及经重算完全一致的 national-area-first-pages-20261119/manifest.json。任何内容变化在新请求前阻断。
- 详情来源：national-incremental-details-20261119 的 sources/ID.json、两个 detail-checkpoints/ID/端点.json、details/ID.json 及每批冻结的来源队列。仅详情的两端点原始字节哈希均匹配、请求与响应 ID 一致才计为完成。
- 全站状态：collector.lock、batch-runs 的 controller_lock、hourly-request-budget.json、rate-limit.json、Stage 单例锁和 Windows 任务状态。单个状态文件写有 running 不等于进程仍存活；运维检查必须核对 Windows 进程父子链。
- 首屏控制器新增参数 yield-after-clean-batches=1；只在 child exitCode=1、error=null、rateLimited=false、status 与来源 manifest 全部核对通过时返回专用 clean-yield 码 5，并带 lastRunId/源 manifest SHA。已有完成返回 0，任何异常、stop、上限耗尽仍保持原语义。默认不改变现有连续模式。
- Stage 的一个轮次依序调用首屏控制器和增量详情采集器。首屏 clean-yield 后重新运行 resume_state 和缓存核验；详情 status 的成功码 0 表示当前已观察 ID 完成，干净部分码 1 允许下一轮继续，码 2 或 429 必须 blocked。详情每轮 max_ids=12、max_requests=30、interval=60、jitter=10；单端点断点继续占正常预算槽。
- Stage 等待滚动小时容量时不得持有 controller_lock 或 site lock。子进程仍须在发送请求前重新核对账本和冷却。两个采集阶段绝不使用并发线程；单个详情 ID 的两端点也串行。
- 一轮结束时若详情批次因共享小时预算耗尽且新增详情为 0，或首屏批次因预算耗尽且新增页为 0，Stage 必须等待账本给出的下一可用时点，不得紧密循环生成空批次。睡眠或下一次任务 tick 前保留 waiting 检查点；新请求仍需重新核对全站预算。

## 持久状态与失败恢复

Stage 为每轮创建不可变 interleave-checkpoints/NNNN.json，包含前一检查点 SHA、区域种子 SHA、最后首屏子批次 ID/状态 SHA、首屏 manifest SHA、详情子批次 ID/状态 SHA、详情来源队列 SHA、两阶段已完成计数、当前下一步和审计时间。共享 stage-handoff.status.json 只指向最后一个检查点及下一步，仍标记 nationalComplete=false、publishable=false。检查点创建和状态更新须在 Stage 单例锁下原子进行；再次进入时对整个链和对应文件逐一复验，不得只信最后状态。

每次启动子进程前先持久化 running 和目标 run ID；若进程意外死亡、调用超时、子状态不见、状态与退出码不一致或检查点断链，停止并人工审计，不自动跳过或重发。正常子批次结束先核对原始缓存和状态，写 waiting 检查点，再切下一子阶段。Stage 可在同一进程立即继续，不依赖下一小时 tick；若它在 waiting 后退出，下次 tick 从已验证的下一步接续。

现有 firstpage -0002→-0003 与 -0005→-0006 恢复链必须保留。两个 verify_reviewed_recovery 函数目前只接受后继存在时 Stage phase 为 running/finished/blocked；新 waiting 边界要仅在带有有效 interleave 检查点、对应恢复 SHA、stage=first-page-controller 时放行。不能直接把 waiting 加进允许集合。所有中间状态继续携带旧/新恢复凭证 SHA；-0006 再次异常依旧 blocked，不产生无界新凭证。

在当前 -0005 blocked 状态导入该模式需额外冻结 Stage/auto/增量脚本版本哈希并记录显式迁移凭证；先于恢复允许时间完成离线测试，确认没有活动进程后才用于新进程。不可把共享 fetcher 改版混进此迁移；它已被 recaptureImplementationSha256 固定，校时日志的未来迁移另行证明。若无法构造可信版本迁移，则先让原 -0006 链按原控制器运行，到清洁批次边界再停机并审计切换。

## 最小实施顺序与验收

1. 写首屏单批 yield 的 RED 测试：干净部分恰好一次子批次、完成 0、stop 3、错误 2、预算等待、恢复 -0006 的 SHA 链；实现后保持默认连续模式测试通过。只改 run-mca-area-first-pages-auto.py 与相邻测试。
2. 写 Stage 轮次/不可变检查点测试：首屏 → 增量详情严格顺序，独立锁无重叠、每次子状态与 manifest/队列哈希核对、阶段间崩溃可从 waiting 恢复、running 不自动重试、任一 429 或漂移 blocked。只改 run-mca-stage-handoff.py、新检查点模块与相邻测试。
3. 写 -0005 恢复链在 waiting 且检查点有效时的测试；原 -0002/-0005 离线凭证继续验证。观察阶段 first_ready 只等待，绝不提前启动后续分页。
4. 运行首屏、详情、Stage、Observed、校时、覆盖审计相关离线测试及 py_compile/diff --check。用临时目录和替身 HTTP 证明没有站点请求；实际进程边界核对两份 Windows 任务动作、IgnoreNew、P30D 上限及无存活采集进程后再启用。
5. 首次生产轮次限 1 个首屏批次和 1 个详情 ID；核对 rawBodyBase64/响应 SHA、来源页哈希、小时账本槽数、没有并发进程、未出现 429，再扩大至每轮最多 12 个 ID。实时监测若失败立即停止；不要清理失败状态或 rate-limit 文件。
6. 全部列表及四级区域完成后停止增量轮换，先调用 collect-mca-incremental-details.py 的 promote-to-final 离线入口；核对最终固定 ID 队列包含每个已增量抓取的 ID、来源页未漂移、双端点/单端点原字节无冲突，再启动正式 observed-details 控制器。发布仍需全国零遗漏、字段语义、隐私与再展示许可独立通过。

此设计只保证顺序、审计和提前获取部分详情；没有稳定游标/冻结快照时，不保证官网分页在长采集期间零遗漏。覆盖审计必须继续保持 zeroOmissionProven=false，直到独立证据支持。
