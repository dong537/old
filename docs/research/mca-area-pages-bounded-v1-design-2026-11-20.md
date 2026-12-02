# MCA 地区列表首屏与后续页有界观察方案（2026-11-20）

## 目标与边界

用户要逐步观察官方地区树中 3,289 个可查询地区的所有列表页。当前主链只有 216 个首屏、后续页 0；其余首屏和已知 **5,849** 个后续页只是待请求规划量。独立只读重算发现旧报告的 5,845 少计 4 页：4 个地区 `total=0`、已经保存空首屏，不能把 `sum(ceil(total/size))=6061` 直接减去全部 216 个首屏；应逐区累计 `max(0,ceil(total/size)-1)`。新入口只在私有目录增加原始列表响应和可复核收据，不改旧首屏 manifest、现有 followup/large 缓存、详情采集器、公开投影或调度任务。本阶段只做断网实现与核验，实际官网请求由主 agent 复审后启动。

成功标准：`--check` 不联网、不写现场，能从当前官方树/种子、旧首屏和新批次计算待观察页；`--run --lane first|followup` 每次使用全新 run ID、单线程、有界请求、三锁及共享小时账本，逐页留存原始 HTTP body/base64/SHA 和请求参数/时间。任何传输、业务、来源、原件或状态错误即阻断新批；无封存的中断批不得自动跳过或重抓。所有输出的 `nationalComplete`、`snapshotVerified`、`publishable` 恒为 false。

## Source of Truth 与接口

- 权威地区范围是 `national-area-tree-seeds-20261119.json` 和 `area-tree-20261119/`；每次从树重建并精确核对种子。现有 `national-area-first-pages-20261119` 由原控制器维护，新入口仅只读并调用原首屏校验。旧 93 个无原始 body 的试验页不计入。
- 新观察保存在 `data/private/mca-institutions-2026-11-18/national-area-page-observations-v1/runs/<run-id>/`。每个批次有独占创建的 plan、原始 page wrapper、终态 status、完整文件 SHA 清单收据。新首屏也留在此独立命名空间；后续页以该新首屏或已核旧首屏为锚，记录该首屏文件 SHA。不同命名空间的同一首屏若出现双份，先阻断并人工对账，不静默择一。
- `--check` 返回已观察首屏、待观察首屏、已观察续页、根据首屏及已观察响应推导的待观察续页、漂移/重复计数和硬上限外地区。`--run` 要求 lane 与唯一 run ID，最多 5 页、12 槽为默认；每批请求槽上限不超过 60，固定 60 秒间隔加 0–10 秒抖动、30 秒 HTTP timeout、每页无业务重试。只读取实时共享 `hourly-request-budget.json`，不回写历史账本。

## 模块和数据流

新脚本复用现有 seed、首屏、列表请求、RateLimiter、运行态与锁原语，自己只负责新观察批次的计划、原件校验、收据扫描和保守进度。流程为：官方树/种子与旧首屏 → 扫描所有已封存新批 → 确定首屏或续页缺口 → stage/tree/site 三锁下复核运行态、冷却及 live 预算 → 每页请求并保存原件 → 校验完整包装、更新终态与收据 → 下一批重新扫描。生产根禁止注入 transport/锁/时钟；临时根测试必须显式注入假 transport 和安全依赖，测试封锁 socket。

只读 `--handoff-preview` 调用既有 `build-mca-partial-queue-v6.py` 构造并校验旧首屏详情队列，再把已封存新页中的原始字符串 ID 作为内存中的候选增量。返回对象中的 `legacyQueue` 原样保留旧队列 item 和 `sourcePages`；`overlapObservations` 单列旧 ID 在新页的观察，`newCandidates` 只列旧队列没有的 ID，每个候选绑定 run、页路径、文件 SHA、响应 SHA、地区、页号和时间。同页重复 ID 在候选里只绑定一次页来源，原始重复行仍在已封存 HTTP body 中。命令行只打印计数与 SHA，不打印 ID、详情或联系人；失败只打印错误类型，不暴露私有原件路径。候选 SHA 单独计算，不冒充旧 `sourceInventorySha256`；不写候选文件、旧队列或详情账本。

