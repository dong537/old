# MCA V3 交接后的三级子节点探测入口（2026-11-20）

## 目标与范围

在独立终态首屏控制器完成并经 V3-to-observed 预检返回 ready_for_handoff 后，逐个探测官网三级地区的子节点，为四级 overlay 提供原始证据。当前任务只实现与离线验证新版入口，不启用任务、不访问官网、不修改旧 probe、旧 observed/V3 状态、共享账本或现有私有缓存。现有旧 observed handoff 为 blocked，不能伪造其 finished 状态。

## 数据与模块边界

V3 首屏交接凭证、终态首屏原件、独立终态控制器完成凭证和官网地区树是上游 Source of Truth；新版脚本在每批及每次请求前后重算 verify-mca-v3-observed-preflight.py 的 ready_for_handoff，并复核 run-mca-final-firstpage-v1.py 的 finished_verified，将两者的摘要共同绑定为 sourceHandoffSha256。复用旧 probe-mca-level3-children.py 的纯函数：地区树计划、响应校验、已有缓存审计、批次连续性以及进度文档；不复用其 run_batch，因为其中硬编码旧 stage-handoff.status.json=finished 门禁。新脚本的运行逻辑与旧探针等价，但用 V3 交接门禁替代旧状态门禁。

输出沿用私有 area-level3-probe-20261119 目录与既有 manifest 结构，以便后续四级 overlay 离线审计复用；额外记录 sourceHandoffSha256 于每批状态和 manifest，续批逐一核对。不得将这里的子节点数当作机构数。首页首屏、三级探测、四级 overlay、后续分页和详情的完成状态分别验收。

## 请求、错误与恢复

显式 --execute --batch-number 才进入请求流程；默认只读报告门禁结果。每批最多 20 个三级父节点、20 次请求，串行间隔至少 60 秒，使用共用站点锁、控制锁、滚动 60 次/小时账本与 429 冷却。每个请求前后再次完整核对终态交接 SHA、终态控制器凭证与原始首屏，防止源漂移后继续发请求。共享站点锁和控制锁阻止另一探针并发；运行态审计阻断已列入旧采集器清单的进程，且仅在清单未来包含新版探针时排除持有锁的当前 PID。只有明确的预算用尽且本次请求未发出才视为干净让出；403/429、业务错误、未知异常或中断均使批次 blocked、记录私有状态并停止，无自动重试或切换地址。进程强杀留下 running 状态，下一批必须人工审计，不能盲目重发。

当前新版入口**不自动运行**。上线下一阶段前仍需审查终态控制器与此入口的真实组合、旧任务停用、限额账本和一次有界灰度；四级 overlay 虽能消费同目录，仍应新增 V3 上游凭证复核门禁，不能单凭旧目录名认定来源。
