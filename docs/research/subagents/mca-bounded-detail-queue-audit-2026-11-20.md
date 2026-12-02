# MCA 有界详情队列只读审计（2026-11-20）

本轮只读取本地官方原件、队列构造器、旧详情缓存和 V7 封存收据；没有 HTTP、付费查询、数据改写或采集进程启动。供 `docs/superpowers/plans/2026-11-20-mca-bounded-detail-collection.md` 实施参考，**不是全国全量目录、当前营业状态或可公开发布的证明**。

## 数量与口径

| 口径 | 数量 | 说明 |
| --- | ---: | --- |
| 地区种子 | 3,289 | 已核地区树的种子，不是机构数 |
| 已保存并通过核验的地区首屏 | 216 | 本轮不补分页 |
| 尚无首屏的种子 | 3,073 | 不代表对应地区没有机构 |
| 首屏来源观察行 | 2,104 | 同一机构 ID 可在多个地区页出现 |
| 去重后观察机构 ID | 1,956 | `build_partial_queue()` 按原始字符串 ID 去重 |
| 重复观察行数 | 148 | 2,104 − 1,956；不把它们再算作机构 |
| 旧增量缓存完整 ID | 60 | `scan_incremental_cache()` 实际检查来源绑定、两端点及合成详情；不是只信 manifest 自报 |
| 旧增量缓存来源绑定 ID | 60 | 与完整集合相同，未发现额外待完成绑定 |
| V7 独立核验完整 ID | 1 | `7451`；与旧 60 个无重叠 |
| 已观察范围内完整 ID 并集 | 61 | 去重并集；不是全国完成数 |
| 已观察范围内待补详情 ID | **1,895** | 1,956 − 61；全部以已核来源页为入口 |

上述完整仅指已保存的两个详情端点符合本地核验契约，不保证每个业务字段非空，更不代表资料实时或机构当前营业。官方补充详情端点可能不返回机构 ID，核验其严格请求 ID、冻结 checkpoint、同批时间窗和合成详情；基础详情端点必须显式返回相同字符串 ID。

不要从 manifest 中不存在的 `completedIds` 推导零条或一条；本报告的 60 个旧完整 ID 来自真实缓存扫描返回的集合，再与通过独立核验的 `7451` 合并。PowerShell 的 `@($null).Count` 等空值包装不适合作为记录数。

### 可复核摘要

- 地区树种子 SHA：`a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094`
- 当前首屏 manifest SHA：`577655f0385ad6580fb20906dcfbe2984e91f77628093ec0886d974e40ac26d6`
- 观察队列 inventory SHA：`b53fa527ae22c708a2e4b1a438f64a420079110c08517cad491ac4a96fddc0f6`
- 旧完整详情 manifest SHA：`91c18a7cd04807e188ce44b76ee1ad1560ca88a2bd8b25f999c76587945da17a`
- V7 attestation SHA：`acad384ca8aa6e8b2d4eab0eba4e75f96ab274434adde2704e63e6c07d134334`
- `python scripts/verify-mca-v7-js-mirror-salvage.py --verify` 实测返回 `verified_private_detail`、`privateDetailComplete=true`、`httpRequestsThisV7=0`；历史 V6 `requestSlots=3`。三个发布标志均为 `false`。
- 旧缓存位置：`data/private/mca-institutions-2026-11-18/national-incremental-details-20261119/`，实际有 60 个 `details/*.json` 和 60 个端点 checkpoint 目录。

### ID 长度分布

| 字符串长度 | 4 | 5 | 7 | 8 | 9 | 10 | 16 | 18 | 19 | 22 | 31 | 32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 去重 ID 数 | 7 | 2 | 23 | 4 | 24 | 52 | 4 | 49 | 36 | 51 | 8 | 1,696 |

短 ID 一共 9 个，已完成 `7451`；尚待补的 8 个是 `13651`、`14294`、`7121`、`7177`、`7269`、`7417`、`7555`、`8905`。不能用固定 7 位以上正则遗漏它们，也不能将字符串转整数。

## 首批五家建议

