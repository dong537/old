# MCA V5 第 3 轮短 ID 故障：V6 最小安全恢复设计（2026-11-20）

状态：**V6 已实现并于 2026-11-20 手动试采 ID `7451`：双端点原始详情已保存，新增 3 个请求槽；控制器在镜像后验处 blocked，调度仍禁用。** 根因是冻结 V4 镜像 required 校验硬编码 `.json`，而 source 镜像含 1 个合法 `.js` 对象；不是官网请求失败。V6 stop/status 与全部原件保持冻结，后续仅按 [V7 零 HTTP 离线封存设计](mca-v6-js-mirror-v7-offline-salvage-design-2026-11-20.md) 取证，不重试该轮。本文只说明私有采集故障及受控恢复，不构成全国机构完整性或公开发布证明。以下路径相对 `data/private/mca-institutions-2026-11-18/`，除非另有说明。

## 目标、边界与验收

- 使用者是本机采集运维者。保全 V5 第 1–2 轮冻结证据和第 3 轮失败现场，证明第 3 轮 10 个首屏确实保存、详情尚未启动，再从现有首屏观察中对**一条有原始 HTTP 证据的短 ID**做受控双端点详情灰度。
- V6 首次手动灰度首屏请求数必须为 **0**，详情最多 **1 个 ID、6 个请求槽**（含校时及过期签名预算）；结果经独立后验后，才允许另行评估 5 位 ID 和后续调度。不得重采已保存的 `firstpage-20261119-auto-0024`，不得复用 V5 预留的 `inc-20261119-0018`。
- 不改 V4/V5 冻结脚本及其 implementation SHA，不覆盖其 blocked status、stop、checkpoint、调度收据或原始 HTTP；不清空账本、不提高并发、不自动重试、不将私有镜像或列表观察投影为网站可发布数据。`nationalComplete`、`snapshotVerified`、`publishable` 始终为 `false`。
- 成功标准：离线证明原件和账本边界；V6 新命名空间中的 attestation、状态、逐步收据和失败 stop 可审计；短 ID 从已核原始列表以**字符串**原样进入双端点请求并完成一条详情；新的后验独立核对原始请求/响应、双端点、增量、账本、镜像与旧原件 SHA。任何失败都以 blocked 停止并保留证据。

## 现场证据与故障链

只读核对时间为 2026-11-20（北京时间）；旧冻结 checkpoint 第 2 轮是最近干净边界：206 个地区首屏、60 个完整详情，`cycle-0002.json` SHA-256 为 `cdc55ccc92140b5df1b6e01c16320d893ed0784f498cda5a5ea078f9830008f8`。第 3 轮首屏子状态 `firstpage-20261119-auto-0024.status.json` 为 `finished`、`exitCode=1`（达到本批部分完成边界）、`newlySaved=10`、`requestsThisRun=11`、`rateLimited=false`、`error=null`；首屏 manifest 从 206 增至 **216/3,289**，余 3,073。第 3 轮详情子状态和 V5 `cycle-0003.json` 均不存在。V5 status 已进入 `blocked`，错误为 `ValueError: 370200000000: unsafe or unsupported institution ID`；其 `savedPageCount=206` 是启动第 3 轮前的状态字段，**不能**当成当前缓存页数。

V5 第 3 轮新增首屏原件（每个 `httpStatus=200`、业务 `code=0`；`rawBodyBase64` 解码 SHA 与 `responseSha256` 一致且解码 JSON 等于保存的 `response`）：

| 地区代码 | `pages/00001.json` SHA-256 | 记录数 |
| --- | --- | ---: |
| `360700000000` | `fca12534e564189f5659d3270f2a875b33a9dc9ed60daa144c4a72e324586b48` | 10 |
| `360800000000` | `6589842d0248baa9138088bcd850cc746ce8dcc4202346a3e8875da84fe1d41f` | 10 |
| `360900000000` | `f9b45a4c9bfd237c58a5c5638ea4abd3cd1b1bd04d93a9327dc4330301535039` | 10 |
| `361000000000` | `9ff51e5fe8afdbca4cd8338632958b5809e0409c47d6a0e003ac6dfba275c035` | 10 |
| `361100000000` | `5c99e81457666a0506e5fcee7dd9b84f3bd23ddae6203da0617304bf5cab2ef3` | 10 |
| `361200000000` | `6ed30180a96da365dcf5b9f31ac5ffaa5adf6f2ad2535b03f278a6a96d0094da` | 1 |
| `370100000000` | `f6c86097211f31d9c6094e7036630d1520c1a2d5438892ba49b8712fbff21b98` | 10 |
| `370200000000` | `ea1375ce1d139ae94de127a49aec88e9cd1fb55636b6f7256f16daa72fa85462` | 10 |
| `370300000000` | `aa5463c68485fbba4506fbec1811744f28aed65150104d834e5db75681fff8aa` | 10 |
| `370400000000` | `a528b1b6a57f6eb04278a72fbce22b1005c801c3a853967e474b467ad4253bec` | 10 |

