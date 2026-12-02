# MCA 树后交接与全国完整性缺口（2026-11-19）

## 范围与现场快照

本轮只读检查了两级 handoff、Windows 计划任务、私有状态摘要、离线审计器及测试；唯一代码修复限定在 scripts/run-mca-stage-handoff.py 和 tests/test_mca_stage_handoff.py。未访问 MCA 站点，未启停任务，未改运行中的树采集器、manifest、请求账本或私有响应。以下状态是采集进行中的瞬时观察，不能当作全国数据快照。

- Eldercare-MCA-Tree-Auto-20261119 在检查时为 Running；地区树 area-tree-20261119/manifest.json 仍为 treeWalkComplete=false、rateLimited=false、lastError=null、82 个待查父节点、295 个已保存响应（runId tree-20261119-auto-018）。tree-20261119-auto-019.status.json 当时仍为 running。
- batch-runs/stage-handoff.status.json 为 phase=blocked，错误精确为 RuntimeError: area tree failed or rate limited; no next-stage request，记录时间 2026-11-19T04:30:25.798160+00:00；对应每小时计划任务上次退出码为 2。batch-runs/observed-stage-handoff.status.json 为 waiting/first-pages，未进入列表续页或详情。
- 根原文再捕获目录、正式地区种子和全国地区首屏目录当时均不存在；既有 public/data/ 也没有 MCA 机构目录。上述私有路径不应复制到公开站点。

## 按优先级的阻断与处理

### P0：旧树错误使首屏交接永久停在 blocked（本轮已修代码，现场尚未触发）

旧实现的 scripts/run-mca-stage-handoff.py 在 readiness() 前见到任意旧 blocked 就返回 2；所以即使 Tree Auto 后来得到干净终态树，计划任务也无法进入根原文再捕获或首屏。scripts/run-mca-observed-stage-handoff.py:109-143 又要求首屏 handoff 的 finished 状态，形成下游连锁等待。

修复只识别旧版**前置树错误**：精确错误文本、publishable=false、状态字段仅为旧前置状态字段，且根再捕获、地区种子、首屏均无下游痕迹。它先调用现有 readiness() 核对树 manifest、最终批次链、owned manifest 字节与 SHA-256、零待查父节点；未完成、仍报错或状态已进入下游时返回 2，并保持旧 status 文件字节不变。通过后仍须在树控制器锁和站点锁下二次核验，才按原流程进入再捕获。其它 blocked（包括再捕获漂移、429、首屏失败）、残留 running 仍须人工审计，不自动解锁。不要手工删除或重写现场 status 来促成采集。

树真正完成后，应观察下一次 Eldercare-MCA-Stage-Handoff-20261119 调度是否依次出现：干净最终 tree status → 两份根 HTTP 原文再捕获 → 地区种子审计 → 首屏控制器；再由 observed handoff 进入三级孩子探测、四级覆盖、small/large 续页和已观察 ID 详情。出现任何非预期 blocked，按对应私有子批次 status/log 和哈希停机审计；不能凭任务退出码 0 认定采齐。

### P1：把“已访问全部预期页”误当“全国零遗漏”仍不成立

scripts/run-mca-observed-stage-handoff.py:201-250,520-580 的终点是已知分区分页和**已观察列表 ID**详情，再生成 scope=verified_observed_mca_private_evidence 的私有产物；状态固定 nationalComplete=false、snapshotVerified=false、publishable=false（同文件 92-106 行，scripts/normalize-mca-observed-private.py:277-279）。即使 handoff finished，含义也仅是当前观察队列完成。

scripts/audit-mca-list-coverage.py:632-692,733-751 明列未冻结快照/唯一 ID 排序、父级直属残差未证穷尽、三级以下范围及无效官方地区代码、缺页或不稳定分页等原因，zeroOmissionProven=false。已存官方前端没有可见的稳定游标或按机构 ID 排序契约；省级 offset 分页曾出现跨页重复与轮次漂移（docs/research/mca-full-coverage-method-2026-11-19.md）。因此收齐 total/size 推导的页号、对所见 ID 逐家取得详情，都不足以证明无遗漏。

可执行后续：等采集停稳后，对冻结的输入文件集合运行离线列表覆盖审计，逐官方节点列出完整页号、原始字节哈希、total/唯一 ID/重复/轮次差异、父子包含与直属残差；处理无效代码及四级范围。若仍无稳定分页、精确直属查询或等效官方穷尽证据，保持 snapshotVerified=false，考虑有依据的官方批量数据渠道，不把观察数转成全国总量。

### P2：公开投影和发布门禁尚未接入

scripts/audit-mca-field-production-gate.py:827 固定 productionReady=false、publishable=false、snapshotVerified=false；scripts/audit-mca-production-readiness.py:149-173 对现代 national-area/level4 文件标记 modernObservationSourcesNotAudited，不能以旧试采报告替代正式来源链。package.json:17-23 与 .github/workflows/verify.yml:17 的发布校验没有 MCA Python 审计或 MCA 公开投影；public/data/ 无 MCA 机构数据目录。

公开上线另需完成：全国零遗漏与详情一致性证据、字段单位/时效和隐私/再展示范围审查、独立可回滚的 MCA 投影及严格路径/字段白名单、构建与浏览器验收。保持原始私有响应不入 public/；生产门禁未通过前不得把观察性产物标为全国正式目录。

## 离线验证记录

- RED：新增 test_prior_tree_block_recovers_only_after_clean_terminal_tree 后，旧实现运行 C:/Users/Lenovo/miniconda3/python.exe -m unittest discover -s tests -p test_mca_stage_handoff.py -q，20 项中 1 项如预期失败（2 != 0）。
- GREEN：补齐树仍未完成、最终批次错误、rate limit、其它错误、带 stage 及下游痕迹的状态不变测试后，相同命令 21/21 通过。所有测试使用临时目录和离线模拟响应，无 MCA 请求。
- C:/Users/Lenovo/miniconda3/python.exe -m unittest discover -s tests -p test_mca_observed_stage_handoff.py -q：29/29 通过。
- C:/Users/Lenovo/miniconda3/python.exe -m unittest discover -s tests -p test_mca_*.py -q：407/407 通过；对两处改动的 Python AST 解析、rtk git diff --check 均通过。它们只能验证代码和离线夹具，不能代替真实采集完成、全国完整性或公开发布验收。
