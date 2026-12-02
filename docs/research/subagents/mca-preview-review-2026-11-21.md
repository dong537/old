# MCA 本机预览只读审查与修复记录（2026-11-21）

## 范围与初始证据

审查 app/quanguo/mca-preview、components/McaPreview、lib/mca-preview、next.config alias 和 JSON builder。未访问官网、未运行采集 CLI、未改采集器。初次只读验证：17 项相关 TypeScript 测试与 3 项 JSON builder 离线测试均通过；未执行生产构建或浏览器验收。

初始发现：

1. **P1：重跑可能激活损坏的既有快照。** builder 的 target 已存在分支仅比较 manifest 的 snapshotId/sourceSnapshots，未读 index、field-catalog 和逐家 details。在临时 fixture 成功构建后，把 index.json 改为 {"corrupt":true}，再次 build 仍返回成功并更新 current。缺详情文件或旧映射产物同样不能被此分支发现。
2. **P2：冲突字段摘要仍被选边。** project 先把优先候选写入 index，再只记录 conflictFields。详情文案“摘要不选边”与之不一致，列表与详情仍直接显示该值。
3. **P2：列表“采集时间”实际取镜像快照时间。** page.tsx 对 sourceSnapshots[].capturedAtUtc 取最大值；该时间来自镜像封存，不是原始响应 fetchedAtUtc。当前 snapshot 示例最大镜像时间为 2026-11-20T15:49:43Z，但抽样源采集时间包含 2026-11-18。应改为“镜像封存时间”或显示真实采集时间范围；应用侧由主 Agent 处理。
4. **待对齐：显式 null ID 契约。** builder 对详情 sourceFields.axbe0001 为 null 时放行，loader 对存在的 null ID 拒绝。当前实际 131 对详情尚未证明触发；两侧应选择同一契约，避免将来生成不可读目录。应用与采集相关 ID helper 由主 Agent 决定，不在本次两项修复中扩大。

未发现 from 参数可跳出本预览列表：逻辑路由白名单、origin/path/hash 检查及已知 query 重建有效。默认开发入口固定 loopback。生产 alias 指向无私有数据 stub；私有 loader 同时限制 development 与显式预览变量。这个结论仅来自源码和离线测试，不能替代最终生产产物扫描。

## 获批的两项修复与数据流

仅修改 builder、本文件及其离线行为测试。current 指针暂不切换，正式数据与原件不原地修复。

- 既有快照复用前，将基于已验证镜像输入重新计算预期 manifest/index/field-catalog/逐家详情，与目标目录的完整文件集合及每个文件字节核对。缺失、多余、损坏或旧映射不匹配均报错，保留旧 current 和坏快照作为证据；不在原目录偷偷重建。
- 冲突字段的 index 值固定为 null，不再附一个选中的字段来源；所有原始观察和不同值仍在 list/detail 的 sourceFields 中，conflictFields 继续标记。这样摘要不选边，核对者仍可展开逐源证据。
- 先补失败回归，确认 RED，再实现、运行相关离线测试；只读验证 current 指向的所有现有文件。新的正确快照是否激活由主 Agent 后续通知。

## 验证结果

先用新回归证实 RED：旧 builder 可复用内容损坏或缺失的快照，且冲突字段仍选边。修复后 `python -m unittest tests.test_mca_observed_catalog -v` 为 4/4 通过；`node --import tsx --test tests/mca-preview-loader.test.ts tests/mca-preview-ui.test.ts tests/mca-preview-components.test.ts` 为 12/12 通过（本次复测）。前序相关 TypeScript 测试含 base path 共 17/17 通过。

`data/private/generated/mca-observed-catalog/current.json` 仍指向 `observed-cf070790c702aaadeeff357c`；本任务没有运行 builder 生成或激活新快照。该旧快照的 3,639 个 ID、4,407 条列表观察、131 条双端点详情和 151 条字段路径是之前私有预览的统计，不应视作修复后新映射已展示。当前修复的冲突摘要只有主 Agent 决定离线构建并切换新快照后才会出现在预览中。尚未进行生产构建或真实浏览器验收，正式公开门禁仍未放行。
