# MCA 有界详情采集入口独立审查（2026-11-20）

状态：**最终复审允许启动一次有界 --run**；入口会再次检查运行态、队列、预算与冷却，任何不满足即停止。审查不发送官网请求，不修改采集原件。本文件前两轮章节保留历史问题记录，以末尾最终结论为准。

## 取证结果

- 真实只读 --check：exit 0；ready、已观察 1956、已完成 61、待补 1895、共享余量 57；三个发布标志 false。
- 断网单测：11 项中 2 FAIL、1 ERROR。测试用临时根且阻断 socket；未发官网请求。

## 初轮阻断项（均已修复）

1. **收据过早提交**：scripts/run-mca-detail-collection.py:409-414 先写逐家 receipt，之后才 verify_item；无效回包 ID/原始字节/账本会留下看似提交的 receipt。应先对无 receipt 的原件完整校验，成功才独占写 receipt，写后复核。test_invalid_identity_is_audited_before_receipt_commit 现 FAIL。
2. **账本原字节丢失**：:401-402 和 :407-408 把前后账本 JSON 解析后 canonical 写入，无法证明原始账本字节。改为逐字节独占写入并回读 SHA，同时校验 schema。test_ledger_snapshot_preserves_original_bytes 现 FAIL。
3. **running 只读核验不可用**：_verify_run():293-311 强制要求 finished/waiting 及批次 receipt，正在运行时已提交逐家前缀也不能查看。running 应仅验证已有 item receipt 的完整前缀，明确标记未提交当前 item/整批未完成，绝不当成整批 verified；inspect 不得把活动 run 计入已完成历史。test_running_verification_only_covers_committed_completed_prefix 现 ERROR。
4. **生产请求前缺旧任务/进程静默门禁**：:365-405 只检查队列、缓存、冷却、账本与三锁，不调用现有 attest-mca-v5-cycle3-short-id-v6.py:522 observe_runtime() 或 mca-windows-probe-v5.py:148 observe_quiet_runtime() 检查旧计划任务 Disabled、无其他采集进程。应在生产入锁前、入锁后和每家请求前做运行态检查，临时根只准显式 fake observer，生产拒绝注入。
5. **失败状态/计数可能丢失**：:421-438 捕获首因后又执行诊断读取、limiter.trip、rate-limit 写入，任一二次异常会越过最后 status 写入；:373-385 的目录、plan、初始 status 写入在 try 外，半写后无 blocked status。先保存首因与已占槽，再尝试辅助冷却；辅助失败需可见，不得覆盖首因。半写保留且禁止原地续跑。

## 其他核验

- :225-286 要求事件数等于请求槽。需用真实事件形态覆盖 3–6 槽，包含一次显式签名过期恢复、HEAD/POST 的 403/429 即停及冷却。
- :95-109 生产根拒绝依赖注入方向正确；正式入口只接受固定 root、已核 ID、固定端点和预算。旧 V5/V6 blocked/stop 必须冻结，三个发布标志保持 false。

修复后须重新跑断网测试、真实只读 --check，复核 receipt 提交前后路径和生产准入，才能解除真实 --run 阻断。

## 中途复审（作者首轮修复后，历史记录）