以下是**建议的候选顺序**，不代表已经启动，亦不代表新入口已经采用此优先级。应由入口从已核队列内部选择，不能新增任意外部 ID 参数绕过来源检查。优先一个尚未灰度的 5 位 ID，再覆盖常见 32 位 ID；所有候选均未在完整集合中。

| 顺序 | 原始字符串 ID | 来源名单中的名称 | 地区代码 | 来源页 |
| --- | --- | --- | --- | --- |
| 1 | `13651` | 国药健康养老有限公司青岛养老管理分公司 | `370200000000` | 首屏 `00001.json` |
| 2 | `00dd3f99b24948f38ae092930ca147c3` | 山东东泰矿业公司医院养护中心 | `370300000000` | 首屏 `00001.json` |
| 3 | `0282849d58d89a290159001b36aa006f` | 上海市嘉兴路社区新港路长者照护之家 | `310109000000` | 首屏 `00001.json` |
| 4 | `0282849d5a891006015ac637de450008` | 上海延吉社区（吉善）长者照护之家 | `310110000000` | 首屏 `00001.json` |
| 5 | `0282849d5adb826d015b46f1c7e50004` | 上海鑫阳养老院 | `310116000000` | 首屏 `00001.json` |

这五家各有一份匹配来源页。原件路径规则为 `data/private/mca-institutions-2026-11-18/national-area-first-pages-20261119/area-<地区代码>/pages/00001.json`。

| 地区代码 | 原件文件 SHA-256 | 原始 HTTP body SHA-256 |
| --- | --- | --- |
| `370200000000` | `ea1375ce1d139ae94de127a49aec88e9cd1fb55636b6f7256f16daa72fa85462` | `3c81f0a4b9ff4c765541f47a186a43d74b68518a489a2106f614feeb872d7c46` |
| `370300000000` | `aa5463c68485fbba4506fbec1811744f28aed65150104d834e5db75681fff8aa` | `021a3abae3bfd23d378c000f93b72be83c20ed0ba95468d8596d8b28329e5f73` |
| `310109000000` | `ffefd1f0487a11b7923b5abbfcbb0f0d5299d47f9250233422b78a4cb90d6678` | `643d30a18b52f3303e62c68c4b365aa2c454aa114b1ee82762a61c73642aa32c` |
| `310110000000` | `d3e6a2633915982488b9bc2d6309af39a686525b4a6d2f24e463c42d5dfa6c5f` | `5965a00a8c0562f582e5f77daf208c9c51c9a000a9728fda5a0d7b714af857e5` |
| `310116000000` | `23cbb038739cdc90ff6f400318a197be5297c559ed148652be72491ca9cc5e9f` | `d448282018c8052ee62134bcbe27c0052f116e3d4e39367fd419a754ad98bd44` |

若入口使用普通字典序而未调整优先级，首批 5 家可能均为长 ID。不要为满足本建议修改官方队列或旧缓存；只在获批的新入口选择策略中实现并测试“先覆盖一条待补 5 位 ID”。

## 只读复核方法

本轮实际通过 `runpy.run_path(..., run_name='...readonly')` 加载以下既有函数；没有执行脚本 `main()`、transport 或 controller：

1. `scripts/build-mca-partial-queue-v6.py:build_partial_queue()` 重算官方地区树、首屏 manifest、原始列表及来源 SHA，得到 1,956 项。
2. `scripts/collect-mca-incremental-details.py:scan_incremental_cache(OUTPUT_DIR, queue)` 验证旧完整集合及来源绑定，均为 60。
3. `scripts/verify-mca-v7-js-mirror-salvage.py:verify()` 完整通过后，将其唯一 ID `7451` 并入。
4. 计算 `observed_ids - complete_ids`，得到 1,895；建议 5 个 ID 逐一确认在差集中，名称从该 ID 对应已核原始列表读取。

## 前台启动与进程证据的最小验收建议

这里“前台”指**采集器在当前终端直接运行**。新入口尚待实现与独立审查；下列命令来自冻结设计，是交付后的验收建议，本轮未执行，也不能视作启动证据。

