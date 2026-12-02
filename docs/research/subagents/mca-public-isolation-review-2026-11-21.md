# MCA 私有快照与公开产物隔离复核（2026-11-21）

## 范围与结论

本次只读检查现有快照、应用装配和已生成的 out、.next、output；未访问全国养老服务信息平台，未运行采集器，未修改业务代码，也未重新构建。**当前已生成的公开产物中未发现 MCA 私有快照内容或标识。**这只证明本次检查的产物状态，不能证明后续改动或构建天然安全；发布前仍须重新构建、执行公开隔离扫描并复核产物。

## 证据

- next.config.mjs 仅在开发服务器且 ELDERCARE_PRIVATE_PREVIEW=1 时将 @mca-preview-data 指向 lib/mca-preview-local.ts；其他情形指向 lib/mca-preview-public.ts。生产构建若设置私有预览开关会报错。公开实现只返回 null／空 ID 列表／null 详情。
- out/quanguo/mca-preview/ 只有目录占位页和 unavailable 详情占位页，没有逐家详情页。该页面标记为 noindex。
- 执行 npx tsx scripts/check-public-output.ts 成功，报告扫描 10,741 个文件。对 out、.next、output 搜索当前及前一快照 ID、私有 scope 和私有目录路径，命中数为 0。搜索 sourceRelativePath、selectedFieldSources、orgBaseDetail 只命中 .next/server/app/quanguo/mca-preview/[id]/page.js 一个代码包；out 和 output 无命中。代码中的字段名本身不代表观察记录已外泄。
- 执行 npx tsx --test tests/mca-preview-loader.test.ts，5/5 通过，包括公开实现无私有目录、私有 loader 只允许显式开发环境、非法路径与 ID 拒绝。
- .gitignore 排除 data/private/、.next*/、out/、output/，但忽略规则不是发布隔离保证；上述构建装配与产物扫描才是本次直接证据。

## 快照变化与索引核对

检查期间 current.json 从 observed-cf070790c702aaadeeff357c 切换到 observed-4daf2c4031b329299880a9a7，因此不能混用两版计数。前版有 3,639 条索引、131 条双端点详情；新版核对时指针读取前后均一致，有 **3,726 条索引、131 条双端点详情、4,507 次列表观察**。新版 manifest 的 publishable、nationalComplete、snapshotVerified 均为 false；不能把它表述为可公开发布或全国全量名录。

新版 3,726 个索引 ID 均符合 loader 的 ID 规则，且互不重复；索引中 SHA-256 派生的详情相对路径全部匹配并且文件存在。details 目录有 3,726 个 JSON 文件，其中只有 131 个包含详情观察，其余文件承载列表观察，不能把文件总数当作已抓到逐家详细信息的数量。前版独立复核中曾出现 invalid_id=3639 的假阳性，原因是检查命令错误追加了正则转义；使用与 loader 等价的 fullmatch 规则复算后，前版及新版的非法 ID 均为 0。

## 发布前加固

1. 在 scripts/check-public-output.ts 的公开扫描规则中增补 MCA 专属标记和私有 schema 字段检查；当前扫描器主要覆盖现有其他来源的私有字段，不能把未命中视作规则已覆盖所有 MCA 泄漏形态。
2. 发布流水线固定输入快照及产物版本，记录构建开始/结束时的 current.json；若指针切换则重跑复核。当前采集进程可能继续更新指针。
3. 需要公开 MCA 数据时，先另设经来源、字段语义、隐私和授权审核的发布投影，再变更公开数据入口；不要直接把私有观察 JSON 放入 public 或静态导出目录。

本报告仅审查隔离，不对 MCA 数据准确性、完整性或公开展示许可作结论。
