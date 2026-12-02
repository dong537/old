# 省级原文首批 RuntimeProbeError 受限恢复（2026-11-20）

## 目标、证据与不变量

rootraw-20261120-0001 原批次保留 blocked，不改 plan/status/四页原文，也不在该目录补造普通 receipt。其状态记录 2026-11-20 10:21:27–10:26:48 UTC、4 个 page=2、5 个共享槽、errorType=RuntimeProbeError；第 5 页无原文。四页的请求身份、HTTP/业务码、页码、原文 SHA、首屏锚点和状态观察均已只读核对。河北 total 2138→2137、山西 952→953 是已记录的漂移。

共享 hourly-request-budget.json 在该时间窗有恰好五个槽位；四个已存 POST 的 requestedAt 与后四槽只差毫秒。第一槽是校时 HEAD 的**时序与源码推断**，账本本身没有 HTTP 方法字段。账本原始字节已在无官网请求时冻结到 national-root-page-raw-v1/recoveries/rootraw-20261120-0001/ledger-snapshot.json，SHA-256 为 f97b5567c93f7d52977198fdbb9dffc9ef50f22d1b09e3073706266ccaff9bad。

原 status 和灰度日志只记录异常类型，未记录 probeStage/probeReason；不能把当次错误归因于任务查询、进程查询、超时或真实并发。第四页写入到 blocked 状态之间约 3.1 秒，与 15 秒单阶段 timeout 不符，但这只排除该次完整 15 秒等待的可能。当前任务全为 Disabled、当前无匹配采集进程，是事后状态，不证明事故时状态。

## Source of Truth、接口与恢复流

- 原 batch 的 plan/status/四页文件 SHA 固定在恢复入口中，任何字节漂移即拒绝。恢复收据只放在独立 recoveries/rootraw-20261120-0001/receipt.json，并绑定冻结账本 SHA、五个时间戳、四页相应 SHA、计划与状态 SHA、已完成前缀、剩余六项及未知的原 probeStage/probeReason=null。
- 离线 attest-recovery 先验根码种子、相邻 page100/101 探针、原 batch 精确身份与四个 wrapper 原文字节、status 逐页摘要、被禁用的任务和五槽账本时序；只写新的恢复收据。verify_recovery(root) 逐次重新验原件和收据，返回 filesSha256、completedPages、remainingPages 与 receiptSha256，供采集续传及详情队列引用。
- RAW.scan_runs 仅对这一个 run ID 在独立 recovery receipt 已验真时接受 blocked 的四个已完成页面；其他 blocked/running/缺 receipt 一律阻断。新 run ID rootraw-20261120-0002 先补旧 plan 剩余六页，之后才按正常省级缺页规划；旧四页绝不重抓。既有全站账本、三锁、60–70 秒与 429 冷却不变。
- 新的本地运行时检查对 tasks/processes 的 timeout、command_failed、invalid_json 最多立即重查一次，且不会重发任何官网请求。每次失败的白名单 stage/reason 记入新批 status 的 probeFailures；最后一次失败另记 probeStage/probeReason。collector_process_present、task_not_disabled、command_line_unavailable 等不重试，直接阻断。若异常在 run 文件创建前发生，CLI 输出同样的白名单 stage/reason；未识别值归 unknown，不输出命令行。

## 失败、回滚与验证

冻结账本若 SHA 或五槽归属不符、原四页任一 SHA/响应/请求身份不符、原 status 不再 blocked/4页/5槽、原计划不是十项既定前缀，恢复收据不得生成。收据一旦存在不得覆盖；只读复核可以重复。后续批次异常不回写旧 blocked 目录；停用新控制器或创建 stop 文件即可回退，所有原件保留。新详情队列须通过 RAW.verify_recovery(root) 读取四页的文件 SHA，不能期望旧 blocked run 有普通 receipt。

断网测试需覆盖真实数据只读冻结核验、原文或账本篡改拒绝、只复用旧四页、六页剩余批的唯一 ID、运行时本地瞬态单次重查与非瞬态不重查、诊断白名单入新 status。任何网站请求仅由主执行者在恢复收据与测试验收后发起；本阶段不启动采集。
