# 社区养老服务设施数据接入

日期：2026-12-15。目标是把 v3.35 新增的社区设施记录作为独立目录公开，保留来源和地区时点，不并入养老机构线索、机构查询或其统计口径。

## 目标与验收

- 公开快照准确包含 `src_id=mca-community-20261215` 的 46,173 条记录，稳定使用来源 `org_id`，不按名称或信用代码合并。
- 只公开 ID、名称、省市区、经核验可展示的地址、设施类别及来源信息。电话、坐标、工商映射、主体字段、内部核验字段不进入投影。
- 目录默认选中首个有记录的省和城市，每页 10 条。改省后直接选中该省首城。筛选在结果下方更新，省市、关键词和页码可由 URL 恢复。
- 首页只读小 manifest 与首个城市的前 10 条。选择其他地区时只取一个城市分片。加载失败可见并可重试。
- 正式源 URL、发布者、资料时点、授权口径和设施类别在页面可见。明确这批记录是 2026-12-15 的来源快照，不代表当前在营、备案或全国完整。
- 类型检查、投影与目录测试、Next 静态构建、sitemap 检查以及真实浏览器搜索、换区、分页、返回/前进和窄屏验证通过。

## 数据与来源

- Source of Truth：`national-eldercare-master/data/master_org_v335_final.csv` 中 `src_id=mca-community-20261215` 的记录；源 SHA 从 `qc/v335_active_switch_check.json` 核对。原 CSV 与其校验文件只读。
- 发布元信息：民政部全国养老服务信息平台，标题“全国养老服务信息平台-社区养老服务机构和设施全量导出”，来源 URL `https://yanglao.mca.gov.cn/#/index/communityServiceList`，资料时点 `2026-12-15`，来源清单标注“公开可引用”。
- 类型：社区养老服务设施，不能称为养老机构备案名录或当前在营清单。来源平台说明只作为条目级原始来源，不将汇总表描述为原件逐条复核。
- 公共投影只包含稳定 ID、名称、`province_g/city_g/district_g`、可信地址、设施类别和来源字段。空城市保留 `city=null` 并归入“未标注地市”；不从名称或地址猜地区。
- 地址使用 `addr_clean`。地址与名称相同、含坐标/身份证样式、仅有组号/门牌碎片或含遮蔽标记时，投影 `address=null` 并记录 `addressStatus=suspect`，不保存可疑原值。真实空地址保持 null 与 `not_provided`。
- 版本化快照置于 `public/data/community-facilities/`，manifest 汇总 31 省和城市分片地址；每个城市一个不可变 JSON 分片，另有初始地区首 10 条记录。前端不读取私有 CSV，不依赖源目录出现在 CI 中。

## 模块边界与数据流

```text
v3.35 主表 + QC SHA
  -> 一次性受控投影脚本
  -> manifest + 城市分片 + 初始列表 (public/data/community-facilities)
  -> `/quanguo/shequ/` 静态页面
  -> 当前省市分片的浏览器加载
  -> 搜索、分页、来源核对
```

- 投影脚本负责精确来源筛选、源完整性与发布字段校验、可疑地址抑制、地区分片和原子输出。它不改上游主表，也不挂入常规 `data:build`。
- `lib/community-facility-types.ts` 定义公开契约。`CommunityFacilityDirectory` 只编排 URL/客户端状态、分片请求、错误重试和可见 UI。查询过滤与分页规则放在可单测的领域 helper。
- 页面从版本化 JSON 读取资料。来源 URL 与资料时点属于数据，不写在组件业务记录中；结构化 `Dataset` 如添加，字段须和可见资料一致。
- SiteHeader 和全站搜索路由同步加入该目录入口；站点 sitemap 由现有静态导出流程生成。

## 接口与状态

- Manifest 字段：`schemaVersion`、`datasetId`、`recordCount`、单一 `source` 元数据、`provinces[{slug,name,recordCount,cities[{slug,name,label,count,url}]}]`。
- 城市分片字段：`schemaVersion`、省市名、`recordCount` 与按稳定 ID 排序的 records。每条只含上述公开白名单字段；`addressStatus` 区分 `available`、`not_provided`、`suspect`。
- URL query 保存 `province`、`city`、`q`、`page`。非法或已不存在地区回退到首个有效地区，状态同步到地址栏；Back/Forward、刷新和复制链接须恢复筛选条件。
- 分片请求以地区 URL 为缓存键，切换地区取消过期请求。请求失败不展示旧城市结果，显示可重试错误。
- 空筛选结果显示明确空态。缺失地市独立为一个选项。不存在地址或床位时不生成占位事实。

