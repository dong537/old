# MCA 首屏 -0005 校时失败的受控接续（2026-11-19）

## 现场与可证明范围

firstpage-20261119-auto-0005 于北京时间 16:42:59 开始、16:44:12 结束。失败状态精确为“server clock calibration failed: invalid or slow HTTP Date response”，本批 requestsThisRun=1、newlySaved=0、rateLimited=false、lastAreaCode=130600000000。前一批 -0004 已干净保存至 69 个区域首屏；当前失败批未新增列表页。小时账本的最后一项预算槽为 08:44:03 UTC，落在失败批的时间窗口。已有 69 份原始首屏响应逐页通过缓存审计，其 manifest 与区域种子匹配。此处 69 是区域首屏数，不是机构数。

当前 ServerClock._refresh() 把 HEAD 非 200、缺 Date、往返超过 5 秒合并成这一条异常；失败批未记录 HEAD 的具体 HTTP 状态、Date 或往返耗时。因此无法证明具体是哪一种。预算槽到批次结束约 9 秒，只能提示慢响应可能性，不能据此判定根因或断言没有网站端拒绝。由于错误发生在构造本次签名 POST 之前、且失败批没有新列表页，本次没有已证实成功的机构列表请求；单个预算槽只能证明本地记账，不能证明实际 HTTP HEAD 已到达网站。原失败状态与缓存均原样保留。

## 一次性证据与恢复条件

新增 scripts/attest-mca-firstpage-0005-recovery.py，固定核对 -0004、-0005、Stage 状态原始字节 SHA-256、旧 -0002 恢复链、区域种子、69 份页面原件、manifest、小时账本及其唯一失败预算槽。私有一次性 sidecar 位于 data/private/mca-institutions-2026-11-18/national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0005.recovery.json，复验 SHA-256 为 4dd4a85104147ad569d76f90addebef8b8f6921319f541e232f985b441d61cf8。该凭证标记 headOutcome=unknown_non_429_invalid_or_slow_date，不补写原本缺失的 HEAD 事实；创建时 0 个官网请求，未更改失败 status、Stage status 或账本。

run-mca-stage-handoff.py 只有在原 Stage blocked 状态与凭证精确匹配、旧证据链和源码实现哈希未漂移、站点锁与控制器锁可取得、无 stop 文件、共享小时账本/冷却校验通过，且已到 2026-11-19 17:44:12 北京时间后，才把状态转为 waiting；该次 tick 不发官网请求。下一次 tick 重新审计后才能启动 -0006。run-mca-area-first-pages-auto.py 只放行这个特定后继批次，并要求 -0006 状态携带新凭证 SHA；先前 -0002 → -0003 链仍独立验证。-0006 若再次异常，控制器照常 blocked；没有第二次自动凭证或无限重试。

共享 fetch-mca-institutions.py 本轮未改。Stage 的 recaptureImplementationSha256 包含该文件；在这条运行链中热改会使来源实现校验失败，不能静默绕过。后续应按 mca-transient-recovery-design-2026-11-19.md 在新的版本化边界增加每次 HEAD 的状态、Date、耗时、异常类别与预算槽结构化事件；只对有完整事件证据的 200 慢/缺 Date 或明确超时做至多一次同批次重校时，429/403/未知异常仍停机。若要在当前 Stage 链中启用新 fetcher，先提交并测试旧实现 hash → 新实现 hash 的显式迁移证明，不能依赖本次未记录的 HEAD 细节。

## 离线验证与未完成项

运行命令：C:/Users/Lenovo/miniconda3/python.exe -m unittest tests.test_mca_firstpage_0005_recovery tests.test_mca_area_first_pages_auto tests.test_mca_stage_handoff -q；C:/Users/Lenovo/miniconda3/python.exe -m py_compile scripts/attest-mca-firstpage-0005-recovery.py scripts/collect-mca-area-first-pages.py scripts/run-mca-area-first-pages-auto.py scripts/run-mca-stage-handoff.py；rtk git diff --check。

离线 42 项相关测试通过；覆盖单预算槽、原 status 保留、缓存/账本篡改拒绝、精确 successor SHA、过早 tick 只读等待、到时本地 rearm、后继失败拒绝再恢复。尚未达到恢复时刻，没有运行 live 续抓，也没有证明后继批次成功。Observed 下游任务当前另存 blocked 状态，需在首屏实际完成后独立核验/恢复，不能因 Stage 本地接续就认为后续详情已开始。全国覆盖、双详情与公开生产门槛仍未完成。
北京时间 17:30:24，已有 Windows Stage 任务自动执行了一次到时前检查，LastTaskResult=0，下一次计划时间为 18:30:23；Stage 仍为原 blocked 状态，小时账本 SHA-256 仍为 d1390b3537a0320a4a830c8c7ec18bb73f604894f92cd39a6adfa1e54891b000，未见 MCA Python 采集进程。这只验证了等待分支，未验证 18:30 的本地 rearm 或后续实际请求。
