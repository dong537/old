# MCA 新批次详情原件到 newdata 的离线增量同步

日期：2026-11-20。目标是把已有 MCA 首屏与旧详情保留在原镜像，并把新有界采集的**已提交逐家原件**单独无损保存在 `C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119/detail-collection/`。不发官网请求，不修改采集源、共享账本、公网投影或旧 `latest.json`。

## Source of Truth 与边界

- 旧源 `data/private/mca-institutions-2026-11-18` 与镜像根 `latest.json` 契约保持不变；新源为兄弟目录 `data/private/mca-detail-collection/runs/` 下各 run 的 item 原件及逐家 `receipt.json`。旧镜像不表示当前在营或全国完整。
- 新同步器逐 run 调用现有只读 `verify_run`，只采纳返回的 `completedIds` 有序前缀。`running`/`blocked` 批次可仅包含此前已提交的 item；当前未提交 item、日志、批次 mutable status 均不入副本。源中有损坏或不确定的已提交收据即阻断最新指针更新。
- 每份逐家收据的 SHA 清单逐项比对源文件，含 `source.json`、两端点 checkpoint、合成详情、前后共享账本原字节、请求事件和逐家 receipt；源文件只读并拒绝 symlink/path traversal。拷贝后对不可变对象逐字节回读，源/对象 SHA 与大小必须一致。同步前后再核对逐家集合和源字节，运行中发生提交或修改即中止本次快照，稍后重试。
- 目标 sidecar 使用独立 `objects/`、`snapshots/`、`latest.json`，沿用现有 SHA 寻址与原子 hardlink 写法。相同原件第二次同步为 no-op；同路径若变更，保留旧对象与旧快照，但源收据核验应首先阻断非法漂移。

## 接口、失败与验证

在 `sync-mca-newdata.py` 增加 `--committed-details`，默认仍保留原始旧根镜像命令；新开关只作用于 sidecar。返回 `committedItems`、`fileCount`、`newObjects`、`unchanged`、快照 SHA，发布标志均为 false，不泄露个人资料。只读 `--verify-committed-details` 独立读取 sidecar 快照并逐对象与当前已提交源字节比对；源后来继续新增时，旧快照仍保留历史证据，验证对象与对应源路径的字节仍一致。命令遇到半写、来源漂移或旧对象损坏退出非零，不清理原件或历史快照；孤立的新不可变对象可在下次复用。

测试入口：`python -m unittest tests.test_mca_newdata_committed_sync -v`、原 `tests.test_mca_newdata_sync`、`py_compile` 与真实离线同步后的只读验证。断网测试用临时目录并阻断 socket。完成时记录源已提交 item 数、文件数、sidecar SHA、旧 latest 前后 SHA，以及被排除的未提交 item 数；文件数与机构数不可互换。

## 2026-11-20 离线执行记录

- 输入为已冻结的 detail-20261120-1322 blocked 批次。逐家收据已提交的机构为 2 家，镜像 16 份原始 JSON（其中 2 份逐家收据）；SHA 寻址对象新增 15 个，因两份原件字节相同而少于文件路径数。未提交且无逐家收据的第三家仅留在源目录，未进入 sidecar。
- sidecar 快照 SHA-256：43af2292872ada9c127ff11b8587da0eb26cab073a1dd9a4cc8572675284a0e1。只读逐文件比对源与对象字节通过，二次同步返回 unchanged=true、newObjects=0，指针未变。
- 旧 newdata/mca-private-raw-20261119/latest.json 的文件 SHA-256 前后均为 B832982173DA96E6ACA7B89D96551FEE644CE234994352773A573611DD5F2AA7。新旧同步测试共 17 项通过；py_compile 与 git diff --check 通过。
- 此快照只保全私有原始证据；不表示机构当前在营、省级目录全量、详情可公开发布或业务可用。第三家须另行封存和核验后再增量同步。

## 2026-11-20 blocked 批次独立封存补充

- 旧 blocked run 的第三家没有逐家 receipt，未改写其原件或伪造提交。仅在采集核心的 verify_salvage 通过后，以 salvaged/ 下独立 SHA 对象保存其 7 件原件，并将封存证明原字节存入 salvaged/attestations。快照标记 salvagedItems=1，区别于 committedItems=2。
- 封存证明 SHA-256：333F04A9CBD98D0002135176CFC049C308B2B435CE64D8CC15D5396A1D05D553。新 sidecar 快照 SHA-256：8ce6b9138128eb8f16c2effc2b14d6eb97efd00040b9ff38792fc291849e2a1d。共 24 条文件路径：14 条已提交原件、2 条逐家收据、7 条独立封存原件、1 条封存证明。只读验证再次调用核心封存校验并逐字节比对源与对象，通过。
- 旧根 latest.json 文件 SHA-256 仍为 B832982173DA96E6ACA7B89D96551FEE644CE234994352773A573611DD5F2AA7；前一版 sidecar 快照仍保留。同步时另一 run 正在运行，输出的 excludedUncommittedItems=1 是该时点的未提交 item；该 run 后续进度不在本次快照中，不能把快照数字当成实时采集状态。
- 新旧同步测试共 22 项通过，断网测试覆盖封存证明、原件、快照漂移和生产源禁止注入假验证器。原件仍属私有证据，不因封存而成为当前在营或可公开展示的机构详情。
