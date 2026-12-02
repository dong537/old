# MCA V4 灰度后多轮续采设计（2026-11-20）

状态：**切片 A 已交接；切片 B 已实现并离线测试，未执行后继真实 --once、未启用调度、未发官网请求**。本方案只在 `run-mca-interleave-v4.py --once` 已产生 `finished` 且独立只读后验通过时适用；若灰度为 `blocked`、缺 checkpoint，或仍为 `not_started`，不得创建后继状态。一次灰度成功也不能证明长期稳定、全国全量、当前在营或公开发布许可。

## 目标、范围和完成判据

- 使用者是本机采集运维者；目标是从 V4 一次灰度的完整原件出发，逐轮采集尚未取得的 3,289 个地区首屏和已见机构的双端点详情。每轮必须可重算来源、逐项核对新增原件与账本，并在下一轮开始前冻结 checkpoint。
- 本阶段只处理地区首屏和**增量**详情；不把接口 `total`、地区首屏数或已见 ID 数当成全国机构总数，不将私有观察投影到公开站点。三级子节点、四级地区、分页及最终固定详情队列另有顺序门禁。
- 成功不是“控制器进程退出 0”，而是状态为 `waiting` 或首屏终态 `first_pages_complete`、本轮 checkpoint 和两份 manifest 快照可复算、原 HTTP 字节与地区/ID 归属一致、请求槽和镜像快照均有据。任一不符为 `blocked`。

## Source of Truth 与迁移边界

地区种子及树、首屏/详情原始 HTTP 字节是来源事实；共享 live manifest 只是可重算索引，`auditedAtUtc` 会在旧底层采集器发请求前变化。V3 `cycle-0002`、失败的 `firstpage-20261119-auto-0013`、V3 blocked 状态和 V4 一次灰度的证明、状态、checkpoint 都是**不可改历史**。新多轮控制器只在新的 `batch-runs/interleave-v4-continuation.*` 命名空间写状态、独占创建 checkpoint 和冻结 manifest；旧失败 ID 永不重用。

进入前先由独立灰度后 verifier 核对 `interleave-v4.status.json`、`grey-0001.json`、两份快照、目标地区首屏、完整双端点详情、旧证据及两段账本增量，再以它们的原字节 SHA-256 生成一次性交接凭证。后继每轮的 `priorCheckpointSha256` 指向上轮 checkpoint；首轮指向灰度 checkpoint，并始终携带交接凭证 SHA、种子 SHA、实现文件 SHA。校验历史链时用**对应轮次的冻结快照**，不得拿当前 live manifest 逐字节对照 V3 的末 checkpoint，也不得依赖灰度前 `attest-mca-firstpage-0013-clock-v4.py --check`：新批次正常落盘后其 live manifest 和账本必已变化。

`data/private/mca-institutions-2026-11-18` 是私有采集主本；`../newdata/mca-private-raw-20261119` 是离线镜像。每轮完成后才同步并校验新镜像快照与 `latest.json`；交接凭证固定旧快照 SHA，不要求镜像指针永远停在灰度版本。镜像同步失败要保留原件和 checkpoint，并使后继准入阻断，不得把未镜像轮次当作已完成。状态字段 `nationalComplete=false`、`snapshotVerified=false`、`publishable=false` 保持真实语义。

## 模块、接口和状态机

