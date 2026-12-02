# MCA V3 最终首屏批次独立控制器设计（2026-11-20）

## 目标与边界

最终一轮从 V3 干净的 waiting 边界出发，采完尚余的 1–20 个地区首屏，保留每个原始响应和共享请求账本，并用单独的终态审计证明 3,289/3,289 个首屏已落盘。它不修改任何 V3 五个冻结脚本、旧 V1/V2/V3 状态、旧 blocked handoff、既有首屏/详情原件，不启动三级探测或公开站点投影。当前阶段仅写代码与离线测试；真实执行须等首屏剩余 1–20 个且调度已停。

## Source of Truth 与接口

官方地区种子、地区树及首屏原始文件是数据原件；V3 checkpoint 链和一次性 boundary attestation 是可信交接凭证；共享 ledger、冷却文件与独占锁是访问边界。预检模块 verify-mca-v3-observed-preflight.py 应提供只读 verify_armed_boundary(root, runtime) 接口，返回已武装凭证及其 SHA，复核 V3 waiting、实施 SHA、旧状态字节、源/manifest/checkpoint、禁用的调度任务、无采集进程、尚未出现最终批次状态。此接口未提供前，控制器不得发站点请求。

独立控制器 scripts/run-mca-final-firstpage-v1.py 已在 batch-runs/final-firstpage-v1.status.json 留存自身状态：running → awaiting_final_audit → finished，或异常转 blocked；干净的请求容量耗尽为 capacity_yield，仍未完成。首次状态用独占创建，随后原子替换；从不删除重建。只有状态尚不存在、边界凭证通过且最终批次 ID 未使用时才执行一次。下一批 ID、待补代码和 SHA 均取自凭证，不由命令行改写。命令默认只读 inspect；--run-final 才可能请求官网；--finalize 是另一次离线核验，绝不启动下游。

## 请求与终态数据流

1. 在 V3 定时任务 Disabled、无相关采集进程的静止点，由既有 arm_boundary 生成只读来源的交接凭证。控制器在 controller 锁及共享站点锁内再次调用 verify_armed_boundary，固定凭证 SHA 与待补地区数，然后写 running 状态。
2. 控制器持续持有 controller→site 两把锁，从 verify_armed_boundary 到全部请求及后验 SHA 复核；不能在预检与请求之间释放站点锁。冻结的旧 run_batch 会自己取得站点锁，故新建只供本控制器调用的 collect-mca-final-firstpage-locked-v1.py，复用旧代码的种子/缓存/页面校验与同一 FETCHER/账本，但不再二次加锁。其参数 max_areas=待补地区数、max_requests=60、interval=60、jitter=10。ServerClock TTL 为 300 秒，成功 POST 的 Date 不一定续时；20 页可能产生多次 HEAD，并可能在长 pacing 后再次校时。本批 60 是上限，不是目标速率；滚动每小时 60 次账本与 429 冷却继续约束，不加并发和重试。控制器与旧 V3 不能同时启用。
3. 若子批次 exitCode=0 且无错误、无限流，控制器仅转 awaiting_final_audit，不立即标记完成；成功至少要求本批请求计数不小于本批新增页数。干净 exitCode=1 归类 capacity_yield，保留现场并要求单独设计继续凭证，不冒充官网失败或自动重发；exitCode=2、429、意外异常立即 blocked。单页已经落盘但 status 不完整时也不重发。控制器在同一进程调用受锁采集循环，不使用可能在 60 个请求槽的正常节奏中提前杀进程的 3,600 秒 subprocess timeout。
4. 另一次离线 finalize 按 controller→site 锁顺序持锁调用预检模块的 check_final，重新扫描 3,289 个首屏及 SHA，验证当前 V3 waiting、旧状态不变、最终批次结果、manifest 与 ID 来源；写 proof 前复读终态 manifest SHA，再在新路径写终态 proof，控制器置 finished。check_final 失败保持 awaiting_final_audit 供人工审查，不触发官网请求或下游任务。后续三级探测在任何请求前还须调用本控制器的只读 verify_finished：它同时核对 finished 状态、proof 的规范字节/SHA、状态变更链与 check_final 全量结果，返回 finalStatusSha256 和 terminalProofSha256；未 finalize 不能通过。

## 失败、回滚、验证

预检无效、任务未禁用、旧状态或 SHA 漂移、下批 ID 已占、账本无效、HTTP/业务失败、429、网络中断、部分保存、镜像同步失败，都保留原始状态和文件并中止；无自动重启、无清账本、无切换 IP。冻结传输层的错误诊断使用固定私有根目录，默认网络 runner 因此拒绝替代 root。控制器记录运行前后的共享账本 SHA；声明有请求但账本字节未改变时阻断。回滚只能停止新控制器并审计，不能抹去已经发出的请求。测试使用临时目录和假 runner，覆盖 exitCode 0/1/2、20 页多次校时的请求预算、请求间隔、部分保存、429、凭证/源 SHA 漂移、旧状态字节保持、未 finalize 探测阻断和重复执行拒绝。实际灰度后再复验源文件、private newdata 镜像和当前队列；首屏终态不代表后续分页、四级地区、全部详情或可公开上线。
