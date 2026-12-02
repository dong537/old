# MCA 增量详情提升基线设计（2026-11-19）

## 目标与范围

当已观察列表及其分页队列冻结后，把此前交替采集得到的详情端点缓存提升至正式详情目录，并使正式详情控制器将这些已审缓存作为显式起始计数。正式第一批只为剩余 ID 发请求；不得重抓已有端点、伪造请求批次或放松响应/来源检查。

适用对象为 `national-incremental-details-20261119` 到 `national-observed-details-20261119` 的桥接。全国覆盖是否完整、数据清洗、前端字段变更和发布资格不属于本设计。

## 现场证据与实现边界

- `collect-mca-incremental-details.py:332-424` 的 `promote_to_final()` 已在共享 controller/site 锁内重建固定详情队列，重验增量来源绑定、逐端点原始 HTTP 字节、响应 ID 和目的端冲突，并复制完整详情及合法单端点 checkpoint。它只在增量目录生成 `promotion-final-manifest.json`，没有建立正式批次状态。
- `collect-mca-observed-details.py:270-304` 的 `scan_detail_cache()` 能独立验证正式目录里的完整详情和逐端点原件；`run_batch()` 从 `len(scan_detail_cache(...))` 起步并跳过完整 ID，也能在 `collect_detail()` 中复用已有单端点 checkpoint。
- `run-mca-observed-details-auto.py:92-115` 的 `resume_state()` 只从连续真实网络 status 文件恢复。无 status 时返回空链。
- 同文件 `preflight()` 可审固定来源队列和既存 cache。Observed 的 `detail_stage()` 在 373-374 行拒绝“有缓存、无批次链”。因此把 promotion 简单插在详情命令前仍会阻断。
- `collect-mca-level4-observed.py` 是另一条独立详情队列，前置要求普通 observed-detail 完成；本设计不把普通详情增量缓存混进四级地区详情缓存。
- 当前 interleave enable 的 `INTERLEAVE_SCRIPTS` 固定了 stage、first-page、Fetcher、incremental、detail cache scanner 和同步器的 SHA。不能改动这些脚本或现有凭证。

## Source of Truth 与数据流

普通列表分页队列固定后，其 `sourceInventorySha256` 是详情批次的来源锚点。增量目录中的 source binding 证明 ID 来自哪一条已审首屏；每个 endpoint checkpoint 的 Base64 原始响应及 `responseSha256` 是已抓字段的权威证据。正式详情目录是提升缓存的目标，新的离线 `promotion-baseline.v1.json` 只证明哪些缓存可作为正式批次链的初始完成数，不代表网络批次。

调用顺序：完整列表和四级目录页链 → 离线提升增量详情端点 → 构建并验证提升基线 → 正式 detail controller 根据基线恢复既有完成数 → 真实 bounded batch status 从该计数继续 → 后续 batch 仍按 source SHA 和 count 递增验证。全过程沿用单一 site lock、controller lock、小时 60 槽账本、至少 60 秒间隔和既有 429 冷却。

## 模块与接口

1. 新增 `scripts/build-mca-detail-promotion-baseline.py`。提供只读 `--check` 与显式 `--apply`。`--apply` 在 fixed queue 已完整时调用现有 `promote_to_final()`，之后独立重建固定队列、扫描目标和增量缓存，检查 promoted report，并以排它创建写入 `national-observed-details-20261119/promotion-baseline.v1.json`。目标文件已存在时仅做完全复验，绝不覆盖。
2. 基线绑定普通 source seed、first/followup/large manifests、可选 level-four seed、最终 `sourceInventorySha256`、总 ID 数、增量 promotion report SHA、增量 manifest SHA，以及逐 ID 的 source binding SHA、每个已提升 endpoint checkpoint SHA 和完整 detail envelope SHA。只纳入经固定队列来源匹配的 IDs。完整详情 ID 数作为初始 completed count；单端点 checkpoint 列为已完成端点，但不冒充完整 ID。
3. 只修改非冻结的 `run-mca-observed-details-auto.py`：`resume_state()` 接受可选基线。没有网络 status 时从验证过的基线返回 `(next=1, complete=(count==total), sourceSha, total, completedCount)`；存在真实 status 时，以基线计数作为第一条真实批次的前驱，校验首批 `newlySavedDetails == child.completedDetailCount - baseline.completedDetailCount`，后续继续校验连续 run id、来源 SHA 和数量单调递增。
4. 只修改非冻结的 `run-mca-observed-stage-handoff.py`：在 `observed-details` 前增加离线 `detail-promotion` 子阶段。若没有任何增量 checkpoint 则跳过；若已有正式真实 batch chain 则不建新基线；若增量数据存在、链不存在且基线不存在，则运行新工具 `--apply`。下一 tick 重新核对基线、队列和缓存后才进入正式采集。该阶段不得请求 MCA 网络。

