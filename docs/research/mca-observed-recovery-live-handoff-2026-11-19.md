# MCA Observed 恢复维护窗口（2026-11-19）

## 当前目标

原 Observed handoff 被 2026-11-19 16:44:50 的派生旧错误锁住；主 Stage 已改为单实例、每 5 分钟检查，但在 19:05 启动第 3 轮后不能安全改 Observed 状态。只在主 Stage 当前轮自然完成且检查点为 clean waiting 时，运行已审的一次性离线恢复；之后恢复两个计划任务。全程不改变网站请求限额、不停止当前采集进程。

## 已执行的可回退动作

- 19:07:54 之前导出 Stage 任务 XML 到私有 task-backups/stage-before-observed-recovery-pause-20261119.xml，SHA-256 为 b6c03e1b19a557495473f90a86cfa5d6fd0220658cba1066b71eb354caf8d951。
- 调用 Disable-ScheduledTask 只停用 Stage 后续触发；XML Settings.Enabled=false。运行中的 Stage Python 进程 PID 18652 仍存活，任务计划程序会暂时显示 Running；此状态不等于未来触发仍启用。Observed 任务此前就是 Disabled。
- 在私有 task-backups 写入 observed-recovery-watcher-20261119.ps1，SHA-256 为 5795134e700a33452f97a8113a6c7725721b73647df25c59d82c44ddfb54bc41；PowerShell AST 解析无语法错误。19:11:34 以隐藏窗口启动一次性守护进程 PID 19232，初始日志在私有 batch-runs/observed-recovery-watcher.log。

## 守护条件与后续核对

守护仅观察既有 Stage PID 18652，不发官网请求。它要求进程自然退出、Stage 为 first-page-controller/waiting、已完成至少 2 个不可变周期；然后运行恢复工具的只读预检与显式 --apply。恢复工具自己取得 Observed、Stage、Controller 和站点四把锁，复核旧失败原件、enable、checkpoint、地区树、种子、账本与冷却，备份原状态，最后原子改为 waiting/first-pages。只有本地迁移复验通过才启用 Observed 和 Stage 两个计划任务。守护最多等 120 分钟；若仅超时则恢复 Stage 定时任务，Observed 保持原状；其它错误保留现场并记录日志，不伪造成功。用户或后续 Agent 应查看该日志、两项任务 XML Enabled、Stage/Observed status、活跃进程及请求账本，而不能仅凭 PID 或任务上次退出码判定恢复成功。

19:13 的读样：Stage 仍在 firstpage -0008，已占 7 个请求槽、保存 6 页；守护进程仍存活。此文档记录维护窗口，不宣称恢复已经成功或全国采集完成。

## 19:56 恢复结果与再次验证

- 第三轮增量详情批次 inc-20261119-0003 自然结束：25 次请求、新增 12 个完整双端点详情、累计 25 个增量完整详情；rateLimited=false、error=null。Stage 进入已审 cycle-0003 干净 waiting 检查点。
- 守护日志于 19:54:42 记录干净边界，于 19:54:51 记录 Observed 已恢复、两项计划任务均重新启用；守护自身没有请求官网。旧失败状态已由一次性恢复工具备份，并保留凭证指针，未删除失败证据。
- 19:56 只读复核：两项计划任务 Enabled=true；Observed 状态为 waiting/first-pages，凭证指针的 SHA-256 为 4035129915b1d55f25443192d5a465f7a480c15289d059dfef47572c35db35a4；独立调用 handoff 的离线凭证校验返回 verified=true。Stage 已再次进入 first-page-controller/running，健康检查为 healthy/first_pages_collecting、退出码 0。
- 全套 MCA 离线回归 579 项通过；npm test 和 typecheck 退出码均为 0。本地浏览器验证山东济南的 135 条历史官方来源记录及详情可见，控制台 0 error。上述结果只证明本地预览和当前调度恢复，不证明全国完整、当前在营或 MCA 字段已可公开发布。
- 20:01 再次只读核对：Observed 定时任务已触发一次且正常返回 waiting/first-pages（原因是 Stage 正在采集），恢复凭证指针未丢；Stage 健康检查为 healthy/first_pages_collecting，最近有效响应距检查约 7 秒。已审地区首屏 112/3,289，历史与新增列表合并观察到 1,426 个不同 ID，其中 61 个有完整双端点详情、1,365 个尚缺详情；这些均为局部观察，不是全国机构总量。
