# 民政部地区列表页长隔离灰度（2026-11-20）

## 目的与边界

既有 2026-11-18 脱敏样本在全国补贴筛选查询中，请求 size=100 而服务端返回 data.size=10、10 行；size=5 返回 5 行。它不能证明当前无补贴筛选的地区查询也永久封顶 10。此灰度只回答一个地区、第一页、入住率排序下 size=20 或 100 的实际返回页长和行数，不扩展正式列表队列、清洗字段、改变网站展示或证明全国无遗漏。

首选已有高总数首屏的广东地区码 440000000000。正式列表继续使用 current=1、size=10、areaCode、checkSort=1；灰度使用同一接口与签名，仅替换 size。两个页长必须使用不同 run ID、串行测试。若服务端仍返回 10，就保持正式队列的 size=10；若返回超过 10，也须先做跨页顺序、total 漂移和覆盖测试，不能直接重写现有队列或合并两种分页口径。

## 数据、接口与安全边界

- Source of Truth：官方地区树及种子仅决定允许查询的地区码；灰度原始响应保存到 data/private/mca-institutions-2026-11-18/national-area-page-size-probes-v1/runs/<run-id>/。每个目录有冻结 plan、原始 HTTP body 的 base64 与 SHA 包装、终态 status 和文件 SHA receipt。正式 first/followup、详情队列及 newdata 镜像均不写入。
- 请求：POST queryOrganizationDataList；参数 current=1、size=20 或 100、areaCode、checkSort=1。只接受 HTTP 200、业务码 0、当前页 1、非负 total、正数服务端 size 与第一页行数一致；不做机构字段清洗或公开投影。
- 运行：复用现有签名、校时、站点冷却、stage/tree/site 三锁、共享滚动 60 槽账本、每次请求 60 秒加 0–10 秒抖动、30 秒 HTTP 超时、无业务重试。一次 run 最多 2 槽（校时 HEAD 与列表 POST）。429 触发站点级冷却并阻断；传输、形状、哈希或收据错误保留 blocked 原件，不在同一 run ID 自动重试。
- 与后台原始采集互斥：运行时探针发现其他 MCA 进程即拒绝。本灰度不得在 rawarea 调度器仍运行时执行；先让其在批次边界停机，确认进程静默，再由主 Agent 发起。原始页已在另一目录的正式队列不能被灰度覆盖。
- 输出只报告请求页长、服务端页长、total、行数及 3 个发布标志 false；不输出逐家记录或联系方式。每次 run 使用唯一 ID，核验失败保留原件供离线复盘。

## 执行与回退

在后台采集已停、共享账本尚有至少 2 槽且冷却结束时，先运行 size=20。只有需要进一步区分上限时再单独运行 size=100：

    python scripts/probe-mca-area-page-size-v1.py --run --run-id sizeprobe-20261120-0020 --area-code 440000000000 --size 20
    python scripts/probe-mca-area-page-size-v1.py --verify-run sizeprobe-20261120-0020

若第一轮已显示服务端封顶 10，可不再请求 100；若仍需第二轮，用新 ID sizeprobe-20261120-0100 和 --size 100。停用探针即不再调用入口，保留私有原件和收据即可回退；正式队列、网站与后台采集设置不受影响。不得因为灰度接口可用而绕过来源、频率或平台访问限制。

## 离线验证

新增断网测试覆盖服务端把 100 压为 10、接受真实 20 行、逐字节篡改拒绝、正式队列不写入及三锁/2 槽固定配置。脚本仅在主 Agent 审查后运行真实官网灰度；本阶段未发官网请求。
