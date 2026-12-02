# MCA 交替采集续跑核验（2026-11-19）

## 目标与范围

继续全国平台的原始列表和逐家详情采集，原始文件同步到 `C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119`。本轮只调整 Windows 任务动作、生成私有派生清单并同步原件，不修改网站、公开数据投影、冻结的生产脚本、凭证、请求账本或历史失败状态。

## 已执行及证据

- 会话 23332 的定向复测退出 0：65 项通过。
- 完整 MCA 离线回归退出 0：`C:/Users/Lenovo/miniconda3/python.exe -m unittest discover -s tests -p 'test_mca*.py' -q`，524 项通过，159.329 秒。测试输出中的模拟 429/错误案例不代表本次真实采集触发限流。
- 只读子 Agent 复核交替流程、请求预算和凭证；额外 41 项定向测试通过。曾因验证调用使用相对 root 报种子不符，使用 `.resolve()` 后凭证复验通过，原件没有漂移。
- 已存在的任务 XML 备份：`data/private/mca-institutions-2026-11-18/task-backups/stage-before-interleave-20261119.xml`。
- `Eldercare-MCA-Stage-Handoff-20261119` 动作由 `scripts/run-mca-stage-handoff.py` 改为 `scripts/run-mca-stage-handoff.py --interleave-details`；Python 路径和工作目录保持原值，MultipleInstances=IgnoreNew、执行时限 P30D、每小时触发保持不变。
- 2026-11-19 18:15:54（北京时间）通过任务计划程序手动启动第二轮。上次成功完整周期为 `cycle-0001`：列表 -0006 保存 1 页，详情 inc-0001 保存 1 家的两个端点，共占 5 个请求槽；原始字节与 SHA 核验通过。
- 第二轮已进入 `firstpage-20261119-auto-0007`，18:23 时仍在运行，不能记作完整周期。新保存的单页已被独立清单构建器核验。
- 执行 `scripts/build-mca-lossless-private-lists.py --partial-observation` 和 `scripts/sync-mca-newdata.py` 成功。最近同步共 742 个文件，原始 HTTP 响应有效 456、缺历史原始字节 167、无效 0。缺历史字节不补造；同步文件数不等于机构数。
- 最近同步快照 SHA：`178cee364b0b76f1f9f83a5d11b92078013b0f19a26de418d66b84a7364a974c`。

## 2026-11-19 18:23:30 北京时间的数量

由 `scripts/report-mca-live-progress.py --json` 只读重算，state=consistent 表示已存数据的本地核验一致，不表示整个调度链没有阻断。

| 指标 | 核验值 |
| --- | ---: |
| 已验证地区首屏 | 75 / 3,289 |
| 首屏待查地区 | 3,214 |
| 首屏原始行 | 740 |
| 首屏不同 ID | 711 |
| 与历史有效列表合并后的不同 ID | 1,089 |
| 已有完整双端点详情的不同 ID | 37 |
| 已观察但仍缺完整双端点详情的 ID | 1,052 |

这是 MCA 本次采集口径，不是网站其他来源数据总量，也不是全国唯一在营机构数。第二轮仍在运行，计数会继续变化。地区后续分页和四级地区枚举尚未开始，无法据此计算全国还缺多少家。

## 限额与运行语义

列表、详情及校时共用每小时最多 60 槽、至少 60 秒间隔的账本，严格串行。18:19 的实测账本最小间隔 60.539866 秒；未修改限额、冷却或锁文件。单个子进程保存成功不等于周期已经完成；应以双阶段审计、不可变检查点和同步成功作为周期完成证据。Windows 任务 Running 时 LastTaskResult=267009 是运行中状态，不是退出失败。

## 仍然存在的生产接续风险

1. 活跃 ServerClock 的 HEAD 校时错误粒度不足，旧 -0005 原因只能确认在机构 POST 前，无法进一步证明是缺 Date、慢响应还是其他非 200。`mca_clock_v2.py` 仍是离线候选；生产 SHA 已冻结，不热替换。
2. Observed 后续调度自身仍保留 16:44:50 的 blocked 原件，原因 `RuntimeError: first-page handoff failed or disagrees`。其当前 SHA 为 `8c4c699fa047a37e8894d562b478925ccc5706e068e1c7d69dfb70e3612afdf7`。即便首屏将来全部完成，该 blocked 状态也不会自动恢复。
3. 正式详情控制器尚未接入增量详情的审计基线。只执行 `--promote-to-final` 会复制缓存，但缺正式批次链；不能直接放宽检查或伪造网络批次。

下一步必须在主任务自然到达 clean waiting 边界后，保留并审计 Observed 原失败字节，建立新的有界一次性恢复；全部列表固定后，再设计 promotion 审计基线。相关细节见 `subagents/mca-observed-continuation-audit-2026-11-19.md`。本轮未解除该阻断、未改写历史状态，未宣称全国采集全链已稳定或已经完成。

## 下一轮核查

- 检查主任务进程与 Stage phase；遇异常保留现场，不清锁、账本、冷却或恢复凭证。
- 检查 -0007 与 inc-0002 是否各自结束且通过原始响应和来源 ID 核验。
- 仅在两阶段及 `cycle-0002` 检查点通过后，记第二轮完成；随后核对 newdata 的 latest 指针与快照。
- 无后续请求异常也不能保证今后不受服务端限流或源数据变化影响。全国覆盖与公开发布均保持 nationalComplete=false、publishable=false。

本轮没有改变领域契约或公开数据结构，因此不更新长期 spec；恢复、证据及后续风险保存在本报告。
