# 已观察 MCA 详情队列的低频续采调度器

日期：2026-11-20。此方案仅针对已经由本地官方首屏原件构成的 observed ID 队列，不声称全国全量。调度器只完成代码和断网测试；实际启动前必须重新确认所有 live run 已终态、独立核验并镜像，不能凭本文件中的时间快照放行。

## 目标与边界

- 使用唯一 scheduler run ID，在指定总批数内串行继续详情采集；单批最多 20 家、60 个共享请求槽，默认保守值为 5 家、30 槽。成功批次后离线同步 newdata 的独立 detail-collection sidecar，并核对快照 SHA 与旧根 latest 不变。
- core.check 的已观察队列、完整数量、共享小时账本与冷却状态为运行权威；core.run_batch 负责运行态检查、三锁、原始响应、逐家收据、请求节奏与错误封存。调度器不得直接发 HTTP、修改账本或清理冷却。
- 私有 scheduler 状态只记录调度进度和审计哈希，不代替 core 收据。newdata sidecar 是原始字节镜像，不作为当前在营、价格、空床或公开详情的权威来源。所有发布标志固定 false。

## 数据流与接口

入口为独立 scripts/run-mca-detail-observed-auto.py；CLI 必填 scheduler-run-id，max-batches 默认 1 且可显式设置，可设单批 max-ids、max-requests，上限分别为 20 和 60。ID 限制为带日期和短后缀的安全字符串，子 run ID 使用该 ID 加四位顺序号，不复用。状态原子写入 data/private/mca-detail-collection/schedulers/<scheduler-run-id>/status.json，初次目录独占创建；不同 scheduler 运行以独立控制锁串行化。

每轮路径为：只读 core.quiet_runtime 与 core.check → 核对队列 sourceInventorySha256、现有 sidecar 已收录的全部逐家 receipt 与封存证明、已完成数 → 不足 6 槽时仅本地等待 60 秒并重查一次 → core.run_batch → core.verify_run 和状态/新增量核对 → 离线执行 sync-mca-newdata.py --committed-details 与 --verify-committed-details → 核对两者快照 SHA、旧根 latest 哈希，并重新审计新子批 receipt 已进入 sidecar → 原子登记子批和镜像 SHA → 批间等待 300 秒。同步子进程失败时只记录对应开关与退出码，不记录响应正文或联系人。每次网络请求仅在 core.run_batch 的既有受控路径中发生。

状态阶段为 running、waiting_capacity、observed_queue_exhausted、batch_limit_reached、blocked、interrupted。observed_queue_exhausted 只表示此时固定来源队列的 pendingIds=0，始终保留 nationalComplete=false、snapshotVerified=false、publishable=false。状态使用 UTC 时间、字符串 ID 与整数计数；错误只写类型和可审计原因，不写回包正文或联系人。

## 失败与验证

- 启动前要求无 MCA 采集进程、所有既有任务 Disabled，且 core.check 能完整验旧 run；当前 live run 必须使启动在创建 scheduler 状态前失败。运行中被别的进程改变来源或已完成计数也立即阻断。
- core 返回 blocked、HTTP 403/429、源漂移、收据不完整或离线镜像 SHA 不一致时停止并将 scheduler 状态原子标为 blocked。不自动重试失败批、不复用 run ID、不清除冷却；保留现场供人工审查。容量不足仅等待，不消耗新子批 ID。
- 每个 scheduler ID 只允许一次启动；中断或进程崩溃后先审计 child run、共享账本和 sidecar，再用新的 ID 续采。无自动迁移；回滚是停止调度器并保留不可变证据，不能删除子批或源文件。
- 断网单测通过临时私有根和假 core 验证阻断 live、等待与重查、批次上限、成功镜像顺序、SHA 漂移、blocked 停止、原子状态及不复用 ID。上线前需重跑测试/编译/静态检查，并在真实运行前由人工复审当时的 Windows 运行态和只读 core.check；本次不启动真实调度器。

## 启动门槛与批间公平性补充

启动前先由核心探针拒绝其他采集进程和未终态 run，再只读校验 newdata sidecar 中所有已提交逐家 receipt 与独立封存证明的集合，必须和当前采集 run 的核心验证结果逐项一致。当前 live run 终态且已完成独立验收、同步之前，此门槛不会放行。它只检查私有证据，不把业务页面或全国覆盖视为已完成。

Windows 运行态探针会把调度脚本自身视作采集进程；它在调用 core.run_batch 时仅因同一进程被忽略。其他列表采集在调度器进程存在期间仍会被探针拦住，即使三锁在批间已释放。因此 CLI 默认每次只跑一批，建议需穿插列表采集时保持 max-batches=1，下一次使用全新 scheduler ID。多批只适用于事先安排的详情独占窗口；批间 300 秒不是列表采集可进入的窗口。容量不足仅本地等待 60 秒并重新只读检查一次，仍不足则终止为 waiting_capacity、退出码 3，不长期占住运行态；另起新 ID 前须检查现场。任何模式都不自动清理冷却。
