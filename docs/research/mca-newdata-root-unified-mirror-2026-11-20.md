# 全国平台原始采集镜像到 newdata（2026-11-20）

## 目标和边界

将已封存的省级根列表续页及已逐家完成的双端点详情原始字节增量镜像到用户指定的 newdata，采集器继续写自己的私有原件。此阶段不做机构去重、字段清洗、在营判断、主体关联或网站投影；镜像不会请求全国平台。成功标准是源与目标字节、SHA-256、批次、原始机构 ID、来源绑定和收据可追溯；进行中的详情只镜像已有逐家收据的 item。

## Source of Truth 和数据流

- 列表原件：data/private/mca-institutions-2026-11-18/national-root-page-raw-v1/runs/。正常批次以运行收据封存；历史 rootraw-20261120-0001 保留原 blocked 状态，以独立 recovery receipt 标注已完成的四页。
- 详情原件：data/private/mca-unified-detail-raw-v1/runs/。每个完成 item 的 receipt.json 列出源文件 SHA；同批次未完成 item 不进入镜像。source.json 保留完整来源族、机构原始 ID 和快照绑定，两个 detail-checkpoints 与合并原文都原样保存。
- scripts/sync-mca-newdata.py 只读取以上原件，按 SHA-256 写不可变对象及快照，最后原子更新各 sidecar 的 latest.json。目标为 C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119/ 下的 province-root-pages/ 与 unified-detail-collection/；原有其他 sidecar 和总 latest.json 不变。快照 files[].sourceRelativePath 对应原批次、机构 ID 和对象路径。
- 定时镜像在本机每 600 秒运行一次，只持有本地读写；它不取代采集器，也不改共享站点请求账本。若源在复制中推进，只有明确的两种集合变化延后到下轮；哈希损坏、目录越界或其他错误使镜像进程停止并留日志。

## 操作接口

以下命令在项目根目录执行，目标目录显式传入：

~~~powershell
python scripts/sync-mca-newdata.py --province-root-pages --source data/private/mca-institutions-2026-11-18 --target C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119
python scripts/sync-mca-newdata.py --unified-details --source data/private/mca-institutions-2026-11-18 --target C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119
python scripts/sync-mca-newdata.py --verify-province-root-pages --source data/private/mca-institutions-2026-11-18 --target C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119
python scripts/sync-mca-newdata.py --verify-unified-details --source data/private/mca-institutions-2026-11-18 --target C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119
~~~

低频自动续镜命令为同一脚本 --watch-national-raw --interval-seconds 600 --max-cycles 9999，同时指定上述 --source 与 --target。停止时建立目标根下的 mca-national-raw-sync.stop 文件，下一轮开始时退出；移除该文件后可从不可变快照续跑。镜像状态在 watch/national-raw-sync.out.log、错误在 watch/national-raw-sync.err.log。不以删除目标文件回滚；停止镜像进程即可保留旧快照和对象。

## 失败模式与验证

- 原件不存在、符号链接、收据 SHA 与源字节不符、已有目标对象损坏：拒绝更新指针，保留旧快照。
- 当前列表批次未封存：跳过该批次；详情批次仍运行：只选 status.completedIds 且具有完整逐家收据的 item。
- 活动采集在一轮镜像中恰好提交新 item：已写对象保留但不发布混合快照，下轮再读；其他异常不吞掉。
- 断网测试覆盖正常/恢复列表、未封存排除、详情完成 item 与未完成 item、哈希损坏、低频 watch 与 stop；既有 newdata 镜像回归仍需保持通过。

截至 2026-11-20 21:09（北京时间）的真实首轮：根列表 9 批 / 80 页 / 107 文件（含 1 批恢复证明），province-root-pages 快照 SHA baf8c073c4515e93ac380ab48c8e9fdeda21440ed839eacf6249c272a9c3d3f6；统一详情镜像后增至 7 个完成 item / 56 文件，两个 sidecar 的只读 SHA 复核均通过。此数字为时间点快照，采集仍会增长，不能视为全国完整。

## 第 0010 批恢复后的增量镜像

- 已独立冻结的 blocked 批次 `rootraw-20261120-0010` 保留原 plan/status 和 5 页原文；恢复收据单独位于 `national-root-page-raw-v1/recoveries/rootraw-20261120-0010/receipt.json`，不在原批次目录补造普通收据。镜像仅接受恢复白名单中的 0001、0010；其他 blocked 批无收据时跳过，未知恢复批即使自带收据也拒绝。
- 本机 watch 已将第 0010 批纳入 `province-root-pages`：10 批 / 85 页 / 115 文件，含 2 批恢复证明；快照 SHA-256 为 `0f1039f2666006ab03885620ff0fce75c489443b47d97eb2da9beff0a3f664ff`。执行只读 `--verify-province-root-pages` 成功，逐源路径、对象字节与 SHA 一致。
- 断网回归扩展为 8 项：检查第 0010 批被收录、未封存 blocked/running 批被排除、未知恢复批被拒且不移动 latest 指针。相关镜像回归共 43 项通过。上述仅说明本地原文镜像完整性，不表示全国名单或逐家详情采齐、清洗或上站。
