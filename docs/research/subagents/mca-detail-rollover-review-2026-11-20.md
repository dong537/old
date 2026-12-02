# MCA 第三家详情跨窗 blocked 离线恢复独立审查（2026-11-20）

只读取证，不执行官网请求，不修改 blocked run、源账本或正在运行的采集。对应设计：docs/research/mca-detail-hour-rollover-recovery-2026-11-20.md。

## 现场证据

- run detail-20261120-1322 的 status=blocked，错误为本地 RuntimeError: item ledger transition differs；计划 5 家、最多 30 请求槽，实际 9 槽。前两家 13651、14294 各有已提交逐家 receipt；第三家 00dd3f99b24948f38ae092930ca147c3 有 source、HEAD、两个 checkpoint、合成详情、ledger-before/after 共 7 个原件文件，无 item receipt。
- 第三家两端点 HTTP 200/业务码 0，请求 ID 均为原样字符串；基础回包 ID 是同一字符串，补充回包无 ID 字段（符合现有契约）。第三家前账本 9 槽、后账本 11 槽：旧首槽 04:31:45.270974 UTC 在第一新槽 05:30:17.250692 未过期，在末新槽 05:32:20.522496 已过期，因此最终只裁去该 1 旧槽、增 3 新槽；不能用第一新槽的 cutoff 判断最终裁剪。
- 独立离线代码调用现有纯校验原语重建队列与来源绑定、核两个固定端点及合成详情、核单个成功 HEAD 事件；将 before 的 9 槽按三个新时间逐次执行一小时裁剪/追加，得到的完整列表与 after 的 11 槽完全相同；两个已有 receipt 各核 3 槽，6+3 等于 blocked status 的 9 槽。核验 exit 0；未写文件、未发请求。第三家 receipt 仍不存在。
- 冻结核对用 SHA：run status 64efa06f9f06c1a84ffabae13fa66ebb37918fb99f6b4b185dc87bb4fe271e02；plan 0d8687bc8a9eb2f9ce2682b80618196ef3306fb39b3a7a15156a0deb424eb394；前两 receipt 分别 eec8d305f1c9bfdd54b7b364533560f183dd3f361d11b4ef96cb728c81f54411、6063d63fbebae609b2c7b2c7ddac46f4c53e7c579ffd59b470cc847b594646b9；第三账本 before 9daaad50fa6ce33184a48330327b4bfdc0adcb8b449fccbc2e8709d3d4287e33、after e4d4d2c1261243e050dd89a258abc59d56cceebb2876979627c7b8e73ab45917。全 run 当前 25 文件，其路径+SHA canonical inventory SHA 为 4a5656922ede20ea01fad8289a833c6383e7e82a4487e145bcbe63678b09315a。生成封存前须再次重算，任何漂移拒绝。

## 恢复设计判定与补充要求

1. 修复账本校验时，建议以 before 槽列表逐个新槽重放现有 RateLimiter 的“裁去一小时前旧槽，再追加当前槽”规则，并与 after **完整列表**比对；逐槽核至少 60 秒间隔、UTC、有序唯一、请求事件时间和容量。只把 cutoff 从第一槽改为最后槽虽能修此例，但逐槽重放更贴近实际算法，利于覆盖跨窗边界。
2. 独立 salvage 文件只能在新命名空间 O_EXCL+fsync+读回一次写入；失败半文件不得原地删除/补写。内容须绑定上述 blocked status、plan、全 25 文件 inventory、两个已提交逐家 receipt、第三家七个原件各 SHA、候选逐家 receipt、9 槽总数与 3 槽第三家；候选 receipt 只在内存中验证，**不得补写到旧 run**。
3. 第三家必须重核来源绑定、两个原始 base64/body SHA、固定 URL/POST/参数、回包 ID 契约、HEAD 校时与双 POST 的时间/顺序、合成详情一致、前后账本原字节与新 3 槽。收据窗口应由已存可信时间锚构造，如 source.attestedAtUtc 至 blocked status.endedAtUtc；不得捏造实际开始时间。若采用更宽窗口，字段应命名为证据窗口而非实际请求时间。
4. 新 run 的 inspect 仅允许这个精确 run ID + 完整离线 salvage proof 的特殊读取：旧 blocked status 仍 blocked、旧 run receipt 仍不存在；前两家正常逐家 receipt 核验，第三家用内存候选 receipt 复算。只有全体匹配才将三家 ID 加入已完成集合，任何单文件变化、proof 半写或缺失继续阻断；不能通用地忽略所有 blocked runs。新 run ID 必须不同，且不得重抓这三家。
5. salvage 只证明私有详情恢复，HTTP 请求数为 0；不改 V6/V7 现场与共享账本，不启调度，不宣称全国快照或发布。新 run 仍按当前 live 账本、三锁、运行态/冷却与容量重新准入，不把旧 after 账本写回 live。

结论：既有设计方向正确，需以逐槽重放及全文件/候选 receipt 绑定实现；离线测试和真实只读 proof 验证通过前，不应启动新 run。

## 实现复审与单次封存放行（2026-11-20）

- `scripts/run-mca-detail-collection.py` 的逐家校验现按每个新槽依次裁去超过一小时的旧槽、追加新槽，并与 `ledger-after.json` 的完整队列比较；封存工具另逐槽检查 60 秒间隔及每小时 60 槽容量。离线跨窗 fixture 明确证明旧槽在第三家首槽时未过期、末槽时已过期。
- 生产 `build_document` 钉住原 blocked status SHA `64efa06f…`、plan SHA `0d8687bc…`、全部 25 文件 canonical inventory SHA `4a565692…`，重建已提交前缀并复核第三家 7 件原件、来源、两端点原始 body/SHA、请求身份、合成详情和 9 槽总量。`verify_salvage` 在生产根只接受 `detail-20261120-1322` 与同一完整 inventory SHA；proof 再绑定 status、plan、队列、候选 receipt 和三个 false 标志。
- 写入目标仅为新私有 `salvages/<run-id>.json`，使用 O_EXCL、文件 fsync 和读回；原 blocked run 与共享账本没有封存写路径。新 run 的 `inspect` 必须先验证 proof 才把三家计入 completed；后续采集仍经运行态检查、三锁、当前 live 账本、冷却与容量准入。
- 独立断网复测 `test_mca_detail_blocked_salvage.py` 6/6、`test_mca_detail_collection.py` 17/17，均 exit 0。真实只读 `--check` exit 0，返回三家 ID、9 槽、`attestationSha256=333f04a9cbd98d0002135176cfc049c308b2b435ce64d8cc15d5396a1d05d553`，三个发布标志均 false。生产根传入其他 run ID 被 `verify_salvage` 明确拒绝；未封存时 collector `--check` 仍 blocked，attester `--verify` 因 proof 缺失拒绝。
- 本复审后原 status SHA 与 plan SHA 仍与上述冻结值相同，salvage 文件不存在；未执行 `--attest`、官网请求或新 `--run`。**放行父 agent 对该精确 incident 单次执行离线 `--attest`**；写后须独立 `--verify`，若原件/proof 漂移或半写则保持 blocked，不就地补写旧现场。
