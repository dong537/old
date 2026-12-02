# MCA V6 镜像 JS 后缀故障：V7 离线封存设计（2026-11-20）

状态：2026-11-20 已完成一次离线封存，并经独立 `--verify` 返回 `verified_private_detail`。使用者为本机采集运维者。**本阶段 0 个新 HTTP 请求、0 个新机构详情请求、0 个旧原件改写**；仅证明已经落盘的 ID `7451` 双端点详情与 3 个请求槽，在 V7 新命名空间留下可重算的私有收据。禁止把“私有详情完整”写成 V6 轮次成功、全国快照完整、当前在营或网站可发布。

执行结果：20 项 V7 离线测试、`py_compile` 和真实 `--check` 通过后，主 Agent 单点执行 `--attest`；独立验收确认 source/details 共 1,286 个对象有效。凭证 SHA-256 为 `acad384ca8aa6e8b2d4eab0eba4e75f96ab274434adde2704e63e6c07d134334`，收据 SHA-256 为 `a42e68f6388591f090faa7b54f181a9f7b811d914dc6868a2b2729a11ccb8065`；收据时间 UTC `2026-11-20T04:52:40.296545+00:00`。V6 仍为真实 `blocked`，旧调度任务仍 Disabled。原增量目录 60 条完整详情与这条 ID `7451` 不重合；61 仅是这条增量链的数量，不是整个平台的机构总数。

## 目标、边界与成功标准

- 冻结并独立核验 V6 的 `blocked` status/stop、V6 attestation、请求前后共享账本原字节、子批 `finished` 状态、来源绑定、两个原始端点 checkpoint、合成详情、详情 manifest、校时事件、两份已有内容寻址镜像以及旧 V4/V5 状态和 stop。仅在 V7 新目录写一次 attestation 和 receipt；旧账本、V6 status/stop、旧镜像 latest、原始 HTTP 与 V4/V5/V6 脚本均不改。
- 成功标准：独立读取两份已有 V6 mirror snapshot 的**全部对象**，按每条 `sourceRelativePath` 的真实 `.json`/`.js` 后缀推导内容寻址对象路径，重算 snapshot/object/source SHA；明确区别镜像捕获时的 `running_detail` status 与之后的 `blocked` status；重放滚动账本裁剪和 3 个新增槽；验证 ID `7451` 的两个 HTTP 200/业务码 0 原始响应、请求 ID 严格为字符串；基础端点回包 ID 严格一致，补充端点只允许缺键或严格相同字符串，及完整私有详情。V7 receipt 只能声明 `privateDetailComplete=true`、`httpRequestsThisV7=0`、三个发布标志为 `false`。
- 不重新使用 `inc-v6-20261120-0001`，不清除 V6 stop、不把 V6 checkpoint/receipt 补造进旧目录、不启用调度、不用修补 V4 `snapshot_source()` 或旧 V6 `_mirror()` 伪装原轮次完成。未来采集器可单独修正 required 集合，但这次封存必须检查 `.js` 对象。

## 只读取证基线

2026-11-20 UTC 04:30–04:34 的 V6 一次真实灰度：子批 `inc-v6-20261120-0001.status.json` 为 `finished`、`newlySavedDetails=1`、`requestsThisRun=3`、`rateLimited=false`；控制器在镜像后验处 `blocked`，错误 `RuntimeError: private mirror object does not match source bytes`。V6 前账本 19 个时间戳，后账本只剩 3 个：先前 19 个因滚动一小时窗口裁剪，后 3 个均是本次新槽；不能按简单 19+3 推断当前列表长度。两个详情端点原始响应均 HTTP 200、业务码 0，`rawBodyBase64` 解码 SHA 与保存值一致，两个请求参数均严格是字符串 `7451`；基础端点 `orgBaseDetail` 的回包 `data.axbe0001` 也是字符串 `7451`。补充端点 `yangLaoOrgDetail` 的原件没有该键，只允许缺键；若存在该键则必须严格是字符串 `7451`，显式 `null`、数字或异值均拒绝。补充端点身份由固定官方 URL、请求 ID、冻结 checkpoint SHA、同批合成一致性和来源绑定建立，不能声称回包自带 ID。

