# MCA V4 单次灰度后只读验收（2026-11-20）

`scripts/verify-mca-v4-grey.py` 是 V4 `--once` 的后验，不发官网请求、不写私有原件。运行 `python scripts/verify-mca-v4-grey.py --check`；结果区分 `not_started`（退出码 1）、`in_progress`（1）、`blocked`（2）和 `verified_finished`（0）。只有最后一项表示这一轮首屏和逐家双端点详情通过离线核对；所有结果均标为 `nationalComplete=false`、`publishable=false`。

完成态复核固定的 V4 恢复凭证 SHA、V3 失败状态与 cycle-0002 冻结原件、旧镜像中的 51 槽请求账本；对比新控制器状态、两个子批次状态、一次灰度 checkpoint、两份 manifest 的实时与冻结字节、159 个地区首屏的原始响应及 41 份增量双端点详情。共享账本允许旧时间戳按滚动窗口从前端淘汰，只接受本批次首屏和详情时间窗内按子状态数量新增的槽；还要求检查前后关键文件字节未改变。

这项后验只适用于 V4 第一次灰度后、下一阶段继续采集前。原控制器仅保存首屏后账本的 SHA，没有保存中间账本原字节，因此后验可独立数出最终账本中首屏/详情各自的新增槽，但不能从本地原件重建当时中间账本的确切字节；下一阶段应冻结中间账本原件。即使 `verified_finished`，也不能说明全国 3,289 个地区首屏、后续分页、三级/四级地区或全国逐家详情已完整，更不能直接作为公开投影依据。

离线测试 `python -m unittest tests.test_mca_v4_grey_verification -v` 使用临时合成 checkpoint 验证完成态、快照被篡改、额外账本槽和虚假完成数量均被拒绝。真实灰度前 `--check` 应为 `not_started`；灰度后仍需重跑该命令并保存输出与 checkpoint SHA。
