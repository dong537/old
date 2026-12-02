# MCA 后续分页与详情接续审计（2026-11-19）

**审计报告，尚未实施恢复。** 本报告仅记录本地只读证据与最小修复设计；没有修改代码、任务、状态、账本、缓存或凭证，没有请求官方网站。当前主采集正在执行首屏与增量详情交替轮次，本报告所述两项后续阻塞不影响该增量采集，但尚不能保证全国自动全链完成。

## 1. 范围与证据口径

项目：`C:/Users/Lenovo/Desktop/search/eldercare-sources`。私有数据根：`data/private/mca-institutions-2026-11-18`。

本次核对 Observed 定时任务、`run-mca-observed-stage-handoff.py` 的阶段选择与失败恢复、相关状态和备份、增量详情提升入口及正式详情批次链。以下时间均明确标注时区；文件状态为本次审计时的观察，不代表全国完成。

## 2. 确定阻塞一：Observed 历史 blocked 不会自行解除

`batch-runs/observed-stage-handoff.status.json` 当前为：

- `phase=blocked`，`stage=null`；
- `reason=RuntimeError: first-page handoff failed or disagrees`；
- `checkedAtUtc=2026-11-19T08:44:50.359789+00:00`，即北京时间 16:44:50；
- `childExitCode=null`，`nationalComplete=false`、`snapshotVerified=false`、`publishable=false`；
- 原始字节 SHA-256：`8c4c699fa047a37e8894d562b478925ccc5706e068e1c7d69dfb70e3612afdf7`。

`run-mca-observed-stage-handoff.py:654–659` 对这类非特定树恢复、非已审一次性 race 的 blocked 直接返回 2，不再调用 `first_ready()`。因此即使以后 3,289 个首屏完成，当前状态仍会阻止下游自动启动。

Windows 任务 `Eldercare-MCA-Observed-Stage-Handoff-20261119` 仍启用，动作是 `scripts/run-mca-observed-stage-handoff.py`，`MultipleInstances=IgnoreNew`，周期约五分钟。审计时上次运行时间为北京时间 18:14:48，结果为 2。这说明任务有触发，但不等于采集在推进。

旧 `batch-runs/observed-first-page-race.recovery.json` 绑定的是 SHA `df8b78f6c5dcd0648c7cc20db5cb44e27398e48246fc7678a7a6464b9bc63dce` 的更早状态，且只接受 `prior running or blocked stage requires manual audit` 这一精确原因。不能复用于当前失败。

### 2.1 与上游失败的关联证据

`national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0005.status.json` 于北京时间 16:44:12 结束，错误是 `FetchError: server clock calibration failed: invalid or slow HTTP Date response`，`requestsThisRun=1`、`newlySaved=0`、`exitCode=2`、`rateLimited=false`。

上游对应的 Stage 原件在 `task-backups/stage-handoff-blocked-de29ba4c337c0ee9.json`，记录 `endedAtUtc=2026-11-19T08:44:12.411466+00:00`、`firstPageExitCode=2`。Observed 在约 38 秒后记录 handoff failure。现有文档 `docs/research/mca-firstpage-0005-reviewed-recovery-2026-11-19.md` 已明确指出 Observed 下游需独立核验恢复。

审计时没有以下下游路径，也没有已启动的 Observed 子批次证据：

- `area-level3-probe-20261119`
- `national-area-level4-overlay-seeds.v1.json`
- `national-level4-first-pages-v1`
- `national-area-followup-pages-20261119`
- `national-area-large-pages-20261119`
- `national-observed-details-20261119`

### 2.2 最小有界恢复设计（未实施）

Observed 脚本本身不在 `run-mca-stage-handoff.py:39–46` 的 `INTERLEAVE_SCRIPTS` 中，也不在当前 enable 的 `implementationSha256` 清单或本次检查的 firstpage/tree 恢复实现中。可以独立设计离线恢复工具与测试；不能为此热改当前冻结的 Stage、Fetcher、增量或详情实现。

建议采用一次性、明确绑定当前失败的离线迁移：

