# MCA 下游交接竞态与一次性恢复（2026-11-19）

## 现场与根因

地区树于北京时间 14:19:38 提交干净终态。Observed-Handoff 每五分钟检查一次，先于 Stage-Handoff 在 14:20:52 从历史树错误恢复；当时 Stage 的旧状态仍为精确的 RuntimeError: area tree failed or rate limited; no next-stage request。旧 first_ready() 对上游所有 blocked 一律抛错，Observed 因而将自己写成 blocked。后续 tick 又把原始原因覆盖成通用 prior running or blocked stage requires manual audit。此竞态没有启动 Observed 子批次；首屏采集始终由 Stage-Handoff 单链执行。

## 修复边界

- 仅当上游 Stage 状态是已知旧树前置错误、阶段树及最终批次已验证、无任何 Observed 下游痕迹时，first_ready() 返回等待。其他上游 blocked 继续报错。
- 当前通用 blocked 状态只可用外部生成的一次性恢复凭证解除。凭证必须绑定该状态原字节 SHA-256、只读备份的同一字节、终态树 manifest SHA-256 和最终树批次 ID。运行时重新核对 Stage 已处于受控首屏阶段、根原文补采完成、种子批次上限一致，且 Observed 没有任何子批次日志或数据目录。
- 通过凭证的本次 tick **只写本地 waiting 状态并退出**，不调用后续阶段或发出 MCA 请求。下次 tick 仍须通过现有 first_ready()。状态字节改变后，旧凭证自然失效；凭证或备份缺失/不符时保留原 blocked 文件原字节，不自动清空。

## 外部凭证格式与验收

凭证固定存于私有目录 batch-runs/observed-first-page-race.recovery.json，只能由审阅现场的操作者创建，采集脚本不生成它。JSON 对象仅有五个键：schemaVersion=1、kind=observed-first-page-race-recovery、priorStatusSha256、treeManifestSha256、treeFinalRunId。后面三个值分别取当前阻断状态的原字节 SHA-256、终态地区树 manifest 的原字节 SHA-256、已验证最终树批次 ID。

状态原字节备份须保存在 task-backups/observed-stage-handoff-blocked-<状态SHA前16位>.json。生成凭证前，确认 Observed 定时任务停用且未运行，Stage 首屏控制器仍在运行，备份与当前状态逐字节相同，终态树与根原文补采无漂移。运行恢复 tick 后，核对 waiting/first-pages、无新 Observed 子进程或请求、首屏任务仍在运行，再恢复 Observed 定时任务。不能拿这份一次性凭证处理后续其他错误。

本方案只修复交接竞态；全国覆盖、分页稳定性、逐家详情、字段审查和公开发布仍各有独立门禁，未因此变为完成。
