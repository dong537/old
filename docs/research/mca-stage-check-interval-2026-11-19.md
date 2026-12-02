# MCA Stage 检查间隔调整（2026-11-19）

## 目标与范围

仅将 Windows 计划任务 Eldercare-MCA-Stage-Handoff-20261119 的重复检查间隔从每小时改为每 5 分钟；不手动启动任务，不改采集脚本、私有采集状态、限速策略或既有运行进程。

## 变更与回退依据

- 变更前导出的任务 XML 备份：data/private/mca-institutions-2026-11-18/task-backups/Eldercare-MCA-Stage-Handoff-20261119-before-5min-20261119.xml（Git 忽略目录，1,747 字节）。
- 备份 SHA-256：e08988cdd0b3b7eb3b42745a5d3203fbd72e6bf7df4b7ac9707969088dc63eb4。
- 唯一 XML 差异是重复间隔由 PT1H 改为 PT5M。将变更后导出的 XML 中 PT5M 还原为 PT1H，结果与备份逐字相同。
- 原有开始时间 2026-11-19T06:30:23+08:00、持续 P180D、StopAtDurationEnd=true、MultipleInstancesPolicy=IgnoreNew、运行上限 P30D 均保留；账户、设置和截止期也因上述 XML 比对保持不变。
- 动作保持为 C:/Users/Lenovo/miniconda3/python.exe scripts/run-mca-stage-handoff.py --interleave-details。需要回退时，以此备份 XML 恢复原任务定义；本次未执行回退。

## 运行核验

- 2026-11-19 18:41:51（北京时间）查询：任务状态 Running，重复间隔 PT5M；最近一次计划触发为 18:40:24，下次为 18:45:23。18:40:24 的 LastTaskResult 为 2147946720，记录原始值，不据此推断采集进程退出。
- 变更前已运行的 Stage 进程 PID 16508 在上述核验时仍运行，命令行为原动作；没有观察到第二个 Stage 进程。2026-11-19 18:39:59 曾观察到其增量详情子进程 PID 50556。
- Stage 跨子进程单例锁与任务的 IgnoreNew 设置防止重复 Stage；采集器另有控制器锁和站点锁。共享账本仍是滚动 3600 秒 60 次；子进程 interval=60、jitter=10。调整任务检查频率不提高采集请求额度。
- 未手动启动任务，未更改运行中的进程、采集脚本或私有采集状态。

## 健康检查局限

只读脚本 scripts/check-mca-windows-runtime.py 返回 attention/stage_task_action_mismatch。其 _task_action_ok 仅接受不带参数的脚本名，而此任务原本就带 --interleave-details；变更前后 XML 比对确认动作未变。本次范围不修改该健康检查脚本。