| 边界 | 职责与新产物 |
| --- | --- |
| 灰度后证明 `attest-mca-v4-grey-handoff.py`（建议） | 只读验灰度历史；显式离线命令独占写交接凭证，绝不请求官网。不可复用灰度前证明的 live 比对。 |
| 多轮控制器 `run-mca-interleave-v4-continuation.py`（建议） | `--check` 只读返回准入原因；`--once` 最多一轮，持锁做预检、两个子阶段、原件审计、冻结与镜像。与既有 V4 一次灰度控制器保持不同实现 SHA 和状态路径。 |
| 锁内采集适配器 `collect-mca-v4-continuation-locked.py`（建议） | 复用底层 `collect-mca-area-first-pages.py`、`collect-mca-incremental-details.py` 的单线程请求、原件解析与共享限额；仅在控制器确实持锁时委托内部重复锁。现有 `collect-*-v3.py` 要求 V3 running，不能作为后继入口；现有 V4 灰度适配器固定一页/一家，也不扩为多轮实现。 |
| 后验器 `verify-mca-v4-continuation.py`（建议） | 从冻结快照和原件重算每轮首屏、去重 ID 与双端点详情；核对子状态、增量账本、镜像及 SHA 链，供下一轮和终态使用。 |

建议状态 `waiting → running_first → running_detail → verifying → waiting`；首屏最后一轮经验证后转 `first_pages_complete`；异常进入不可自动退出的 `blocked`。`--once` 必须先核对上轮 `waiting`、checkpoint/镜像、下一首屏及详情 run ID 均未占用、旧 V3 仍 blocked、8 个 MCA 计划任务仍 Disabled、无其他采集进程、无 stop/cooldown。每轮使用独立连续 ID：灰度 `firstpage-20261119-auto-0014` / `inc-20261119-0008` 后，首个后继为 `...-0015` / `...-0009`；编号从已验 checkpoint 推导，不能只靠目录最大值猜测。运行中状态可更新，但原子写入；checkpoint、manifest 快照、原始响应及旧证明均只能独占创建或保持原字节。

控制器从**控制锁 → 地区树控制锁 → 站点锁**获取并贯穿预检、子采集、账本复核和 checkpoint 冻结；子适配器仅在同进程锁许可下跳过重复取锁。共享 `hourly-request-budget.json` 是唯一请求额度来源，滚动 3,600 秒最多 60 个预约槽；每次请求至少间隔 60 秒并加抖动，单线程。开始每个子阶段前重新读账本及冷却，在锁内按剩余槽定有界 `max_requests`，不够完成至少一组请求时只返回等待，不制造空批次；底层限额仍是最后门禁。初版可沿用 V3 每轮最多 20 个首屏、12 个详情、相应最多 20/30 槽的批量上限，但不能把上限当作必须发满或忽略校时 HEAD 槽。灰度已有 1+1 的上限与后继上限分开冻结。

每轮先核已缓存原件和待处理地区前缀；首屏子批次后核新区域代码、分页参数、HTTP 正文 SHA 与 `reportedTotal`，并验证首屏状态 `exitCode=1` 表示仍有待采、`exitCode=0` **仅在 3,289/3,289 且 `pendingAreas=0` 时接受**。业务码、403/429、网络、校时或原件损坏一律停在 `blocked`，详情不得继续。首屏合格才重算增量详情队列，串行补一个有界双端点批次；单端点暂存不算完整详情，按已有检查点复用而不重复发送。新账本条目须是旧账本的时间顺序后缀加本轮槽（允许滚动窗口剪去过期前缀），新增条数及时间范围分别等于首屏和详情子状态的 `requestsThisRun`；只比账本 SHA 变化不足以证明次数。

两阶段均合格后，冻结首屏与详情 live manifest 原字节、子状态 SHA、源原件清单 SHA、账本 SHA、前一 checkpoint SHA；写本轮不可变 checkpoint，再同步并复核镜像，最后转 `waiting`。若 crash 停在 `running_*`、`verifying` 或产生半套 checkpoint，保持现场并阻断；必须另作带哈希的恢复审计，不重跑旧 run ID、不清账本、不用默认值掩盖失败。首屏 `exitCode=0` 的最后一轮仍可审计并完成该轮详情后冻结为 `first_pages_complete`，不再发首屏请求；随后由 V4 专用终态证明复算全部 3,289 个首屏原件与完整链。若开始时已经无待采首屏，直接走只读终态证明，不能为刷新 `auditedAtUtc` 制造无请求批次。