10 页共 91 条列表观察，其中长度 4 的 ID 7 条、长度 5 的 ID 2 条，均出自 `370200000000`；其余长度 18/19/32 的 ID 分别为 22/7/53 条。短 ID 的实际例子包括 `7451` 和 `13651`，**只能证明这些原始列表字段存在，不能推定全部 4–5 位数字均为有效机构 ID**。既有 `fetch-mca-institutions.py` 的列表入口只要求 `axbe0001` 是非空字符串；随后 V5 的 `V4.detail_audit()` → V3 `_detail_cache()` → `collect-mca-incremental-details.py:build_partial_queue()` 使用 `collect-mca-observed-details.py:36` 的 7–64 位正则，故在构造部分队列时失败，尚未发出第 3 轮详情请求。`fetch-mca-detail-expiry-v3.py:29,253`、`fetch-mca-institutions.py:612` 及 `audit-mca-pipeline-progress.py:31` 也有同类限制；只放宽一个队列入口无法安全完成端到端恢复。

| 冻结/现场原件 | SHA-256 |
| --- | --- |
| `batch-runs/interleave-v5-continuation.status.json` | `a8e89b5e727baf6b540ba7cfe025e8b0da3a748e5e48d2d2594471c891bfb354` |
| `batch-runs/interleave-v5-continuation.stop` | `073af3fa08650072e75235ce6aa7a08cbe67470a32dba241d2d50f1041d3f021` |
| `national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0024.status.json` | `2e3998b3e8c7130398c8602232f2d92d8e3207b07a4476bca30076a0629ee90a` |
| `national-area-first-pages-20261119/manifest.json` | `577655f0385ad6580fb20906dcfbe2984e91f77628093ec0886d974e40ac26d6` |
| `national-incremental-details-20261119/manifest.json` | `91c18a7cd04807e188ce44b76ee1ad1560ca88a2bd8b25f999c76587945da17a` |
| `hourly-request-budget.json` | `2cc71b5792b85fd18a61f3eea6be1da37c6293b0eb689390c33d3f682f4f3c90` |
| `data/private/mca-v5-continuation-scheduler-20261120/runs/20261120T032605969350Z-cd02b7f8dc4c4d659d2259b57a897ead.json`（相对项目根） | `f7bd642305918dda508968e138d549d7732eed5778545a0966bd3def8bbb2fb5` |

冻结 `cycle-0002.ledger-final.json` 有 8 个窗口内槽，live 账本 19 个；末尾新增的 11 个时间戳与首屏子状态的 11 槽一致，时间为 `2026-11-20T03:15:06Z` 至 `03:25:55Z`。详情 manifest 仍为 206 个地区、60 个完整详情，SHA 与第 2 轮 checkpoint 所记相同。调度收据记录第 3 轮 `blocked`、`reasonCode=controller_once_failed`、`publishable=false`。只读 Windows 查询看到相关 MCA 计划任务均为 Disabled，未见采集进程；运行前仍须重新核验，不能把这次观察当永久许可。

## Source of Truth 与模块接口

- **采集事实**：官方列表和详情原始 HTTP 字节、请求参数、HTTP/业务状态保存在现有 private root；这些是有时间戳的观察，不是同时点全量清单。V5 第 1–2 轮 checkpoint、冻结 manifest/账本/镜像收据是已完成边界；第 3 轮 live manifest、首屏原件、blocked status/stop 和调度收据是失败现场。后者均只读。
- **V6 恢复凭证**：在新的 `data/private/mca-v6-short-id-recovery-20261120/` 命名空间独占创建 attestation、状态、收据、stop。attestation 固定上述原件 SHA、10 页路径与 SHA、两个短 ID 长度组、V5 implementation SHA、调度禁用结果和账本边界。只读 `--check`、离线写凭证 `--attest`、手动 `--once --institution-id <原样字符串>`、只读 `--verify` 四个接口；`--once` 只接受证明中该页观察到的 ID，不允许输入任意数字来探测官网。重复 run ID 或已有 stop 一律拒绝。
- **独立证明模块**：`scripts/attest-mca-v5-cycle3-short-id-v6.py` 先离线重放 V5 第 1–2 轮冻结 checkpoint、保存页与镜像收据，再把第 3 轮新增 10 页、11 槽、详情未启动、blocked 原件逐字节绑定。不可调用 V5 `verify_history()`/`check`：前者要求 live `waiting` 且等于最新冻结 checkpoint，现场是 `blocked` 和增加 10 页，强行调用会把真实事故误判成来源漂移。独立证明仅写新命名空间，旧 status/stop 原字节不动。
- **ID 契约模块**：`scripts/mca-institution-id-v6.py` 暴露 `validate_observed_id(value: object, source: VerifiedPage) -> str`。既有 `[A-Za-z0-9_-]{7,64}` 仍可通过；新增条件仅限从已验证原始 HTTP `response.data.records[].axbe0001` 读取的 4–5 位**纯 ASCII 数字字符串**，返回原字符串，不能转整数或剥前导零。队列以原字符串为 key，保留逐页来源绑定；空值、非字符串、少于 4 位、6 位、超 64 位或 4–5 位非数字一律拒绝。对页面证据、重复 ID 跨页冲突和请求回包 ID 不符均阻断。
- **队列/transport**：`scripts/collect-mca-incremental-details-v6.py` 用 V6 ID 契约建立部分队列，校验列表 manifest 与原始页，输出 `institutionId`、`sourcePages`、来源 SHA 和 `listCoverageVerified=false`；`scripts/fetch-mca-detail-expiry-v6.py` 保留原有双端点顺序、签名过期处理、原始响应保存、原子写入、独占站点锁和共享 `hourly-request-budget.json`，仅把 ID 入口接到 V6 契约。不能通过运行时 monkeypatch 老正则、修改老文件或跳过详情回包校验取得“成功”。
- **控制器与后验**：`scripts/run-mca-v6-short-id-recovery.py` 负责准入、三级锁（stage → tree → site）、单实例、预算、状态转换、stop；具体 HTTP 与原件写入由 V6 transport 负责。`scripts/verify-mca-v6-short-id-recovery.py` 从原始页、原始双端点响应、队列、详情 manifest、账本、镜像和独立收据重算，不信任控制器自报结果。私有镜像只同步通过 SHA 核对的原件，不写公共投影。

