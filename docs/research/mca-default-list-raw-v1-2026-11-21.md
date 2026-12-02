# 全国默认筛选列表原始页采集 v1（离线方案）

## 目标与边界

- 目标：按官网列表页面的已存前端默认参数 `ahae0635=1` 逐页封存原始响应，先发现原始机构 ID，再与已有详情队列求差。2026-11-21 用户截图的末页 3561 是界面线索，不能代替一次带请求参数和时间戳的原始响应，也不能证明本地已拥有约 3.5 万条。
- 使用者：采集维护者；成功标准为每页有请求参数、响应原字节、SHA-256、HTTP/业务码、实际 total/size、独立收据和可离线核对的断点。暂不请求详情、不清洗、不入公开站点、不把补贴筛选子集当全国全部机构。
- 当前仅实现一个有上限的小批次（最多 10 页）；第 1 页由实际响应锚定 total，后续独立批次须显式提供锚点 total。每批固定 `current`、`size=10`、`ahae0635=1`，不混用旧的无筛选缓存。官方端若改变排序、筛选或分页语义，应另开版本。

## Source of Truth 与数据流

官网公开列表 POST 是外部来源；`data/private/mca-institutions-2026-11-18/national-default-list-raw-v1/runs/<runId>` 是新原件与收据 owner。旧缓存、newdata 镜像和前端均不改动。响应 wrapper 保留 rawBodyBase64、responseSha256、请求与响应时间、HTTP/业务码和解析 JSON；原文 SHA 对编码后还原的字节计算。失败但收到 HTTP 响应时也在当前页保存原文，由整批收据封存；无响应时保留 status 的错误类型。

进程先取得现有站点互斥锁，读取站点冷却状态，再使用 `fetch-mca-institutions.py` 的共享小时账本 RateLimiter、ServerClock 和签名头。每个站点 HEAD/POST 都走同一账本。一次只发一个 POST；遇 429 打开站点冷却，遇 403/5xx/业务错误停止，不切换身份、代理或并发重试。不会复制 DevTools 中的 Cookie 或认证头。

## Interface 与状态

- 命令：`python scripts/mca-default-list-raw-v1.py --run --run-id defaultlist-YYYYMMDD-NNNN --start-page N --max-pages 1..10 [--anchor-total T]`。第 1 页不接收旧锚点；第 2 页起必须给前批次实际锚点。另有只读 `--verify-run`；不提供自动无限循环。
- plan 固定请求范围和筛选参数。status 是运行态，逐页记录已完成页、实际 total/size、totalDrift/sizeDrift 与请求计数。每个收到响应的页按 `pages/NNNNN.json` 保存 wrapper，合法页按 `page-receipts/NNNNN.json` 封存文件 SHA。整批结束保存 run 收据。逐家 ID 原样保留在原文，不把姓名/电话复制到计划或状态。
- 校验响应页号、实际 size、total、pages、行数与 ID；若 total 相对锚点漂移，保留本页原件及收据，标记 `drifted` 并停止，不能标为完整快照。实际 size 不为 10 则保存原件、标记 sizeDrift 并停止。空页、重复 ID、解析失败同理阻断，须人工核对。
- 断点续采只接受同一 runId 的 running 状态及已封存的严格前缀；若目录存在未收据的原文或 status/收据不一致则阻断，不覆写、不跳页。finished/yielded/drifted/blocked 都不可用同一 ID 复写；新批次另建 runId。文件写入用独占创建和原子 status 更新。

## 失败、迁移与验证

429、WAF、超时、业务错误保留状态/可得的原始响应，绝不通过变更 IP、身份或多进程绕过；旧数据不参与本采集器的“完成页”判定。页面动态增删时 total 漂移可检测，但即使 total 不变仍可能发生跨页重排，故本产物仍是逐页观察，不能直接宣称完整全国快照。若重新跑，需要新 runId 并在后续离线合并阶段检测重复/缺页/漂移。

离线测试覆盖：查询参数不混口径、原文哈希与解析、单页收据、断点前缀、篡改/孤儿文件、total 漂移、HTTP 429 冷却和无官网请求。实际唯一官网请求由主 Agent 在资源允许时运行最大 1 页，再审查 status/收据/账本；不会在本任务中执行 `--run`。