## 切片 B 原件与镜像冻结补充

- 灰度交接的镜像快照包含 1,035 个私有文件。续采准入不只核新增灰度页和 1 家详情：除三条明确会变化的 live 首屏 manifest、增量详情 manifest 与共享请求账本外，逐条比较灰度快照中全部历史文件与主本的原字节 SHA，覆盖灰度前已有的详情、单端点检查点、来源绑定和列表原件。旧 wrapper 自洽、manifest 数量一致都不能代替这项绑定。
- 每轮开始在锁内冻结列表及详情原件清单；详情阶段后要求原有路径的字节全部未变，并将新增首屏、完整详情、单端点 partial 检查点和来源绑定逐路径写入 checkpoint 的 addedSourceSha256。单端点暂存即使不计入完整详情数量，也属于不可变来源。后续历史复核逐轮比较这些路径与主本、镜像对象。
- 镜像 required 同时绑定三条 live 索引/账本路径与本轮冻结的 firstManifest、detailManifest、ledgerFinal SHA。提交新轮次时核对镜像全量文件清单、主本每个文件与内容寻址对象字节；历史重放核每轮 required 与 receipt。账本首轮 before 必须等于灰度交接 ledger SHA，此后每轮 before 必须等于上轮 final，不能只证明单轮 delta 自洽。
- 镜像 latest.json 是准入指针：首次续采必须指向已核灰度快照，后继必须指向上一轮 receipt 的镜像 SHA；本轮同步提交后也立即核对其指向新快照。只保留旧快照对象却让指针漂移，不能进入下一轮。
- 首屏终态须同时满足 checkpoint 的 complete、最后一个首屏子状态 exitCode=0、pendingAreas=0、savedPageCount=3,289 和最终 waiting 状态 first_pages_complete。旧 checkpoint 不得伪造终态。控制器将实际执行的采集器、请求限额、校时和镜像同步脚本纳入实现 SHA；脚本变动后既有续采状态阻断，需独立审查恢复。
- 离线测试覆盖旧详情篡改、partial 冻结、镜像漏项/对象损坏、跨轮账本与终态、20 槽/19 页清洁让出、成功一轮/重复拒绝、首屏 429 禁止详情、镜像失败保留 checkpoint 与零新增详情。真实后继 --once 仍须在独立审查准入后手动执行；未安装或启用调度。

## 后续阶段与发布边界

### 切片 C 受限调度实现契约

本切片新增独立包装器与 Windows Task Scheduler 安装/预检脚本，不改已冻结的 A/B 控制器或原件。私有主本的续采状态、checkpoint、共享每小时 60 槽账本仍由 B 控制器拥有；调度器仅拥有自身运行收据和紧急 stop 文件，不更改采集状态。单次包装器先运行 B 控制器的只读 --check；waiting_capacity 仍核上一轮收据与通用 history 后验、只记等待、不调用 --once；控制器此状态不返回 priorCheckpointSha256，因此以上一轮后验 checkpoint 对收据核一致。ready 才最多调用一次 --once。结果为 waiting 或 first_pages_complete 时，必须以通用只读后验器 verify-mca-v4-continuation-history.py --check 的 exit 0 和明确 phase 复核轮次、checkpoint、镜像 SHA、累计数量后，才能记录 OK。

任务每小时触发、MultipleInstances=IgnoreNew、绝对 Python 与脚本路径、项目根目录作为工作目录；安装后默认 Disabled，旧 8 个任务必须保持 Disabled。既有 Disabled 任务也须回读校验唯一 PT1H 触发器和完整命令；新建后同样回读命令参数、工作目录、触发器和禁用态。初版仅允许每轮 1 个首屏地区和 1 家增量详情；放大到 20/12 另需独立手动验证及代码审查，不靠修改计划任务参数绕过。任何 blocked、429、网络/校时、镜像、后验或未知失败均先独占写紧急 stop 文件，再尝试禁用自身任务并核实 Disabled；禁用失败保留 stop 文件作为下一轮的硬门禁，收据记录失败类别且不伪称成功。首屏终态通过后验后也禁用自身任务。安装和启用分离：本切片只离线验证脚本，不创建或启用真实任务、不发官网请求。