1. 仅接受上述精确状态 schema、原因、时间及原字节 SHA。发生任何变化即拒绝。
2. 新建不可覆盖的 `task-backups/observed-stage-handoff-blocked-8c4c699fa047a37e.json`，逐字节复验当前原件。
3. 新恢复凭证同时绑定 Observed 原件/备份 SHA、上游 -0005 失败及已审恢复 SHA、当前有效 interleave enable SHA、有效 clean waiting checkpoint SHA、树/种子 SHA，并证明无 Observed 下游路径或日志。不能复用旧 race sidecar。
4. 等主采集处于干净 `waiting/first-page-controller` 边界，再取得 Observed 单例锁、Stage 单例锁、Controller 锁与站点锁，避免新 tick 竞态。当前正在运行的 -0007 不应为此中断。
5. 使用 `.resolve()` 后的绝对 root 复验 `verify_interleave_enable()`、`verify_waiting()`；相对路径可能造成来源路径比较误报。
6. 本地恢复 tick 只原子迁移为 `waiting/first-pages`，保存凭证引用，官网请求数必须为 0；下一次正常 tick 才调用原 `first_ready()`。
7. `first_ready()` 对上游 waiting/running 继续等待；仅 finished 且 `firstPageExitCode=0` 后才重验完整首屏缓存、批次链、种子并允许下游。上游再次失败应继续 blocked。
8. 原件或目标状态改变后拒绝凭证重放；不得放宽任意 blocked 恢复或清除历史失败。

## 3. 解除阻断后的已有阶段次序

`run-mca-observed-stage-handoff.py:726–793` 已实现的选择顺序为：

三级子节点探测 → 冻结四级 overlay → 四级首屏/小分页/大分页 → 原区域小分页/大分页 → 原观察 ID 详情 → 四级详情 → 私有规范化及无损详情导出。

任务每次只运行一个有界批次，并再次检查锁、预算与来源。即使这条链运行到终态，其 `nationalComplete`、`snapshotVerified`、`publishable` 仍为 false；固定观察队列完成不等于证明全国零遗漏或获得发布资格。

## 4. 确定阻塞二：增量详情提升尚未接入正式批次基线

`collect-mca-incremental-details.py --promote-to-final` 提供离线提升入口，但 Observed 的 `command_for()` 没有调用它。设计文档 `mca-interleaved-scheduler-design-2026-11-19.md` 要求在全部列表和四级区域完成后、正式 observed-details 前提升已抓增量详情。

仅插入该命令仍不足以接续：

- `promote_to_final()`（约 332–424 行）校验最终队列与来源绑定，复制 `details` 和 `detail-checkpoints`，并在增量目录写 `promotion-final-manifest.json`。
- 它不建立正式详情批次链。
- 随后的 `detail_stage()`（373–374 行）发现 `old_sha is None and count > 0` 会报 `detail cache exists without audited batch chain`。

因此需单独设计正式控制器的“提升缓存审计基线”：绑定最终来源队列 SHA、promotion report、每个已提升端点的原始字节与已完成数，让正式首批只请求剩余 ID。不能伪造网络首批状态，也不能删除现有批次链检查。正式 source 队列尚未固定时不能提前提升。

该缺口不会使当前独立增量缓存丢失或妨碍当前增量请求；它影响的是以后避免重复请求、正式详情与规范化的自动接续。

## 5. 建议离线行为测试

恢复迁移：

- 精确失败状态与完整证据匹配时，只迁移 waiting，不调用子进程或官网。
- 状态任一字节改变、缺备份、SHA 不符、旧 race 凭证、checkpoint 漂移、出现任何下游路径/日志，均拒绝且保留原字节。
- 上游 running/blocked 或锁不可得时拒绝；clean waiting 且全部复验通过时才允许。
- 凭证不可重放；迁移后上游 waiting 不启动下游，完整 finished 后才启动 probe。

提升基线：

- 仅复用通过原始字节、ID 与固定来源校验的双端点及单端点检查点；重复执行幂等。
- 任何端点、来源、计数或目标冲突均在写入前阻断。
- 正式首批从被验证的基线完成数继续，只请求剩余 ID。
- 基线来源变化、原件缺失、计数不符、无可信基线的裸缓存仍拒绝。

相关现有测试入口可执行：

```powershell
& 'C:\Users\Lenovo\miniconda3\python.exe' -m unittest -q tests.test_mca_observed_stage_handoff tests.test_mca_incremental_details tests.test_mca_stage_interleave
```

新增迁移与基线必须先补失败测试，再验证成功、边界与无请求断言。本次审计没有实施或运行新增方案测试，未宣称恢复完成或全国自动采集完成。