| 原件（路径相对项目根） | SHA-256 |
| --- | --- |
| `data/private/mca-v6-short-id-recovery-20261120/attestation.json` | `3380f9c7ac264cbb2189fa8e837eeb3b179634206e76ae132ae0fe1aceeb6096` |
| `data/private/mca-v6-short-id-recovery-20261120/batch-runs/v6-short-id-controller.status.json` | `ef3fd3703af40f37f7cd7da1fa8918dfee5bc2539e6c99ed823fc954b101bfd4` |
| `data/private/mca-v6-short-id-recovery-20261120/batch-runs/v6-short-id-controller.stop` | `3ae5460ac7ac321374bccb565696056066c8276df4dae72b3da14fb319dea089` |
| `data/private/mca-v6-short-id-recovery-20261120/batch-runs/inc-v6-20261120-0001.status.json` | `3a41d1fea964754b0b44687fd193c8c2abf7f9eda828aad1fa2467eecdb48ea6` |
| `data/private/mca-v6-short-id-recovery-20261120/batch-runs/ledger-before.json` | `2cc71b5792b85fd18a61f3eea6be1da37c6293b0eb689390c33d3f682f4f3c90` |
| `data/private/mca-v6-short-id-recovery-20261120/batch-runs/ledger-after.json` | `7db515afede540ca3b8f3e8c2fe960307cee70c46a1959a1ce36fd132eeb661d` |
| `data/private/mca-v6-short-id-recovery-20261120/details/7451.json` | `f022fb896efd1570b45a6db65f711687b858325bd0d00ab41ba53a85028f9ef9` |
| `data/private/mca-v6-short-id-recovery-20261120/detail-checkpoints/7451/orgBaseDetail.json` | `5b5a30fff800dbb0202698669d017a809269fb48a149916b7cbe168e09370ede` |
| `data/private/mca-v6-short-id-recovery-20261120/detail-checkpoints/7451/yangLaoOrgDetail.json` | `7d5d9418c9f3a8bd1d4b4ad552007ebf6279476fdf3b57b67654b08ea3e483d6` |

V6 `source` mirror snapshot SHA 为 `f7965fb1db7e72c614eeb7df6929f38795b349f05de14bfd4e62702c77705fed`，有 1,275 个文件（1,274 JSON、1 JS）；`details` mirror snapshot SHA 为 `352eebe68fbe72353bfb8b1d040a0dc24b00ef33963e91252d013bec2389b2c0`，有 11 个 JSON。只读重算证明两份 snapshot 自身 SHA、所有对象 SHA 和原始字节均有效。唯一 JS `static-js/chunk-3d5896b7.22ca4f71.js` 的实际对象是 `objects/fb/fbacdc322a8ca108c4ed0327113ee9c8d5ab44b56b4f12fd940891ef8bd577c1.js`；冻结 V4 `snapshot_source(..., required=...)` 在 required 子循环硬编码 `.json`，而 V6 `_mirror()` 把含 JS 的全部 source inventory 作为 required，故必然误报对象不匹配。完整对象循环原本已按真实后缀校验，故**不是镜像对象损坏或同步时源漂移**。

V6 `details` snapshot 捕获于 `2026-11-20T04:34:05Z`，其中控制器 status SHA `a0bcd0b075c58ea9c5a85ae0348295b4b966fd3461630b89054e2391a07cff3f`、`phase=running_detail`；镜像失败后 live status SHA 为表中 `ef3f…bfd4`、`phase=blocked`，并新增 V6 stop。后验应只允许这个精确定义的状态转移与 stop 新增，不得把二者视为原始响应漂移。旧 V5 blocked status、stop 与 V4 stop SHA 仍分别为 `a8e89b5e727baf6b540ba7cfe025e8b0da3a748e5e48d2d2594471c891bfb354`、`073af3fa08650072e75235ce6aa7a08cbe67470a32dba241d2d50f1041d3f021`、`27fd5dda3417c1f1ca734f48ea40b8858d900f82053e1dbf9024d4ce58399a35`。

## Source of Truth、接口与数据流