数据流：已保存官方首屏 HTTP → V6 离线验真与 ID 队列 → 受控详情双端点（同一 opaque ID）→ 私有原始响应/端点 checkpoint → 完整详情与逐字段来源 → 私有镜像/后验；前端仍只读取当前已批准的公开投影。任何单端点、字段未知或证据冲突都停在私有观察层。新脚本的输入/输出沿用 JSON schema 的明确 `schemaVersion`、`runId`、`phase`、`error`、`requestSlots`、原件 SHA 和三个 false 标志；状态只有 `attested → running_detail → finished` 或 `blocked`，不把错误折算为空集合/零成果。

## 准入、灰度和失败恢复

1. **只读前置**：重新计算冻结第 2 轮和第 3 轮上述 SHA，确认新增恰为 10 页、91 条观察及 11 个槽，详情子批和第 3 轮 checkpoint 缺席；验证 V5/V4 blocked、旧 stop 存在且原字节未变、调度收据在；核对全部旧任务 Disabled、无采集进程及无其他站点锁持有者。若任何证据变化，停止并重做事故取证，不“修正”旧凭证。
2. **资源与冷却**：按站点统一滚动 60 次/小时账本计算可用槽，保留至少 60 秒加抖动的请求间隔；满足冷却和至少 6 槽才允许首次请求。每次请求前后在锁内重查预算与实现 SHA；403/429、超时、校时/网络/业务错误、重定向、签名异常、ID 不符、单端点缺失、镜像 SHA 不符立即 blocked，写 V6 stop，禁止自动重试或跨 ID 继续。
3. **离线 RED→GREEN**：用冻结页 fixture 验证 4 位、5 位、保留前导零、已有长 ID；用伪造的 3/6 位、非数字短 ID、非字符串和冲突来源证明拒绝；再测 V5 旧 SHA 不变、旧 blocked 被认可但不可变、10 页/11 槽漂移、缺页、改账本、重复运行、任务启用、锁占用、超预算、双端点部分写入及响应 ID 不符。测试不得请求官网。
4. **手动灰度**：先只选 `370200000000` 已保存首屏中的一个 4 位 ID，使用独立 V6 run ID（例如 `inc-v6-20261120-0001`），首屏 0 槽、详情最多 6 槽；独立后验必须看到两端点原始响应和一致 ID、一个完整详情、新账本槽数 ≤6、旧 V5 原件 SHA 完全相同。随后另一次独立手动灰度验证一个 5 位 ID；在两类均通过前不得启用任何 V6 调度。
5. **后续与回滚**：只有两类灰度、独立后验、镜像、健康与预算全部通过，才另立调度设计及安装验收；这不是本方案自动执行项。失败时保持旧 V4/V5 blocked 和 stop、V6 stop、所有新旧原件与账本；禁用新任务/入口，不删半端点，不回退共享账本，依凭证另建下一代恢复。V6 一次成功只能证明这次私有小批次可审计，不能证明全国覆盖、当前在营、快照一致或可发布。

## 验证记录与未解决项

- 本次仅做本地只读 JSON/SHA/原始 body 核对和 Windows 任务状态读取；没有发官网请求、没有改采集状态、没有运行 V5 controller `check/history`。
- `370200000000` 的短 ID 已在官方原始列表观察到，**详情端点是否接受仍未知**；应以两次受控灰度的真实 HTTP 结果判定，不从列表成功推断详情成功。
- 当前设计未提供生产 UI 数据更新、全量机构完成性或调度上线结论。后续实现应单独附测试、手动运行收据与独立后验，并保留本页所列 SHA 作为事故基线。
