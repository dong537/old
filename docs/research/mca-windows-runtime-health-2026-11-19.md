# MCA 本机运行健康检查（2026-11-19）

## 范围与运行方式

从项目根目录执行 python scripts/check-mca-windows-runtime.py。脚本只读私有缓存、Windows 任务计划和 Python 进程表；不访问官网，不修改采集状态，不重启任务，也不写健康日志。输出仅含阶段、数量、时间和固定错误码，不含进程命令行、机构详情或原始错误文本。

它复用 mca-collection-health.py 的来源响应审计、429 冷却及滚动小时预算口径，再确认任务动作和 Stage → 首屏控制器 → Collector 的 PID 父子关系。采样前后各读一次本地进度及进程；若采集正在改变状态，重采一次，仍不稳定就以 snapshot_changed_during_read 退出，避免把非原子快照判为健康。

## 判定与限制

- 退出码 0：当前采集链可核对，或明确处于小时预算等待、下游定时 handoff 等待。任务运行时的历史 LastTaskResult 不单独判为失败。
- 退出码 1：任务动作或进程链异常、running 状态没有相应进程、429 冷却、被阻断，或预算可用时连续 15 分钟无已验证新响应。
- 退出码 2：本机状态读取失败，或双读取样持续变化，无法得出可靠结论。所有异常均保留非零退出和固定错误码，需人工查私有状态与任务历史。
- 新子进程启动可有 2 分钟核对宽限。没有进程时不会自动清除 running 或重复发送请求。
- 仅核对本机运行，不认证全国覆盖、详情完整性或发布资格；snapshotVerified、nationalComplete、publishable 始终为 false。休眠及断网时它本身不会唤醒电脑或恢复采集。

## 现场只读验收

2026-11-19 16:37（北京时间）运行结果为 healthy / first_pages_collecting，首屏缓存 64 / 3,289 个地区，余 3,225；Collector 父子链在运行，最近可验证响应距检查约 5 秒。此计数是地区首屏页，不是养老机构数；后续分页和详情尚不能据此认定完成。

验证命令：python -m unittest tests.test_mca_windows_runtime tests.test_mca_collection_health -q、python -m py_compile scripts/check-mca-windows-runtime.py tests/test_mca_windows_runtime.py、git diff --check。未注册新的定时任务，现有采集进程与任务设置未改动。