## 风险、验证与回滚

- 输入验证拒绝源 SHA、行数、稳定 ID、来源授权标记和来源元数据不符的快照，避免误投影 v3.34 数据或不可发布行。
- 受控坏地址规则须用真实抽样计数与 fixture 测试。被隐藏字段不得从 `addressOriginal`、电话、经纬度或工商信息补回。
- 浏览器核对默认页、省市切换、至少一个空城市、关键词无结果、分页、失败重试、Back/Forward、刷新、分享 URL、移动端和 200% zoom。静态构建在新导出目录运行，保护现有导出快照。
- 回滚仅删除本轮新增的页面、组件、类型、测试、投影脚本、计划和 `community-facilities` 数据目录。不会覆盖既有机构数据及工作区中的未提交改动。

## 研究记录

- 使用 `source-platform-planner` 重新确认对象、地区、来源、发布字段和时间口径。使用 TDD 先验证投影逻辑与目录过滤。
- UI 沿用现有静态地区目录，不做视觉重构；`frontend-design-anthropic` 不适用。
- `mcp__fast_context__fast_context_search` 因 Windsurf 未登录且无 `WINDSURF_API_KEY` 失败一次，未重复尝试；改用 `rg` 与入口调用链阅读。

## 2026-12-16 URL 同步修复记录

### 故障与根因

- 顶部搜索通过 Next `router.push()` 在同一路径更新 query。原社区组件仅在挂载和 `popstate` 时读取 URL，目录选区、输入框和结果因此可能滞留在旧条件。
- 原组件调用 `pushState` / `replaceState` 时复用 `window.history.state`。Next 15.5.29 的 app-router History 补丁在参数含 `__NA` 或 `_N` 时直接调用原方法，跳过同步 `useSearchParams` 的 `ACTION_RESTORE`。依赖证据位于 `node_modules/next/dist/client/components/app-router.js` 的 History 补丁。

### 实现与状态归属

- `CommunityFacilityDirectory` 使用局部 `Suspense` 和 `useSearchParams` 读取当前 query，省市、关键词和页码由该 query 派生。输入框草稿跟随 URL 关键词更新。
- History 写入传 `null`，由 Next 补丁复制内部路由状态并执行同步。目标 URL 与当前 URL 相同时直接返回，规范化使用 `replaceState`，用户操作使用 `pushState`。
- 城市分片缓存位于持续挂载的内容组件，加载 effect 依赖城市 URL、重试次数和参数就绪状态。关键词或页码变更复用当前城市分片。
- Suspense fallback 展示真实初始记录。参数就绪后执行分片加载、URL 规范化及完整数据下的页码收敛。分页复用 `DirectoryNavigation`，结果区域提供既有导航增强所需的标记。

### RED / GREEN

实际执行相同命令验证修复前后行为。

```powershell
rtk npx tsx --test tests/community-facility-page.test.ts tests/community-facility-query.test.ts
```

- RED 为 5 项中 2 项失败、3 项通过。新增的 Next search-params context 用例复现地区与输入未读取当前 query。
- GREEN 退出码为 0，5 项全部通过。新增用例覆盖真实 manifest 第二省第二城市、关键词去首尾空白、非法地区回退以及 80 字限制，既有页面 SSR、过滤与分页用例同时通过。
- 测试通过 `SearchParamsContext.Provider` 注入 query 并断言静态渲染结果。History 补丁行为来自 Next 源码阅读，动态导航、事件和请求次数仍需要浏览器验收。

### 待验与交接

完整构建和真实浏览器验收由父代理负责。本子任务交接时两项均为待验证，当前结果覆盖上述组件行为测试与源码核查。

- 顶部同路径搜索后，URL、地区、输入框和可见结果一致。
- 目录内搜索与清除、省市切换、分页、无结果和失败重试均可触发并恢复。
- 实际点击完成 Back/Forward，再检查刷新、直达和分享 URL 恢复条件。
- 同城市关键词与页码变化复用分片，切换城市和回访缓存时核对真实请求次数。
- 窄屏、200% zoom、键盘与焦点路径按原验收范围检查。

相关审阅与未来知识库兼容性记录见 `output/release-readonly-review.md`。