正式 handoff 须待列表与详情采集进程均静默，再固定候选收据，独立核验旧 64 家及 salvage、按旧队列验证旧 run，并对重叠 ID 的身份字段作冲突审查。随后才可在**新的**详情 run 中显式选择候选来源和新队列 schema，保留旧 item/`sourcePages` 的来源语义及旧版本回滚路径。这需要下一阶段单独修改并复审详情入口；当前活跃详情入口仍固定读取旧首屏队列，本阶段绝不改活跃 run 或旧首屏 manifest。

页码仍固定 `current`、`size=10`、`areaCode`、`checkSort=1`，不加网页默认补贴过滤。首屏 `total/size` 是初始规划，后续页若报告更大的页数，仅扩展后续待观察规划到已见最大值，最多 5,000 页/地区；超过上限作为缺口报告。跨页重复、total/size 漂移、页长与原始 areaCode 异常只写观察标记，不推断无漏；网络/业务码、原始字节、请求身份、首屏形状及来源证据不一致则立即 blocked。

## 失败、回滚与验证

状态先写 running；若进程中断、原件半写、状态与收据不一致、批次错误或已有未封存 run，下一次 `--check/--run` 拒绝继续。只有完成或干净容量让步的批次可封存，已封存文件在后续扫描逐字节复核。429 同步写站点冷却，不换地区或地址绕过；业务错误保留现有 fetcher 的私有诊断并停批。单次封存失败不删旧原件、不就地重试；由独立离线审查恢复。回滚为停止新批并保留独立命名空间供审计，不修改旧主链。

断网测试覆盖：首屏/续页计划与原文、跨批续跑、偏移重复及 total 漂移只标记、错误/429/异常原文及未封存批次阻断、已占槽计数、旧首屏冲突、硬上限、锁与 60–70 秒配置、生产注入拒绝。`--run` 无任务时返回 `idle`（即使小时槽不足）且不建批；`--check` 的 `ready`、完成的 `finished` 和无任务的 `idle` 退出码为 0，容量等待 `waiting_capacity` 和干净让步 `yielded` 为 3，错误 `blocked` 为 2。即使页码全部访问，也不把去重结果或 total 相等当作同一时点的零遗漏证明；三级以下子节点、无代码节点、直属残差和详情覆盖另行验收。

handoff 断网测试验证旧队列 item/`sourcePages` 原样保留、新页新增 ID 可发现、旧 ID 重叠观察单列、原件/收据漂移拒绝预览，以及预览前后所有私有测试文件逐字节相同。旧 64 家和 salvage 的实际来源、现有详情 run 与未来候选队列之间的完整迁移验收仍属下一阶段；候选可发现并不等于当前活跃详情 run 已采纳。

## 本阶段离线验证

- `python -m unittest discover -s tests -p test_mca_area_page_observations_v1.py -v`：18 项断网测试全部通过，包含只读 handoff 的来源、私有输出与漂移门禁。
- `python -m py_compile scripts/run-mca-area-page-observations-v1.py tests/test_mca_area_page_observations_v1.py`：退出码 0。
- `python scripts/run-mca-area-page-observations-v1.py --check`：退出码 0；3,289 种子，已观测首屏 216、待首屏 3,073、已观测续页 0、待续页 5,849；三个发布标志均为 false。此命令只读，没有启动 `--run` 或真实官网请求。
- 本阶段只新增此方案、采集入口与测试；只读候选预览已实现，正式详情来源切换仍需在下一阶段独立设计、复审和验收。2026-11-20 地区首屏批次运行期间试过真实只读预览，因新批尚无 `receipt.json` 而按设计返回 `blocked/FileNotFoundError`；这只是运行中未封存状态，不是原件损坏。待批次终态后复核真实预览，本阶段未执行生产 `--run` 或真实官网请求。
