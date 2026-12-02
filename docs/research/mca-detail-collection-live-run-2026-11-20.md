# MCA 有界详情采集：2026-11-20 首批实测

本记录仅覆盖已核首屏中的机构详情，不代表全国机构全量、当前在营或可公开发布。采集保持串行；原始回包、来源绑定和收据仅存于私有目录。

## 启动前

- `python -m unittest discover -s tests -p test_mca_detail_collection.py -q`：15/15 通过，测试全局阻断 socket；`py_compile`、`git diff --check` 通过。
- `python -B scripts/run-mca-detail-collection.py --check`：已观察 1,956 个原始字符串 ID，完整详情 61，待补 1,895；检查时滚动小时可用 57 槽。
- Windows 运行态只读探针：10 个旧 MCA 计划任务均 Disabled，其他 MCA 采集进程 0。旧 V6/V7 封存原件关键 SHA 复核一致。
- 独立审查记录：`docs/research/subagents/mca-detail-collection-review-2026-11-20.md`；结论仅放行一次小规模、有明确上限的真实批次。

## 本次运行

- 运行 ID：`detail-20261120-1322`。
- 启动命令：`python scripts/run-mca-detail-collection.py --run --run-id detail-20261120-1322 --max-ids 5 --max-requests 30`。
- 启动时 PID：`55032`，已核进程命令行与上述参数一致。
- 选定 ID：`13651`、`14294`、`00dd3f99b24948f38ae092930ca147c3`、`0282849d58d89a290159001b36aa006f`、`0282849d5a891006015ac637de450008`；均来自已核首屏，且当时未在 61 家完整集合中。
- 运行状态：`data/private/mca-detail-collection/runs/detail-20261120-1322/status.json`；私有逐家原件与收据在同一 run 的 `items/` 下。标准输出和错误日志在 `data/private/mca-detail-collection/logs/` 下同名 `.stdout.log` / `.stderr.log`。
- 截至北京时间 13:25:48，`13651` 的 HEAD 校时与两次详情 POST 共 3 槽已完成；独立执行 `--verify-run detail-20261120-1322` 返回已核 ID `13651`、`verifiedRequestSlots=3`、`runCommitted=false`。
- 截至北京时间 13:27:24，批次仍 `running`，PID 仍存在；`14294` 已有校时原件，当前已提交完整详情仍为 1 家。
- 截至北京时间 13:30:10，批次仍 `running`、错误为空、PID 仍存在；`13651` 与 `14294` 已提交完整详情，共 6 个请求槽。此时第三家还在串行批次中，不将其计为完整。

## 13:32 本地校验误报与离线封存

旧批次在第三家 `00dd3f99b24948f38ae092930ca147c3` 的三个官网请求均成功后，被本地小时账本校验误报为 `blocked`；终态 2 家已提交收据、总计 9 槽，第三家原 run 无收据。旧槽恰好在该家 HEAD 与最后 POST 之间过期。修复校验器为逐新槽重放窗口；先 RED 后 GREEN，并通过 17 项断网测试。独立审查见 `docs/research/subagents/mca-detail-rollover-review-2026-11-20.md`。

零网络的一次性封存写到 `data/private/mca-detail-collection/salvages/detail-20261120-1322.json`；证明 SHA 为 `333f04a9cbd98d0002135176cfc049c308b2b435ce64d8cc15d5396a1d05d553`。独立 `--verify` 通过，按原始字符串 ID 核实三家/9槽，旧 blocked run 原件与状态均未修改。新入口 `--check` 随后返回已观察 1,956、完整 64、待补 1,892、可用 51 槽。

## 新批次

北京时间 13:53:51 启动 `detail-20261120-135351`，PID `76948`，上限仍为 5 家/30 槽；13:54:13 状态 `running`，计划中的五个 ID 均避开已封存三家。新运行目录为 `data/private/mca-detail-collection/runs/detail-20261120-135351/`，日志在同级 `logs/`。当前仍需按该批次状态与独立收据核验，不能以进程存在视为已完成。

任何 HTTP 403/429、源漂移、原始字节/身份不一致或容量不足均应由入口停止或等待，不更换代理、不开并发、不复用失败 run ID。尚未启用自动调度或公开投影。

## 14:48 后续实测与私有镜像

- detail-20261120-135351 于北京时间 14:10:39 结束，独立校验 5 家、15 个请求槽、无错误。detail-20261120-141223 于 14:29:22 结束，同样独立校验 5 家、15 个请求槽、无错误。详情核心 check 随后为已观察 1,956 个原始 ID、完整 74 家、待补 1,882 家。
- newdata 的 detail-collection 独立 sidecar 已同步并独立验证：12 个已提交详情 item、1 个单独封存 item、104 条文件路径，快照 SHA-256 为 8c7210d2f0206d9482f2a57d5d38dddc14c99f9acf35f4f30e3ce24bb90a692c；原 newdata 根 latest.json 的哈希未变。
- 地区首屏灰度 area-20261120-143101 完成 1 页/2 槽；随后 area-20261120-143505 完成 5 页/6 槽。列表只读 check 为 3,289 个种子、222 个首屏、3,067 个待首屏、5,952 个已知待续页；6 个新页共出现 60 个此前不在旧详情队列的候选字符串 ID。它们尚未接入正式详情队列。
- newdata 的 area-page-observations 独立 sidecar 已同步并验证：2 个已封存 run、6 页、12 条文件路径，快照 SHA-256 为 3825339a97d3d62686b25de7fef93b478cb4ffebb1b670c48ccaea6ed54cc034；原根 latest.json 未变。
- 86 项相关断网测试、py_compile 与 git diff --check 已通过。北京时间 14:47:16 启动独立单批详情调度 detailauto-20261120-144716，PID 65492，初始完整 74 家；其子批 detailauto-20261120-144716-0001 在 14:47:47 为 running。该批须待终态和镜像 SHA 复核，不能提前计作完整。

## 15:19 自动详情与新页单家灰度

- detailauto-20261120-144716 已终态 batch_limit_reached，无错误；子批 detailauto-20261120-144716-0001 独立核验 5 家/15 槽。newdata 的 detail-collection sidecar 已由调度器同步，独立只读验证为 17 个已提交 item、1 个封存 item、144 条文件路径，快照 SHA-256 为 37667e820398360b140b9bc58334ba6f65373081506e677575df538de2c23f17。旧详情核心 check 为完整 79、待补 1,877，发布标志仍 false。
- 新地区页隔离详情入口在单家灰度前只读 check 为 60 个候选、0 完整。newpage-20261120-151243 于北京时间 15:16:39 结束，独立核验 1 家/3 槽；newdata 的 newpage-detail-collection 独立 sidecar 已同步并逐字节验证：1 个已提交 item、11 条文件路径，快照 SHA-256 为 2de21d147ec832376277138233014033e3453118ce44f2fd07564ef22cdffa77。旧 newdata 根 latest.json 哈希未变；旧详情核心仍为 79 完整，新页候选为 1 完整/59 待补。新页详情未进入公开投影。
- 北京时间 15:18:41 再启动旧已观察队列的单批自动续采 detailauto-20261120-151841，PID 3300，上限 5 家/30 槽。15:19:15 调度与子批均为 running、0 已提交、无错误；须在终态后读取状态、收据和镜像 SHA，不能把计划数算作已采完。
