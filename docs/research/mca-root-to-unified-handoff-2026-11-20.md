# 省级列表原件到统一详情原件的交接（2026-11-20）

## 目标与边界

省级根码分页采集完成其**已观察范围**后，冻结当时全部已封存列表页的原始机构 ID 与来源页，再用既有串行双端点采集器补详情。此交接不清洗字段、不关联工商主体、不投影网站，也不宣称取得用户期望的 41,599 家或全国零遗漏。所有队列仍为 nationalComplete=false、snapshotVerified=false、publishable=false。

当前 root 控制器只在 stdout 写 observed_scope_exhausted，没有不可变的终态收据。站点分页的 total 和排序也不是冻结快照；已有多页 totalDrift。因此不在运行中的 root 旁启动守候 MCA Python 进程，也不把 observed_scope_exhausted 当作全国全量。先按下面可复核的离线门槛交接**已观察 ID**；无人值守自动启动须先补终态收据和故障测试。

## Source of Truth、接口和数据流

- 列表状态、来源和请求账本：scripts/run-mca-province-root-raw-v1.py、data/private/mca-institutions-2026-11-18/national-root-page-raw-v1/runs/、同一根下 hourly-request-budget.json。历史 rootraw-20261120-0001 仍为 blocked，须靠独立 recovery receipt 证明四页，不可改写原状态。
- 已观察页：32 个已验证省级根码的首屏、河南第 100/101 页探针、封存续页。计划上限由首屏及续页的最大 reportedTotal 决定；页长为 10。
- 私有队列：build-mca-root-detail-queue-v1.py 生成 root 快照；build-mca-unified-detail-queue-v1.py 合并旧地区、新地区、省根三路，按原始平台 ID 去重并保留来源页。每份快照有唯一 ID、队列 SHA 和收据。
- 详情：run-mca-unified-detail-auto-v1.py 复用共享 60 槽/滚动小时、冷却与互斥锁，逐家保存两个端点原文。sync-mca-newdata.py 只镜像已封存原件至用户指定 newdata，不向官网请求。

## 必须逐项通过的离线门槛

1. root 后台进程**实际退出**，核对本次日志末行 phase=observed_scope_exhausted、退出码 0。blocked、stopped、waiting_capacity、batch_limit_reached 或旧日志均不能交接；不得同时有另一 MCA 采集进程。
2. 没有采集进程时运行 root --check：必须有 32 个根码且 pendingRootFollowupPages=0。此入口重新核对每批 plan/status/receipt、原文 SHA、历史恢复证明及深页 gate。任何部分批次、缺页或损坏均停止。phase=ready 本身不代表 pending=0。
3. 汇总逐页 totalDrift、pageLengthIssue、重复原始 ID、首尾页和总量变化。totalDrift 必须记录在交接证据并保留补页入口；它不妨碍**已观察 ID**补详情，却不能当作全国完整。pageLengthIssue、请求错页或仍有计划页空缺须先复盘。
4. 用新 ID 建 rootqueue 快照并 verify；再建 unifiedqueue 快照并 verify。目标 ID 已存在时只可核验相同来源后复用，不得覆盖或把部分写入当完成。
5. 新统一快照先运行详情 --check，确认已有详情（包括此轮 11 家）被排除；再以新 prefix 串行运行。HTTP 403/429、冷却、签名、响应或原文 SHA 错误立即停，保留半成品。保持所有发布标志 false。

## 操作命令

仅在上述终态和门槛全部通过后，在项目根目录执行。YYYYMMDD-NNNN 和详情 prefix 必须替换为未使用的实际 ID；除最后一条外不发官网请求。

~~~powershell
python scripts/run-mca-province-root-raw-v1.py --check --batch-prefix rootraw-20261120 --gate-run-100 deepprobe-20261120-0002 --gate-run-101 deepprobe-20261120-0001
python scripts/build-mca-root-detail-queue-v1.py --build --snapshot-id rootqueue-YYYYMMDD-NNNN
python scripts/build-mca-root-detail-queue-v1.py --verify-snapshot rootqueue-YYYYMMDD-NNNN
python scripts/build-mca-unified-detail-queue-v1.py --build --root-snapshot-id rootqueue-YYYYMMDD-NNNN --snapshot-id unifiedqueue-YYYYMMDD-NNNN
python scripts/build-mca-unified-detail-queue-v1.py --verify-snapshot --snapshot-id unifiedqueue-YYYYMMDD-NNNN
python scripts/run-mca-unified-detail-auto-v1.py --check --snapshot-id unifiedqueue-YYYYMMDD-NNNN --batch-prefix unifieddetail-YYYYMMDD
python scripts/run-mca-unified-detail-auto-v1.py --run --snapshot-id unifiedqueue-YYYYMMDD-NNNN --batch-prefix unifieddetail-YYYYMMDD --max-batches 9999 --max-idle-seconds 86400
~~~

## 失败、恢复与验证

中途失败不改旧批次或原件。新队列若只写一部分，不复用同一 ID；先复盘，再用新 ID。root 扫完计划页也不证明零遗漏，因为 total 漂移且缺少稳定游标/快照；以后仍须补页和覆盖审计。本阶段只落交接方案，不修改运行中的采集器、启动新采集或假称全量。现有 root/队列/详情断网测试构成各模块行为证据；无人值守交接尚未实现，因此没有把任何自动启动测试冒充通过。
