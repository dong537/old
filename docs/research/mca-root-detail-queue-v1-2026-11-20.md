# 省级原件到详情候选队列（2026-11-20）

## 目标与边界

将已封存的 32 个省级根码列表原件转成私有、离线、待抓详情 ID 队列。使用精确原始字符串 axbe0001 去重，保留每次出现的页路径、批次、页号和 SHA；从队列排除已有完整双端点详情的 ID。只做取数所必需的原件完整性、请求身份及 ID 语法检查，不清洗业务字段、不判断机构是否在营、不写网站、不发官网请求。省级续页仍由独立采集器负责，队列不是全国完整名录。

## Source of Truth 与数据流

1. 官方地区树和省级首屏：national-area-tree-seeds-20261119.json、national-area-first-pages-20261119/area-*/pages/00001.json。必须恰有 32 个 level=1 根码。
2. 河南深页：national-root-deep-page-probes-v1/runs/deepprobe-20261120-0002（第 100 页）及 ...0001（第 101 页），先复用已有收据核验。
3. 新续页：national-root-page-raw-v1/runs/rootraw-*/ 的封存 plan、status、receipt 和逐页原件。唯一例外是 rootraw-20261120-0001：原 status=blocked 不改写，独立 recovery 收据须先由 RAW.verify_recovery 只读验真，再以其 filesSha256 引用已完成原页。其他未封存批次、未知目录或文件 SHA 不符时拒绝构队；运行中应等批次结束再构队。页数、total 漂移只作为观察值，不推断快照完整。
4. 已完成详情 ID：既有详情和新地区页详情的只读审计接口。一个 ID 必须是已完成双端点详情，才从待抓队列排除；未知或仅单端点的仍待抓。
5. 队列构建器在内存中合并来源页，按字符串 ID 去重并保留全部出处，写入唯一的 national-root-detail-queue-v1/snapshots/<snapshot-id>/queue.json 与 SHA 收据。没有可变 latest 指针、自动入库或生产发布。后续详情采集器应冻结一个队列快照并复用全站锁、冷却和共享小时账本；本任务不启动该采集器。

## 接口与失败模式

- --build --snapshot-id rootqueue-YYYYMMDD-NNNN：全离线构建，目标目录已存在即拒绝覆盖；标准输出仅报告页数、观察行数、唯一 ID、已完成 ID 和待抓 ID。--check 只读汇总，不生成快照。
- items[] 只包含待抓项：institutionId、sourcePages[]。来源包含 runId、areaCode、pageNumber、相对私有根目录路径、文件 SHA、响应 SHA 和获取时间。所有 ID 保留大小写、前导零与原始类型。
- 原件缺失/损坏、未封存批次、请求页号或地区不符、同一页重复 ID、不支持的 ID、旧详情收据无效、输出路径已存在：明确失败且不覆盖快照。跨页重复 ID 则合并出处。失败原文留在原位置供复盘。
- 输出始终标记 nationalComplete=false、snapshotVerified=false、publishable=false。入库前再做跨页/跨地区实体去重、字段含义与状态核验、详情关联和公开许可检查。

## 验证

断网测试覆盖跨页去重、已完成排除、来源保真、损坏和未封存拒绝、非法 ID、只读检查、快照不可覆盖。构建器没有 HTTP 客户端；测试以临时私有根目录和受控原件运行。正式构队前确认省级采集批次已封存，构队后复查收据及待抓计数。