收据只保存阶段、轮次、SHA、后验器核定的累计请求槽、时间及固定错误类别，不保存原始响应、URL、Cookie 或命令行密钥。下一轮先核上轮收据与后验器的累计槽相等；本轮后验累计槽必须为非负整数且不得倒退，运行记录同时保存本轮差额，避免把累计数误读为单轮请求数。新脚本的依赖通过绝对路径验证；运行中不重试、不并发，也不变更旧任务。离线测试使用注入的子进程/禁用/收据函数覆盖等待、成功、终态、后验不符、429 与禁用失败；PowerShell 只作语法检查，真实注册及手动调度 smoke check 留待切片 C 准入。

只有 V4 首屏终态证明成立，才允许新版三级子节点探测；其后审计并冻结四级 overlay，采四级首屏和分页，再补一至三级的小分页/大分页。**所有列表来源冻结**后，以去重 ID 建立固定详情队列，先晋升已核的双端点/单端点原件，只请求缺口；每阶段使用自己的来源凭证、请求预算和 checkpoint，不直接解锁旧 `Stage/Observed` blocked 状态。四级规模在探测前未知，不能记作零。最后才做私有规范化、字段逐项来源与资料日期、冲突处理、敏感字段筛除和公开投影及真实浏览器验收。

截至本设计前的只读基线是 158/3,289 个首屏、1,813 个已见列表 ID、76 份完整双端点详情，另有 1,737 个已见 ID 尚缺完整详情；灰度后的实际增量必须以灰度后 verifier 为准。本地现有 158 个首屏的后续页推算、待首屏和三级探测合计约 11,509 个规划请求，只是受限预算下的量级；不含未来地区分页、四级、新 ID 详情和校时，也未扣历史可复用页，不能作为 ETA。

## 失败、测试与启用顺序

1. **切片 A：只读交接。** 实现并用合成/篡改 fixture 测灰度后 verifier 和交接凭证；真实灰度若为 blocked 即停在此，不创建多轮状态。核对 V4 状态、checkpoint、两份快照、原件、账本、镜像和旧 V3 字节。
2. **切片 B：一次手动后继。** 测 `waiting` → 首屏/详情 → checkpoint/镜像 → `waiting` 的伪响应成功路径，以及首屏 0/1/2、429、网络/校时、半套 checkpoint、账本剪枝、ID 冲突、实现 SHA 漂移和重复 `--once`；跑相关测试、完整 MCA 回归与静态检查。真实手动一轮后再用独立 verifier 对账，不据进程退出码直接认定成功。
3. **切片 C：受限调度。** 只有切片 B 的真实原件与镜像通过后，才创建新的、默认 Disabled 的 V4 计划任务；核其命令、工作目录和单实例策略。运行前后均保留人工可见的阻断/健康检查，先手动验证一次调度路径，再启用；任何 `blocked`、403/429 或未知故障立即停用，不自动 rearm。旧 8 个 MCA 任务保持 Disabled。
4. **切片 D：终态与阶段桥。** 首屏结束时以 V4 专用终态证明和测试处理 exitCode=0，再逐个建立三级、四级、分页、固定详情队列的凭证桥；每一桥单独验真实原件、预算与后续权限。发布门禁和生产网站不因采集控制器完成而自动解除。

本文件是可审查的实现边界，不是对官网长期可用性或抓取完成时间的保证。回滚方式是停用新的调度并保留所有新旧状态、原件和账本供审计；不得把旧 V3 blocked 改成 waiting、删除失败页或回写 manifest 伪造连续性。
