# MCA V4 灰度到多轮续采的离线交接（2026-11-20）

灰度后只读验收 `verify-mca-v4-grey.py --check` 返回 `verified_finished`：新增 1 个地区首屏、1 家双端点详情、5 个共享请求槽；灰度 checkpoint SHA 为 `961f26b5b2a9b1a6e8dcbd3b019a83499c066f1be2374476de1894a6d2b39a3e`。私有镜像 `51b3721f17ed8e618355526d9802830740a3ae96096f4800ff6e14a1d420d043` 含 1,035 个源文件，0 个无效 HTTP 正文，仍有 167 个历史正文缺失；`snapshotVerified=false`、`publishable=false`。

`scripts/attest-mca-v4-grey-handoff.py --attest` 已在控制、地区树和站点锁内两次复核灰度，比较镜像的所有内容寻址对象与当时源文件，要求相对上一镜像只变动 live 首屏 manifest、详情 manifest 和滚动账本，并新增已审计的 13 个源文件。它独占创建 `data/private/mca-institutions-2026-11-18/batch-runs/interleave-v4-grey-handoff.json`，证明 SHA 为 `09bfeebbee5daf714953a3c65c00d39d273722a2669da16509e6b7d97edf55e2`；没有请求官网或启用调度。

多轮切片 B 只可通过 `scripts/attest-mca-v4-grey-handoff.py` 的 `check(root=ROOT, mirror=MIRROR)` 读取 `proofSha256` 和 `proof`。证明顶层冻结 `greyCheckpointSha256`、`firstManifestSha256`、`detailManifestSha256`、`ledgerSha256`、`mirrorSnapshotSha256`、`savedPageCount=159`、`completedDetailCount=41`、`nextFirstRunId=firstpage-20261119-auto-0015`、`nextDetailRunId=inc-20261119-0009`。首次续采准入还须对比当前 live manifest/账本与这些值；后续轮次应核自己的 checkpoint 与镜像，不再要求 live 停在灰度版本。独立 `--check` 只验证冻结原件和旧镜像，允许后续正常推进 live manifest、账本及镜像 latest 指针。

离线测试：`python -m unittest tests.test_mca_v4_grey_handoff -v`。合成内容寻址镜像能通过，篡改对象被拒；合成 proof 在 live manifest/账本推进后仍可复核，篡改冻结 checkpoint 被拒。该证明只是进入下一轮的来源门禁，不证明全国完整、机构当前在营或可公开发布。
