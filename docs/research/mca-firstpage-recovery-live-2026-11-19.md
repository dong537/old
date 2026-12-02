# 全国养老平台首屏采集恢复记录（2026-11-19）

## 目标和范围

继续用户已授权的公开养老机构数据采集，从已核验的未缓存地区接续。此次仅修复本地首屏控制器对已审查失败批次的接续；不放宽官网限流、预算、来源校验或公开发布门槛。

## 失败现场

- `firstpage-20261119-auto-0002` 于北京时间 2026-11-19 15:13:41 在校时 HEAD 阶段以 `URLError` 结束，`rateLimited=false`。底层网络原因未被旧日志保留，不能进一步断言是 DNS、TLS 或超时。
- 按当前代码顺序，失败在构造该地区签名 POST 前发生。原状态保留失败，没有改写为成功。
- 恢复前地区树有 377 份响应，生成 3,289 个地区查询种子；首屏缓存 31 页，尚余 3,258 个地区。
- 原失败状态 SHA-256：`3edf5563d2a04abfa0c9bf9e8989552d850fee247e281153933117cbe76590b2`。
- 恢复前首屏 manifest SHA-256：`003bd4e035a3915198c02d447f163f7a0f2f695331fe3a55b63e6e5e14da4e63`。
- 原 Stage 阻断状态 SHA-256：`e2b0f8c929ba7c02f9b8adc373c1545ad086852a92282d90b897cae260d4a55c`。

## 本次变更和验证

新增 `attest-mca-firstpage-0002-recovery.py`，只针对此失败生成冻结凭证；控制器和 Stage-Handoff 核对凭证，并将其 SHA 贯穿 `waiting → running → 后继批次`。只允许 `-0003` 使用此恢复入口；新错误仍停止。

真实离线验证：

```powershell
C:/Users/Lenovo/miniconda3/python.exe -m unittest tests.test_mca_firstpage_0002_recovery tests.test_mca_area_first_pages_auto tests.test_mca_stage_handoff tests.test_mca_area_first_pages -q
```

结果：50 项测试通过，退出码 0；四个变更脚本 `py_compile` 通过，`git diff --check` 通过（有仓库换行提示）。测试涵盖冻结证据、原件漂移、429 阻断、缺失/错误恢复链以及 Stage 到后继状态的传递。

## 现场执行

- 北京时间约 15:58 创建恢复凭证，命令报告 `requestsSent=0`。
- Stage 首次接续仅写 `waiting` 并退出，未发送官网请求。
- 凭证 SHA-256：`9b9e6314216ac8a90e0d44754d14c62718598e0981891edea52e5df51852ee4b`。
- 北京时间约 15:59 启动既有 Windows 任务 `Eldercare-MCA-Stage-Handoff-20261119`，确认只有一个 Stage、一个控制器和一个采集子进程，后继为 `firstpage-20261119-auto-0003`。
- 新页面继续使用单线程、60 秒基础间隔加 0–10 秒抖动、每批最多 20 个预算槽、全站滚动一小时最多 60 槽；HEAD 也计费，429 停止并执行冷却。
- 已实际复核恢复后的 `659900000000` 返回 0 条、`110101000000` 返回总计 16 条且首屏 10 条；保留原始响应并通过哈希/查询/分页校验。0 是该查询当时的返回，不能直接推断当地没有养老机构。
- 本记录写入时，活动 manifest 已到 35/3,289 个地区首屏、待采 3,254；`-0003` 新保存 4 页，仍运行，`error=null`、`rateLimited=false`。

## 当前限制和下一步

这只是恢复后的连续短时成功，不能称为长期稳定，更不能称为全国已抓全。地区页、列表行、独立机构 ID 和完整详情是不同计数。后续分页和逐家详情尚未开始；MCA 私有缓存尚未进入现有公开前台。独立只读审计未找到能安全跳过父级查询的证据：省级结果含区县记录，也存在直接归属省级代码的记录；当前运行不热改请求逻辑。后续依旧以实时状态和覆盖审计为准。

## 下游交接

`observed-stage-handoff` 历史状态为 `blocked/stage=null`，原因是地区树与 Stage 首屏交接竞态；原状态与备份 SHA-256 同为 `df8b78f6c5dcd0648c7cc20db5cb44e27398e48246fc7678a7a6464b9bc63dce`，地区树终态 manifest SHA-256 为 `e6de0958a15f7137e8801b45962a5c3b5b06f0d48c8730001205a7ae517e11b8`。核对下游无子批次、日志或数据目录后，生成五字段私有凭证，SHA-256 为 `573afaf89e15444cdfe5d70e6c368552e75b6a39f540af6127b651cbde77e7d6`。

人工执行一次 Observed-Handoff，仅把它转为 `waiting/first-pages`；再次执行仍返回等待，原因是首屏采集正在运行，且下游仍无采集痕迹。随后启用既有 `Eldercare-MCA-Observed-Stage-Handoff-20261119` 五分钟定时任务；它的 `IgnoreNew` 与两小时单次上限沿用原设置。此操作未让分页或详情提前开始；首屏完成后，仍需验证下游首批状态和数据。

## 恢复批次验收（北京时间 16:21）

`firstpage-20261119-auto-0003` 已以干净预算中断结束：`exitCode=1`、`requestBudgetReached=true`、`requestsThisRun=20`、`newlySaved=19`、`rateLimited=false`、`error=null`，且状态保留恢复凭证 SHA。首屏 manifest 已到 **50/3,289**，待处理 **3,239**；这 50 是地区首屏页数，不是机构数。后继 `-0004` 已自动创建并进入 `running`。Observed 定时任务在 16:19:48 的首次自动检查结果为 0，仍等待首屏完成。

电脑休眠或断网仍可能中止本地采集；本轮未更改系统电源设置。遇新错误保留现场，不能套用本次凭证反复重试。

## 分页能力与准确性复核

离线核查已保存的官方 JS chunk（`data/private/mca-institutions-2026-11-18/static-js/chunk-3d5896b7.22ca4f71.js`，SHA-256 `fbacdc322a8ca108c4ed0327113ee9c8d5ab44b56b4f12fd940891ef8bd577c1`）及现有请求样本：`checkSort` 在页面标为“入住率”排序，并非机构 ID 稳定排序；列表使用 `current,size,areaCode` 的页号请求。此份 chunk 和样本没有证明存在稳定游标、冻结快照、仅本级直属机构筛选或批量导出能力。广东省首屏混有省级直挂与区级记录，不能通过只查叶节点缩减查询而声称无遗漏。这是已保存证据的边界，不代表官网其他渠道一定不存在。
