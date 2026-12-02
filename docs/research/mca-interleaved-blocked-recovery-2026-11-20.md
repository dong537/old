# 四通道控制器首批后停机：离线审计与恢复边界（2026-11-20）

## 目标与范围

仅处理 `cycle-20261120-live1` 在首批后因 `RuntimeProbeError` 阻断的问题。保持旧控制器、子批、共享账本和镜像原件不变；独立证明已经封存的一批 5 个首屏、6 个请求槽及镜像，才允许**新 run ID** 经过原有预检继续。本文不宣称全国完成、可发布、当前在营或接口稳定。若出现其他 blocked run，仍要求单独人工审计。

## 已证事实与无法回推的原因

- 旧控制器 `status.json` SHA-256 为 `259953cc37fcbc66962ac1bb8a71161210676272e25cdf10e6b2e0be911d17b1`，记录唯一 `f0001` 子批、5 页、6 槽，随后 `phase=blocked`、`errorType=RuntimeProbeError`。旧状态无 probe stage/reason，无法从异常类型反推究竟是 Windows 任务查询、进程查询、超时还是另一个采集进程。
- 子批 `cycle-20261120-live1-f0001` 处于 `finished`，5 页响应和 receipt 已封存；receipt SHA-256 为 `662fcf65680a6fdea165bfefe87bfc18b5eed1871487dd33d287790046503429`。列表权威校验返回已观察首屏 227、无总数/分页长度/重复 ID 异常。
- 独立 area-page 镜像核验 `verified=true`，快照 SHA-256 为 `24fc03292593bbe79affe48d0eb6ec7d1d4b1d49865316c42892ce510d50a762`，其中恰含该子批 5 页及 plan/status/receipt 共 8 个文件。2026-11-20 15:51 前的共享账本在该子批起止时间内有 6 槽。账本会滚动更新，最终证据应在封存时复制并钉选当时的 SHA，不依赖后来变化的 live 文件。
- 错误边界位于首批 checkpoint 已原子写入后的下一次 `progress()` 探针检查。因旧状态只记录类型，不能证明具体 `stage/reason`，也不能据此判断站点风控或限流。

## 数据流与接口

权威源依次为：地区种子和已封存响应 → `run-mca-area-page-observations-v1.py` 的逐页响应校验 → `sync-mca-newdata.py` 的逐字节镜像校验 → 控制器 checkpoint。共享请求账本只用于证明窗口内实际占用，不作为机构资料。

`attest-mca-interleaved-blocked-v1.py` 提供 `--check`（只读）、`--seal`（唯一一次写入私有 attestation）和 `--verify`（只读）。生产路径与旧 status、子 receipt、镜像快照 SHA 在脚本内固定；`--seal` 还要求无其他 MCA 进程、镜像当前指针匹配，并复读账本以拒绝中途漂移。输出仅含 SHA、5 页/6 槽和三个持续为 false 的发布标志，不输出机构详情或进程命令行。证明保存在 `data/private/mca-interleaved-controller/attestations/cycle-20261120-live1/` 的原始账本副本和 `proof.json`；旧原件不修改。

新控制器只对该**精确旧 run ID** 调用 `verify_attestation`：每次重新检查旧 status、子批 inventory、全镜像对象、冻结账本、证明内容和旧五页的逐页响应语义。缺证、SHA 变化、非该 ID 的 blocked run 或出现第二子批都拒绝新请求。恢复使用新 run ID；不得编辑旧 `blocked` 状态或伪造 terminal receipt。

后来运行的 live2 首屏批与旧 isolated runs 重叠，导致当前全局 `area.check`/增量镜像阻断。旧 blocked 审计只检验它已封存的五页和历史镜像快照，不用后来冲突推翻旧批事实；但新控制器仍会在原有全局 `progress()` 中检查地区源。live2 冲突未解决时，不允许启动新控制器的真实请求。

## 失败、回滚与验收

若新探针抛 `RuntimeProbeError`，未来控制器状态只记录白名单 `probeStage`/`probeReason` 与异常类型；非探针错误的这两个字段为 null，异常字符串和命令行均不落状态。限流、镜像不一致、账本漂移仍阻断，不自动重试或切换请求身份。回滚仅停止新控制器；保留原件与证明供复核。

断网测试覆盖首批提交后探针失败、非探针错误不泄露、其他 blocked run 不可复用本证明、证明只能封存一次、源/镜像/状态 SHA 篡改和 6 槽不匹配。实际封存前须由主 Agent 确认后续有界采集终态、旧镜像快照仍完整，且不会并发改账本；本子任务不启动真实官网请求。

## 已执行封存

2026-11-20 16:08:51（北京时间）在主 Agent 确认无官网采集进程后，执行一次 `--seal`；随后独立 `--verify` 返回 `verified=true`。证明位于 `data/private/mca-interleaved-controller/attestations/cycle-20261120-live1/proof.json`，其 SHA-256 为 `0006909a2c484f0312e0eb9103335c5409dc37cdbf098e681936d99a850e1aa9`，已钉在验证脚本中。冻结账本副本 SHA-256 为 `9d146f093d70ccd359b92cd5ff5446ed2139e23ddc3eb7d412aeec7ed4df1607`，旧 status、子 receipt、镜像快照的 SHA 均与前述值一致。证明不等于后续采集许可：live2 重叠造成的全局地区源校验阻断仍须单独解决。

## 验证与剩余

控制器 17 项、证明 10 项、镜像 7 项、Windows 探针 8 项断网测试通过，相关 Python 文件可编译，`git diff --check` 通过。地区页 21 项中 20 项通过；剩余一项在测试准备阶段修改了 legacy 页面，但未同步其旧 receipt，故被 `scan_cache` 的 SHA 保护提前拒绝，未进入原目标断言。它不是本次控制器/证明代码引入的回归；须独立修正 fixture 或明确测试目的后再复跑。

一次只读四通道 `--check` 返回 `probeStage=processes`、`probeReason=collector_process_present`；随后进程枚举已无 MCA 采集脚本。该观察说明检查窗口存在并行进程，不能据此推断站点风控原因。下一次预检应串行进行；全局地区源重叠问题解决前，不启动新控制器。
