# 新地区页机构详情的独立原件镜像

日期：2026-11-20。新地区列表页产生的候选 ID 由独立详情入口采集；其原件位于 data/private/mca-newpage-detail-collection/runs。镜像脚本 scripts/sync-mca-newpage-details.py 只离线复制**完整封存批次**到 C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119/newpage-detail-collection/，不发官网请求，不改旧详情和旧 newdata 根 latest.json。

## 来源与接口

- 采集入口的 verify_run 是逐家响应、列表页来源、共享账本和收据校验的权威。镜像逐 run 调用它，要求 finished/waiting_capacity、runCommitted=true、无错误及三个发布标志 false。运行中、blocked、缺收据、重复机构或原件漂移均拒绝推进 sidecar 指针。
- python -B scripts/sync-mca-newpage-details.py --sync 在全量核验后，把 plan、status、批次 receipt 和每家所有原始 JSON 以 SHA-256 对象无损复制；复制前后重复检查封存集合并逐字节回读，最后原子更新独立 latest.json。相同输入再次运行应为 unchanged=true。
- python -B scripts/sync-mca-newpage-details.py --verify 不写文件，重新调用采集入口验证当前候选来源和所有封存 run，再核对快照清单、对象与来源逐字节一致。若新增封存批次后未再同步，则视为旧指针落后，验证失败；应重新执行 --sync。
- 输出仅包括批次数、已提交机构数、文件数、快照 SHA 和验证状态，不显示原始 ID、名称、地址、联系人或回包。镜像是私有证据，不代表全国完整、机构当前在营或可公开发布。

## 失败与回滚

所有路径拒绝 symlink/越界；生产根不允许注入假 verifier。失败保留旧快照和对象，不删除采集原件；孤立的新对象可供下次复用。停止后先核对采集 run 与共享账本，再用原命令重试离线镜像；不要复用失败的采集 run ID。原有 sync-mca-newdata.py 未做改动，避免影响仍在运行的旧队列自动同步。

## 验证

断网测试入口：python -m unittest tests.test_mca_newdata_newpage_details -q。覆盖逐字节往返、重复同步 no-op、运行/阻断批拒绝、来源改变、候选来源复核、快照落后和生产 verifier 注入拒绝。另执行 python -m py_compile scripts/sync-mca-newpage-details.py 及 git diff --check。当前还没有封存的新地区页详情批次，因此不能运行生产 --sync 或 --verify；首次生产灰度需在采集入口批次收据核验成功之后进行。