- 我独立重跑同一断网测试：11/11 通过，exit 0。先前第 1–3 项的红灯已变绿：scripts/run-mca-detail-collection.py:422-437 用 write_raw 保留前后账本原字节，先 verify_item(候选 receipt) 再独占写 receipt 并复验；:293-334 的 --verify-run 可只读检查 running/blocked 的已提交前缀，并返回 runCommitted=false。运行中的未提交 item 不计入前缀。
- **生产静默门禁仍未实现，阻断真实请求**：最新版 :383-426 在锁内直接运行 collect，未观察 Windows 旧计划任务状态和其他 MCA 进程。全文搜索 runtime/observe/task/process/stop 也没有对应门禁。三锁只保证合作采集器串行，不能证明旧任务禁用。应先接入已有 V5/V6 只读探针，生产不可注入替代；入锁前、入锁后、每家请求前检查。测试需模拟任务 Enabled/未知或他进程存在，断言 transport 零调用。
- **失败二次异常仍可能覆盖首因与状态，阻断真实请求**：最新版 :445-462 捕获错误后在最终 status 写入前读取 diagnostics、调用 limiter.trip、写 rate-limit；这些动作任何一个失败就跳过 status。并且 :394-406 的 run 目录/plan/status 初始化仍在 try 外，可能留无 blocked status 的半写。应先持久化原错误与已占槽，再以独立保护执行诊断及冷却，附加辅助错误；写入失败要向 CLI 明确报告并保留半写，绝不能误报完成。
- **失败请求的账本 after 未冻结**：:428-429 仅成功后保存 ledger-after，collect 在已占 HEAD/POST 槽后抛错时 :445-462 未保存失败时共享账本原字节。未来共享账本滚动将无法独立复算本次失败占槽。应在失败收尾中独占保存失败后账本原字节，并将 SHA 与已占槽计数绑定 blocked status；不能让该取证动作的二次异常覆盖首因。
- running 返回对象当前同时包含 verified=true 与 runCommitted=false（:333-334）；建议把 verified 命名成 verifiedPrefix 或限制 verified 为整批提交，防下游误解。此项不单独阻断手动运行，但应确保最终输出语义清晰。

因此目前是 **11/11 断网测试通过，但正式请求门禁尚未满足，不可启动 --run**。我再次实际执行 --check，exit 0，1956/61/1895、余量 57；运行前仍须再做真实只读检查。

## 最终独立复审与放行范围

- 我对最终脚本独立重跑断网单测，15/15 通过、exit 0；python -m py_compile 脚本 exit 0；真实只读 --check exit 0，ready，已观察 1956、已完成 61、待补 1895、共享余量 57，三个发布标志 false。测试拦截 socket，审查过程 0 官网请求。
- 收据现在于原始端点、ID、请求事件与账本验证通过后写入，再读回验证（scripts/run-mca-detail-collection.py:483-512）；前后账本保留原字节（:496-503）；running/blocked 只读 --verify-run 仅核已提交逐家前缀，runCommitted=false（:305-346），旧 blocked run 在 inspect 中阻止后续新批（:349-362）。
- 生产根拒绝替换 transport、时钟、锁、运行态观察等安全依赖（:98-112）；quiet_runtime 复用现有只读 Windows 探针，要求旧任务全部 Disabled、无其他采集进程（:216-224），于入锁前、锁内和每家请求前重复检查（:444、451、489）。父 agent 另行报告真实 observe_runtime：10 个任务 Disabled、0 个采集进程；我未独立运行该 Windows 探针，但正式 --run 会重查。
- 初始化半写进入 blocked status（:464-479）；请求失败先落首因与已占槽 status，再隔离保存失败后的 ledger-after 原字节、诊断与冷却；辅助失败追加可见 auxiliaryError，不能覆盖首因（:383-430）。15 项测试覆盖已有数据去重、批次/小时余量、短 ID、伪运行态、半写、二次诊断故障和失败账本不覆盖。
- **判定：允许主进程执行一次小规模、串行、明确 N/M 上限的真实 --run。** 不授权自动调度、分页、补首屏、全国完整性声明或公开投影。若运行态探针、冷却、预算、源漂移或 HTTP 检查失败，保留 blocked 原件并停止，不重用 run ID。
- 非阻断剩余项：--check 只显示队列与预算 ready，未执行运行态探针；真正请求入口会 fail-closed。running 的返回仍含 verified=true 与 runCommitted=false，调用方须以 runCommitted 判定整批完成。失败 ledger-after 原字节已落盘，但 blocked status 尚未单独记录该文件 SHA；后续若需长期审计链可补独立事故凭证，不得改本次冻结现场。
