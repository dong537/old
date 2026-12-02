# MCA 观测链无损私有详情交接（2026-11-19）

## 范围与权威来源

本次只改离线 observed-stage handoff 和测试，不请求 MCA 官网，不操作运行中的 Tree Auto、原始响应、manifest 或共享请求账本。权威输入仍是 `normalize-mca-observed-private.py` 的 `verified_chain` 所审计的私有列表、双端点详情和批次文件；原始详情文件始终是详情内容的 Source of Truth。无损 JSON 是可重建的私有派生产物，保留未知字段、null、嵌套结构与可能的个人信息，不承担字段释义或公开发布。

## 状态与数据流

1. 列表页与已观测 ID 的详情批次完成后，在现有 observed-stage 锁下审计 source，运行规范化构建器，状态为 `waiting/private-normalization`。有官网请求的子采集器仍依既有共享站点锁执行；两个离线构建器不取得该锁，也不发送请求。
2. 下次 tick 校验规范化 JSON 的全部 ID、数量、来源链摘要和文件 SHA，再次审计 source；仅在通过后运行 `build-mca-lossless-private-details.py`，状态为 `waiting/private-lossless-details`。构建器内部再做 `verified_chain` 前后核对，输出路径固定在私有根目录。
3. 再下一次 tick 独立校验无损 JSON：文件前后 SHA 一致、ID 顺序和全集摘要、recordCount、source 文件路径和 SHA、每条完整双端点详情与权威原件一致、来源链摘要和私有标记；末尾再次核对 source。只有这轮全通过才写 `finished/private-lossless-details`，保留两个产物的 SHA 与来源摘要。

任一构建失败、输出缺失、文件改写、内容不一致或来源漂移均转为 `blocked`，不因子进程退出码 0 就写完成。旧版 `finished/private-normalization` 缺少无损证明，按新契约改写为 `blocked`，需人工审计和显式迁移；不会自动请求官网或重跑构建器。

`finished` 仅表示已观测私有链与无损派生产物通过离线校验，状态始终为 `nationalComplete=false`、`snapshotVerified=false`、`publishable=false`。全国零遗漏、字段语义、隐私和生产发布仍需独立证据。

## 验证边界

离线临时夹具覆盖串行 tick、缺失/失败产物、ID/数量/来源文件 SHA/详情篡改、finished 后 SHA 与 source 漂移、校验过程中文件改写及旧状态 fail-closed。测试不联网；真实采集完成和全国覆盖不由这些用例证明。
