# MCA 列表原始字段私有无损保存（2026-11-19）

`normalize-mca-observed-private.py` 只投影经过语义审查的 11 个列表键，不能当成原始列表行的完整副本。现有 `build-mca-lossless-private-details.py` 保留双端点详情原对象，但不包含列表响应。为防止未知列表键、嵌套值、`null` 与重复 ID 的多次观察在私有派生层丢失，新增独立的离线 sidecar：`scripts/build-mca-lossless-private-lists.py`。

该构建器只接收 `verified_chain` 审计通过的本地正式列表页、详情队列与批次；不访问官网、不修改原件、活动采集器、Stage 或公开站点。输出固定为私有根目录的 `national-observed-lossless-lists-private.v1.json`，并标记 `publishable=false`、`nationalComplete=false`、`snapshotVerified=false`、`fieldSemantics=unreviewed`、`privacyReview=required`。详情的无损文件仍由原构建器独立生成。

每个 MCA ID 的 `listObservations` 按队列来源引用逐条保存完整的原始 JSON 行。每条观察附端点、相对原件路径、原件 SHA-256、响应 SHA-256、请求/获取 UTC 时间、地区代码、页码、1 起始行号及覆盖异常标记。相同 ID 在同页多次出现时逐行分配，不用同名或 ID 去覆盖；缺键、显式 `null`、空字符串、零和嵌套对象保持原值。构建前后重新审计来源链，来源变更或观察计数不符时不替换既有 sidecar。

此 sidecar 可能含私人联系信息，仅供私有审阅与后续字段定义研究。它不是生产发布授权、全国全量证明或字段语义证明。当前正式链尚缺完整双端点详情，因此上述正式来源 sidecar 仍需等待来源链审计通过；离线临时目录测试不代表正式采集完成。

## 当前可用的部分观察导出

显式命令 `python scripts/build-mca-lossless-private-lists.py --partial-observation` 使用 `collect-mca-incremental-details.py` 的 `build_partial_queue`，校验当前已保存首屏的原始 HTTP 字节、响应/文件哈希、官方地区种子和 manifest 一致性，不要求未完成的全国首屏或双端点详情完成。该模式不放宽正式模式，输出单独的 `national-partial-observed-lossless-lists-private.v1.json`，scope 为 `partial_first_page_mca_lossless_private_lists`，`partialObservation=true`。`records` 是逐行原始观察而非去重机构，另有 `pages` 保留包含空页在内的全部已审计页元数据。缺少请求时间的历史原件明确保存 `requestedAtUtc=null`、`requestedAtState=absent`，仍保留原有获取时间，不补造时间。

2026-11-19 本机实际执行退出 0：69 个地区首屏、680 个原始列表行、651 个不同平台 ID；地区种子共 3,289 个，尚待 3,220 个首屏。输出 1,054,361 字节，SHA-256 为 `a65c79277488c8e7e66182a404d10f087410f63d7d9654b373cc53a6fecc3fb5`。独立脚本重新读回所有 69 个来源文件，逐行验证 680 条原对象相等并核对文件哈希。此数量不等于独立机构数、全国覆盖数或详情已完成数；后续缓存增加时需显式重建导出。newdata 同步器按私有原件流程递归收录该文件。

## 离线验证

- 新列表无损测试 7 项通过，包含未知嵌套键、null/缺键、列表与详情冲突、同 ID 多观察、增量 overlay、来源篡改及 partial 导出中来源增长拒绝覆盖。
- 关联现有测试：详情无损 3 项、私有规范化 8 项、observed Stage 40 项通过。
- 仅新增列表构建器、测试和本说明；未改活动采集器、Stage validator、同步脚本、公开投影或官网请求策略。
