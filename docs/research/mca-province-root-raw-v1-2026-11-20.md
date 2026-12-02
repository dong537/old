# 民政部省级根码原始续页采集 v1（2026-11-20）

## 目标、范围与成功标准

用户当前要尽快取得原始列表数据，字段清洗、跨页去重、详情关联、网站投影和公开发布后置。本方案只采已核官方地区树中 32 个 level=1 省级根码的 page=2..ceil(原始 total/10)，不采 3,257 个下级地区，不触碰正在运行的地区 rawarea 脚本、目录或任务。已封存的 32 份省级第一页响应报告数合计 39,247 行、估算合计 3,938 个有记录页；其中 659900000000 报告 total=0，其余 31 个根码有记录。这些是各次响应的页数估算，不能相加冒充全国唯一机构总数或同一时点完整快照。

成功标准是可在一个进程中连续运行、每批至多 10 页和 20 个全站共享请求槽；每页只做 HTTP/业务码、请求身份、页码、原始 body/SHA 等采集必要检查，立刻独立落盘。逐家字段、重复 ID、状态及来源冲突统一留到入库前校验。任何 429、403、坏原文、未封存批次或来源变化停止，不自动换地区或重试。

## 先决证据与 Source of Truth

- 省级范围来自 national-area-tree-seeds-20261119.json 及对应已封存地区树；32 个 level=1 code 必须各有原始第一页。第一页的文件 SHA、服务端 total/size 是本轮计划锚点。后续页报告 total 允许漂移，保留每页值并用已见最大 total 扩展待抓页；不缩短先前范围。
- 河南 page=101 的独立探针已返回 10 行/current=101/total=3,787（首屏 total=3,789），但单页不能排除服务端钳位且回显参数。生产入口必须先验收相邻 page=100 与 page=101 的两个独立探针收据、原文 SHA、页面参数，且其机构 ID 集互不重叠。两页直接作为独立私有原件引用，省级采集不重复请求；plan 固定其 run ID 和 response SHA。其他省份仍只能称作原始观察，不能从河南的两页推断完整性。
- 共享 hourly-request-budget.json、站点 rate-limit.json 和现有 FETCHER 的 60–70 秒串行节奏是唯一线上请求约束。独立运行脚本复用 FETCHER 的签名、校时、请求、RateLimiter、冷却、stage/tree/site 三锁与 CORE 的原文写入/收据；不注入生产 transport，不修改现有地区采集源码。
- 新原件仅在 national-root-page-raw-v1/runs/<rootraw-YYYYMMDD-NNNN> 下，自动调度的 stop 文件在同级 auto 下。既有 AREA.scan_runs 不认识此目录，后续须做显式、可追溯的离线合并；本阶段绝不将新原件或探针冒充正式 AREA run。

## 接口、数据流与计划

单页请求继续 POST queryOrganizationDataList，参数 current、size=10、areaCode、checkSort=1；单个响应保存原始 body base64、responseSha256、HTTP 状态、请求参数和时间。批次 plan 记录种子 SHA、探针证据、最多 10 项 {areaCode,pageNumber,firstPageSha256}、最大 20 槽和三个 false 发布标志；status 记录顺序完成前缀、每页服务端 total/size/行数与 total 漂移、使用槽数、终态；receipt 钉住该批文件 SHA。测试模式只能使用临时根目录和显式假传输、安全适配器。

每批开始在三锁内读取一次种子及 32 个第一页锚点，扫描本目录已经封存的 batch 状态，并对用于跳过请求的每个原件核对收据 SHA，选取未观察的省级续页。已封存 run 可按相同批次前缀连续恢复；running、blocked、缺收据、缺原件、SHA 不符或重复页拒绝续跑，不覆盖旧目录。采集时不逐页重建完整地区树、不扫描既有 3,289 地区原件，也不做每批全量项目投影。收到有效原文先写入，然后记录页级观察；total、页长变化只标记，HTTP、业务码、页号、SHA 等采集边界问题阻断。批次收据生成后才开始下一个批次。

采集提速的窄范围调整：在取得三锁、确认运行时静默、站点冷却与共享小时账本可用后，立即构造 `RateLimiter(60, 10, ...)`，随后执行上述离线来源与历史收据扫描。构造限速器只启动首次 60–70 秒等待的计时，不占用请求槽或访问官网；来源预检失败仍不发请求。这样离线预检可与首次等待重叠，减少批次交接空档，但不改请求间隔、共享 60 次/小时账本、串行请求、错误阻断或原件合同。

## 失败、回退与上线边界

站点请求仍单线程，滚动 60 分钟不超过 60 槽；首次请求也等待 60–70 秒。max_requests=20 同时给校时 HEAD 留余量。容量不足时不建新批，最多按显式等待时间暂停；429 写站点冷却并停止，403/异常回包停止；不通过并发、UA/代理或减少间隔规避限制。stop 文件使调度器在当前至多 10 页的批次封存后停止。异常批次保留原文供复盘，禁止自动跳过或删除；回退只停用新入口，旧地区采集与公开网站不变。

上线项目之前，还须离线重验所有原件和收据、比较同省相邻页及跨层重复、建立详情候选队列、校对字段语义与来源许可。当前产物永远标记 nationalComplete=false、snapshotVerified=false、publishable=false。只读预检报告 3,905 个省级待抓续页（已扣除河南 100/101 两个探针；零条根码没有续页），仅按 60 槽/小时也超过 65 小时，实际还会受校时、限流、停机和详情请求影响；不能承诺立即抓完。

## 离线验证与执行命令

断网行为测试覆盖 32 根码限制、相邻探针 ID 区别门槛、按 raw total 选 page2..N、每批 10 页/20 槽、原文和收据、漂移标记、停止与恢复、429 阻断、正式目录不变及生产注入拒绝。当前阶段不得运行下面的 --run 官网命令。待旧 rawarea 已停、两个探针验收后，负责人可先只读检查，再启动有界省级调度：

    python scripts/run-mca-province-root-raw-v1.py --check --batch-prefix rootraw-20261120 --gate-run-100 deepprobe-20261120-0002 --gate-run-101 deepprobe-20261120-0001
    python scripts/run-mca-province-root-raw-v1.py --run --batch-prefix rootraw-20261120 --gate-run-100 deepprobe-20261120-0002 --gate-run-101 deepprobe-20261120-0001 --max-batches 1

后续用相同前缀与门槛证据恢复，并适度提高 max-batches。PowerShell 中停止命令如下；stop 仅在批次边界检查，当前批次最多完成 10 页后退出，按 60–70 秒请求间隔可能还需约 11–12 分钟，已封存原文不删除：

    New-Item -ItemType File -Path 'data/private/mca-institutions-2026-11-18/national-root-page-raw-v1/auto/rootraw-20261120.stop' -Force | Out-Null

恢复前确认没有其他 MCA 采集进程，再删除**这一个** stop 文件并用相同前缀、相同探针 ID、提高后的 max-batches 重启：

    Remove-Item -LiteralPath 'data/private/mca-institutions-2026-11-18/national-root-page-raw-v1/auto/rootraw-20261120.stop'

所有命令执行与回滚均须留本地日志及本批收据。
