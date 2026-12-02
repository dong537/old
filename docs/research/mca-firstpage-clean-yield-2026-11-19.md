# MCA 首屏控制器的显式批次让出

日期：2026-11-19。此改动只增加控制器的可选批次边界，不访问官网，不修改 Stage、恢复凭证、Fetcher、共享请求账本或 Windows 任务。

## 目标与接口

默认行为仍连续运行，已有完成为 0、失败为 2、人工停止为 3、批次上限为 4。新增参数：

- `--yield-after-clean-batches N`：0 表示原连续模式；1–9999 表示本次调用核验 N 个干净的部分批次后，以专用退出码 5 让出控制器锁。不会把失败、429 或人工停止作为干净边界。
- `--batch-max-areas`：每个子批次的地区上限，1–20，默认 20。
- `--batch-max-requests`：每个子批次的请求槽上限，1–20，默认 20。校时仍由原 Fetcher 计入同一请求预算，间隔与抖动仍为 60 秒、10 秒。

单次试采参数为 `--yield-after-clean-batches 1 --batch-max-areas 1 --batch-max-requests 2`。这些参数本身不会启动任何任务；旧 Stage 尚未适配时不得直接把退出码 5 当作成功或普通失败。

## Source of Truth 与校验

来源仍是完整官方地区树、种子文件、保存的原 HTTP 字节、首屏共享 manifest 与子批次状态。显式 yield 模式在启动子进程前持站点锁重算已有缓存与 manifest；子进程返回干净部分状态后再次持站点锁重算。除了原有来源 SHA 与恢复凭证，还核对：

1. 种子及以前的每页观察记录没有变化。
2. status 的 reusedCache、newlySaved、pendingAreas 与实际前后缓存差值完全一致。
3. 新增页对应启动前尚未完成地区的连续前缀；lastAreaCode 与 attemptedAreas 对应实际最后尝试的地区。
4. 只有明确 requestBudgetReached 的干净预算停止允许“已尝试但尚未保存”的一页，包含新增零页的情况；请求槽计数不能越过本次上限。
5. 返回前重读 status 和 manifest，拒绝校验中发生的变化。

退出码 5 的 JSON 包含 lastRunId、pendingAreas、sourceSeedSha256、manifestSha256、lastStatusSha256、cleanBatchesThisInvocation。这里的 manifest SHA 是该边界的共享文件字节哈希，后续批次会改变共享文件；上层持久化检查点时须同时保存当时的 manifest 原字节。控制器不创建新的采集 manifest 格式，不更改历史状态。

完成路径继续返回 0，优先于请求的 yield；默认连续模式未新增部分批次校验开销。现有 -0002、-0005 精确恢复检查没有放宽，Stage 仍须提供原来的 running 与凭证链。

## 验证证据与限制

新增测试先运行失败，原因为缺少新 CLI 参数；实现后通过。测试用真实地区树、原始响应写盘、实际 collector 和缓存验证，仅隔离 HTTP 传输及子进程启动，不向官网发请求。

```powershell
C:/Users/Lenovo/miniconda3/python.exe -m unittest tests.test_mca_area_first_pages_auto tests.test_mca_area_first_pages tests.test_mca_firstpage_0002_recovery tests.test_mca_firstpage_0005_recovery -q
```

45 项离线测试通过，其中 auto 共 26 项，新增 12 项覆盖单批让出、N 批、默认续行、完成优先与完成态 manifest 重审、manifest 漂移、status/页差值及最后地区错配、原字节缺失、零新增预算停止和参数边界。共享账本在预检后被其他站点请求占满时，collector 对首个地区记一次尝试、零新增页并设置 requestBudgetReached；控制器核验后返回 5。伪造 attemptedAreas=0 的部分状态仍拒绝，避免放宽真正错误。尚未做新的官网试采；不据此宣称校时故障已恢复、详情已新增或全国采集完整。本次为特定采集任务增加边界，无长期领域 schema 变更，故未更新长期 spec。