```powershell
Set-Location 'C:\Users\Lenovo\Desktop\search\eldercare-sources'
python scripts/run-mca-detail-collection.py --check
python scripts/run-mca-detail-collection.py --run --run-id detail-20261120-batch-0001 --max-ids 5 --max-requests 30
```

- `--check` 应先显示 observed=1,956、complete=61、pending=1,895 以及真实准入状态；只读检查不能写账本或发校时请求。
- `--run` 使用全新 run ID；不要复用已存在、半写或 blocked run。5 家、30 槽是上限，包含校时、详情及允许的一次签名恢复，不能用“成功请求”数量代替全部请求槽。
- 运行前后保存 `Get-CimInstance Win32_Process` 对该脚本的精确进程条目：PID、父 PID、创建时间、可执行文件、完整命令行；按项目目录和脚本名限定，不能把其他 Python 进程计为采集器。
- 应同时交付 run 独占目录、状态/日志路径、当前 phase、已完成 ID/请求槽数量、最近状态时间和停止方式。仅 `Start-Process` 返回 PID 或 shell session ID 不证明采集在运行，更不证明请求成功。
- 首家保存后，另一个只读进程运行 `python scripts/run-mca-detail-collection.py --verify-run detail-20261120-batch-0001`，核验原始 body、两端点、收据和账本；运行中的未完成 ID 不能报为完整。
- 所有请求含跨机构边界都必须至少间隔 60 秒并加抖动；若每家重新建立 RateLimiter，须独立证明不会重置掉跨家间隔。共享每小时 60 槽只限制滚动总量，本身不等于最小间隔。
- 下一家没有 6 槽余量时应以 `waiting_capacity` 等可见状态停住；403/429 或结构/来源异常应停止整批并保留证据。停止当前前台任务用 Ctrl+C，之后读回终态/保留原件，不删 stop，不杀无关进程。

如果“前台”实际指网站 UI，本任务没有新增网站数据，不能以该私有采集进程验收网页变化；网站启动应继续遵循项目 `package.json` 的已有 `dev:directory`/`preview` 路径，不能把私有观察缓存直接投影为公开目录。

## 旧 60 家的 V7 严格端点实核

2026-11-20 追加纯只读核验：先以真实 `scan_incremental_cache()` 得到旧 60 个完整 ID，再对每家的两个 checkpoint 调用 `attest-mca-v6-js-mirror-salvage-v7.py:checked_endpoint(name, identifier, wrapper)`，并核对 checkpoint 与合成详情中对应 wrapper 完全相同。检查覆盖请求方法、精确 URL、原始字符串请求 ID、HTTP/业务状态、原始 body SHA、解析结果及时间先后。

| 检查项 | 实际结果 |
| --- | ---: |
| 旧 scanner 完整 ID / 来源绑定 ID | 60 / 60 |
| 严格双端点通过 ID | 60 |
| 基础端点显式返回同一字符串 ID | 60 |
| 补充端点缺 ID 键，按已批准契约允许 | 60 |
| 补充端点显式返回 ID | 0 |
| 异常机构 ID | 0 |
| HTTP 请求 / 文件写入 | 0 / 0 |

执行时通过 Python audit hook 拒绝网络连接、DNS 解析、文件写入和目录变更，并使用 `python -B` 禁止字节码缓存写入；没有打印回包或联系人。这一实核补充了旧 scanner 对空回包 ID 较宽松的缺口；当前真实旧回包仍满足新的严格端点契约，不需要重抓旧 60 家。

## 新采集入口 `--check` 实测

读取入口源码确认 `--check` 只调用本地队列构造、旧详情/V7 及新 run 收据校验、站点冷却文件与共享小时槽账本的读取路径；不会触发 `--run` 里的传输、计时请求或账本写入。2026-11-20 执行 `python -B scripts/run-mca-detail-collection.py --check`，退出码为 0，返回 `phase=ready`、`observedIds=1956`、`completedIds=61`、`pendingIds=1895`、`availableHourlySlots=57`，三个发布标志均为 `false`。此命令只检查本地状态，**没有启动采集**；可用槽数是检查时刻的动态值，不作为恒定预算。