- **事实拥有者**：已保存官方 HTTP 原件属于 `data/private/mca-institutions-2026-11-18` 和 V6 private output；两份 V6 mirror snapshot 是其各自捕获时刻的内容寻址副本；共享账本 `hourly-request-budget.json` 可随以后的合法请求继续滚动，V6 `ledger-before.json` / `ledger-after.json` 才是本次槽证据。三个新槽及其与前次末槽的间隔均须不少于 60 秒，被裁掉的旧槽须确已超出一小时窗口。`observedLiveLedgerSha256` 仅记录封存时观察的 live 摘要，不要求未来 live 继续等于历史 after；封存前后仍要求本轮观察一致。V4/V5/V6 blocked/stop 与 V6 failed status 是不可改写现场。V7 只新建 `data/private/mca-v7-v6-js-mirror-salvage-20261120/` 下的凭证和收据，不成为官方信息来源。
- **模块边界**：`scripts/attest-mca-v6-js-mirror-salvage-v7.py` 负责离线原件、镜像和详情审计，`--check` 只读，`--attest` 一次性独占写入 `attestation.json` 与 `receipt.json`；`scripts/verify-mca-v7-js-mirror-salvage.py --verify` 独立重算账本、两端点、镜像全对象及当前冻结 SHA，不信任 attester 的布尔自报。两个脚本不得导入执行 V5/V6 controller `check/history/once`，不得调用 `urllib` 或打开官网；共用的本地 JSON/SHA 辅助函数可复用，但审查结论须独立重算。
- **凭证接口**：attestation 包含 `schemaVersion`、`kind`、`v6AttestationSha256`、`v6BlockedStatusSha256`、`v6StopSha256`、`childStatusSha256`、`ledgerBeforeSha256`、`ledgerAfterSha256`、`observedLiveLedgerSha256`、`sourceMirrorSnapshotSha256`、`detailMirrorSnapshotSha256`、`sourceMirrorInventorySha256`、`detailMirrorInventorySha256`、`runningStatusMirrorSha256`、`rawDetailSha256`、`endpointSha256`、`oldBlockedSha256`、`oldMirrorLatestSha256`、`institutionId=7451`、`requestSlots=3`、`httpRequestsThisV7=0` 和三个 false 标志。receipt 再绑定 attestation SHA、上述两个 snapshot SHA、全对象校验计数、账本增量及私有详情完整结论；不能写 `snapshotVerified=true` 或 `publishable=true`。所有 SHA 小写十六进制、ID 保留字符串类型、时间为带时区 UTC。
- **错误/权限**：任一文件丢失、SHA 漂移、镜像路径越界/符号链接、对象后缀错误、重复 source path、原始响应不匹配、非 3 槽、任务/锁状态不影响离线阅读但不得暗中发请求；`--check` 和 `--verify` 返回 `blocked` 与具体错误，写入操作在失败时不得覆盖已存在凭证。无授权发布路径、无分页/筛选 API、无 UI 状态变更。

数据流：V6 已存列表/详情与账本 → V7 只读逐字节审计 → 两份已有镜像全部内容寻址对象复核 → V7 独占 attestation/receipt → 独立 `--verify` → 只供私有清洗与后续方案参考。不会写回现有采集 manifest、网页数据库或公开投影。

## 执行、失败与回滚

1. 离线测试先用含 `.js` 的源镜像 fixture 复现 V6 required `.json` 误报，再验证 V7 后缀感知遍历对 JSON 和 JS 都通过；对缺失对象、改 SHA、路径遍历、重复记录、当前 V6 status 非预期变更、单端点、数字型回包 ID、账本 0/2/4 槽以及 V6 stop 消失均拒绝。所有测试使用本地临时目录，HTTP transport 不注入。
2. `--check` 先审计所有真实现场和两镜像，只读返回紧凑摘要，不打印机构联系人、地址或原始响应正文。`--attest` 在前后两次审计结果一致的前提下，用 `O_EXCL` 在新 V7 目录一次写两个 canonical JSON；如写入中断或后审漂移，留下原件并拒绝将其当成成功，后续只能另立恢复命名空间。
3. 独立 `--verify` 读取 V7 两文件，重算 SHA/结构/原件/镜像/账本和两个端点；只有全部通过才报告 `privateDetailComplete=true`，且 `nationalComplete=false`、`snapshotVerified=false`、`publishable=false`。不调用任何官网请求、旧采集器或调度入口。
4. 回滚仅停用 V7 新脚本/忽略未通过的 V7 收据；**不删除或回写** V6 blocked/stop、账本、原始端点、两镜像和 V7 失败凭证。未来若要继续其他短 ID，另立新一代请求凭证及限额计划，不借本次离线 salvage 自动授权。