`promotion-baseline.v1.json` 不是 collector status：不分配 `detail-...` run ID，不带请求数或成功退出码，不写进 `batch-runs`，不修改旧 child status。它只作为正式链首个真实批次的本地、离线前驱。

## 不变量与失败语义

- 基线仅对完全冻结的正式队列有效。列表 manifest 或 descendant overlay 变化即拒绝，不自动扩展基线。
- 基线中的每个 source binding 必须仍与固定详情队列某个首屏来源相符；每个 checkpoint 都重新验证 endpoint、请求 ID、响应 ID、HTTP 原始字节、sha256 和对应详情 envelope。
- 基线覆盖的是建立时已提升的端点。基线建立后新增的 checkpoint/detail 只能由之后通过审计的真实批次产生；复验基线允许额外缓存，但不能改变基线记录的原件。
- 正式第一条真实 status 之前计数必须等于基线完成数；之后每批完成计数差必须等于 `newlySavedDetails`。任何缺 status、序号跳跃、缓存回退/增加不符、来源漂移、限流或错误都阻断，不回退到空链。
- 基线若已全部完成 (`completed == total`)，controller 可在预检后直接报告本地队列完成，不应生成伪造的空网络 batch。
- 冲突、重复 ID 目标文件冲突、损坏或半写文件均保留现场并 blocked；不删缓存、不改小时账本、不自动重试网络。
- 若基线创建时崩溃，排它临时文件不作为有效证据；下一次只读检查阻断，由人工审计临时文件归属后处理。

## TDD 与验证

新工具和两处非冻结 controller 变更均先建立 RED 行为测试。测试必须使用临时 fixture，不调用生产 `promote_to_final()`、不触碰 `data/private`、不访问官网。

- 创建基线时，完整双端点与合法单端点缓存均按原字节引用；双端点计入 completed，单端点保留用于续抓但不计 completed。
- 基线重复 `--check` / `--apply` 幂等，已存在的基线字节不改变；目标冲突、缺来源绑定、端点哈希错误、响应 ID 错误或队列来源 SHA 漂移时零写入。
- 基线被篡改、所引用原件被改、promotion report 被改、出现没有基线链接的裸缓存时，正式 preflight/resume blocked，child/network 调用数为零。
- 无 status 的有效未完成基线返回第一真实 batch 序号 1 和基线 completed count；首个 status 的差额须等于其 `newlySavedDetails`。篡改 count 或首批增量时拒绝。
- 有效已全完成基线直接完成，无 synthetic run-id/status；空基线仍从普通首批开始。
- stage 顺序测试确认 `detail-promotion` 在 `observed-details` 之前，基线有效/旧链有效/增量为空时不多运行工具。
- 运行 `tests.test_mca_incremental_details`、`tests.test_mca_observed_details_auto`、`tests.test_mca_observed_stage_handoff` 和新增的 baseline suite，再运行 MCA 全离线测试。

## 发布与迁移门槛

实际改动仅在 Observed Windows task 停用并确认无存活 Observed/controller/detail 子进程、主 interleave 位于 clean waiting 边界后进行。当前 detail cache scanner、Fetcher、incremental collector、Stage interleave、其凭证及生产数据均保持原字节。修改 auto/stage 两个非冻结脚本后，重跑所有相关离线回归，重新计算当前凭证声明的脚本 SHA 并确认它们没有改变。实际启用 promotion 只能由受审 stage 在最终列表队列冻结后离线执行；本设计阶段不执行生产 promotion，也不发请求。
