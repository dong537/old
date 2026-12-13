# 查询性能浏览器验证

日期：2026-12-11。执行者：`query_loading_audit`。真实 Edge / Playwright CLI，自测，无真实用户参与；Browser 插件不可用，先前 CUA host 不可用，采用现有 Playwright CLI 会话 `query-speed`。未修改数据、采集器或部署。

## 当前状态

**稳定生产静态预览的本轮查询主流程、跨入口 smoke 和真实请求失败→重试已通过。** 验证地址为 `http://127.0.0.1:3011/eldercare/`。未做线上性能、限速、低端设备或真实浏览器 200% 缩放验证，不宣称完整 UI 验收或所有目录同等提速。

早期开发服务器 `http://127.0.0.1:3100` 与生产构建共用 `.next` 后，官方来源出现 `/icon.svg?e96744989230912d` 500。主 Agent 确认缺 `prerender-manifest` / webpack chunk 后，已停用该环境。以下保留其原始样本并明确标记；稳定静态预览未再观察到该 500。两种环境的计时不合并计算提升比例。

## 路线和真实 fixture

| 入口 | 路线 / fixture | 真实预期 |
| --- | --- | --- |
| 民政部平台 | `/quanguo/pingtai/`；`q=养老&page=2` 改 `q=和平`，另测 `养老` 第 1→2 页 | 总数 31,582；养老 14,141 条 / 1,415 页；和平 139 条 / 14 页；每页 10 条 |
| 全国登记主体 | `/quanguo/zhuti/?province=p-2e9414cac2ca&city=c-4906a49adc5c`（上海） | 全部 1,886；养老 1,384 条 / 70 页；每页 20 条 |
| 全国官方来源 | `/quanguo/laiyuan/?province=chongqing&city=chongqing`（重庆） | 全部 1,725；养老 758 条 / 38 页；每页 20 条 |
| 广州机构 | `/guangzhou/jigou/` | 235 条 / 12 页；选 2 家、查询、清除、第 2 页详情返回保留对比与页码 |
| 广东登记主体 | `/guangdong/zhuti/` | 全部 6,777；养老 3,478；无匹配 0；清除恢复 6,777 |
| 企业资料文章 | `/quanguo/zhuti/wenzhang/?province=p-2e9414cac2ca&city=c-4906a49adc5c` | 上海全部 1,839；养老 1,380；无匹配 0；清除恢复 1,839 |

查询检查路径：入口 → 填关键词 → 按钮/Enter → URL 与精确匹配数/页码/首条记录 → 翻页 → Back/Forward → 无匹配词 `QA无匹配20261211` → 清除恢复。没有仅等待旧列表可见就判定更新完成。

## 开发环境前后耗时样本

无节流、本地热编译后的单次墙钟样本；含 Playwright 点击前自动滚动与可操作性等待，不作为生产延迟或统计分位数。

| 动作 | 优化前 | 优化后观察 | 说明 |
| --- | ---: | ---: | --- |
| MCA 养老第 2 页 → 和平第 1 页 | 1,439ms | 90ms | 后测无相关 console error |
| MCA 养老第 1→2 页 | 1,403ms | 72ms | 同词同分页对比；和平第 1→2 页另测 76ms |
| MCA Enter 提交养老 | 未单独计时 | 80ms | 结果区焦点正确 |
| 登记主体上海 全部 → 养老 | 734ms | 77ms | 匹配 1,384 条正确 |
| 登记主体上海 养老第 1→2 页 | 555ms | 252ms | 首条由上海人寿堂养老服务（集团）有限公司变为上海沐禾养老服务有限公司 |
| 官方重庆 全部 → 养老 | 604ms | 80ms | **运行期间出现构建干扰；静态复测见下表，不合并计时** |
| 官方重庆 养老第 1→2 页 | 819ms | 852ms | **墙钟单次无改善，不能声称该样本翻页提速** |

官方翻页追加诊断：墙钟 837 / 1,376 / 1,363ms；同次浏览器 click 捕获到结果等待完成分别 59.2 / 48.9 / 62.3ms。延迟主要在 click 事件之前的自动滚动/可操作等待；该诊断仍发生于不稳定开发环境，仅说明测量组成，不替换前后对比或最终验收。

## 稳定生产静态预览复测

以下是无节流、本地静态服务的单次墙钟样本，只用于稳定环境功能及复用机制验证；服务压缩策略、编译方式与上表不同，不能直接作为同口径前后性能比较。

| 入口 | 查询 | 翻页 | 结果 |
| --- | ---: | ---: | --- |
| MCA：养老第 2 页→和平第 1 页，和平第 1→2 页 | 67ms | 49ms | 139 条 / 14 页；首条与第 2 页首条正确；历史恢复正确 |
| 登记主体上海：全部→养老，第 1→2 页 | 50ms | 213ms | 1,384 条 / 70 页；第 2 页首条上海沐禾养老服务有限公司 |
| 官方重庆：全部→养老，第 1→2 页 | 49ms | 842ms | 758 条 / 38 页；第 2 页首条忠县翠祥养老服务中心；**此墙钟样本仍偏高，不声称翻页耗时改善** |

按主 Agent 要求仅追加一次官方分页组成检查：页面直接进入养老第 1 页后，墙钟为 59ms，捕获真实 click 事件至结果等待完成为 35.5ms；`timeOrigin=1796981710019.3` 不变，manifest/index 请求总数维持 2，`errors=[]`。这说明单次自动化墙钟含点击前滚动/可操作等待，不能用该补测替换或平均掉原 842ms 样本，也不代表生产分位延迟。

## document 和索引复用

| 入口 | 稳定静态复测 timeOrigin | 同页后续索引请求 |
| --- | --- | --- |
| MCA | `1796981058859.8` | catalog 初载 1 次；查询、分页、Back/Forward 后零新增 |
| 登记主体上海 | `1796981101113.2` | manifest 和城市 index 各 1 次；查询、分页、历史、空态、清除零新增 |
| 官方重庆 | `1796981171867.1` | manifest 和城市 index 各 1 次；查询、分页、历史、空态、清除零新增 |
| 广东登记主体 | `1796981500671.2` | `/data/qcc/index.v1.json` 初载 1 次；关键词、空态、清除零新增 |
| 企业资料文章上海 | `1796981572336.5` | `/data/enterprise-articles/manifest.v1.json` 与上海 index 各 1 次；关键词、空态、清除零新增 |

优化前上述查询/分页均使 `performance.timeOrigin` 改变、重建 document，manifest/index 重新请求。优化后各自同页测试全程保持表中 timeOrigin 不变。

早期 dev 后测的 timeOrigin 分别为 MCA `1796979696385.4`、上海 `1796980253901.4`、重庆 `1796980378728.9`；同样已观察到资源复用。静态复测进一步确认该机制，未将不同 document 的 timeOrigin 互相比较为导航连续性证据。

- MCA：`/data/mca-catalog/index.v1.json?snapshot=catalog-b2a1cec3e46a468eb37f188e`，解压 40,134,717B，gzip 5,316,505B，transfer 5,316,805B。初载观察 382.4ms（前测约 455ms）；首次全量读取与解析仍存在。
- 登记主体：manifest `/data/qcc-national/manifest.v1.json`；城市 index `/data/qcc-national/p-2e9414cac2ca/c-4906a49adc5c/index.v1.json`，解压 631,958B / gzip 67,440B。后测 HTTP 缓存重新验证，transfer 300B，各仅 1 次。
- 官方来源：manifest `/data/national-official/manifest.v1.json`；城市 index `/data/national-official/chongqing/chongqing/index.v1.json`，解压 374,389B / gzip 62,352B。后测 HTTP 缓存重新验证，transfer 300B，各仅 1 次。

以上压缩/重新验证数字来自 dev 环境。静态服务的 MCA catalog 没有 gzip：decoded 40,134,717B、transfer 40,135,017B，初载资源观察 187.7ms。该数字不能与 dev 的约 5.3MB gzip 传输或耗时混用；首次约 40MB JSON 解码/解析的限制仍存在。

## 行为、焦点和显示检查

| 检查 | 已观察结果 | 限制 |
| --- | --- | --- |
| 页面身份 / 非空 / 无框架错误覆盖层 | 三主要入口稳定静态复测标题、真实列表、匹配数和首条正确 | 未测所有已接入目录 |
| Back/Forward | MCA/登记主体/官方恢复 URL、页码、首条记录；上海与重庆补测不同关键词之间 Back/Forward，输入值同步正确 | 未覆盖跨城市切片恢复 |
| Enter / 焦点 | MCA 聚焦 `SECTION#directory-results`；上海/重庆静态复测 Enter 后结果区 `tabIndex=-1`；早期官方 Tab 从关键词到“检索记录”，`:focus-visible` 为 true | 未重新执行全部键盘路径 |
| 空态 / 恢复 | 上海 1,886、重庆 1,725 的查询→无匹配→清除均在稳定静态通过；早期 MCA 清除恢复 31,582 | MCA 静态网络错误恢复独立验证见下节 |
| 1440×1000 | 已核对登记主体/官方无横向溢出，截图无新增布局异常 | MCA 此尺寸待补截图 |
| 375×812 | 早期三入口 `scrollWidth=375`；MCA/登记主体/官方截图均已目视，无明显遮挡；官方 1440px 截图亦已目视 | 未扩展静态环境布局矩阵，不作为完整响应式验收 |
| 200% | 登记主体/官方使用临时 CSS `zoom:2` 做布局压力观察，均无横向溢出；已恢复 CSS | **真实浏览器 200% zoom 未完成**。`Ctrl+Equal` 未改变 DPR/viewport，不能冒充真实浏览器缩放 |
| console / runtime | 稳定静态 MCA/上海/重庆/广州/广东/文章交互均未捕获新增 app error；官方无旧 icon.svg 500 | dev MCA 曾有既有 `/eldercare/images/eldercare-courtyard-original.png` 404；故障注入的预期 net error 单独记录 |

## 跨入口 smoke 与真实网络错误恢复

- 广州机构：初始 235 条，选 `gz-000001` 广州颐福居养老院有限公司与 `gz-000002` 广州市越秀区颐康卫生服务护理站有限公司(光塔街颐康中心)。查询“颐福居”得到 1 条，清空恢复 235 条，翻到第 2/12 页；`compare` 始终保留，同页期间 `timeOrigin=1796981217300.2` 不变。打开第 2 页首条“广州市越秀区大东街耆福护老中心”详情，再实际点击“返回机构列表（保留筛选）”，返回 `?page=2&compare=gz-000001%2Cgz-000002`，显示 235 条、已选 2 家及相同首条。详情往返属于跨路由导航，未要求保持 document；返回后 `timeOrigin=1796981490337.3`。`errors=[]`。
- 广东主体：按钮查询“养老”得到 3,478 条，当前 20 条名称均含关键词；Enter 提交 `QA无匹配20261211` 得 0 条；“清空条件”恢复 6,777 条。URL/列表同步，document 和 index 均复用，`errors=[]`。
- 企业资料文章：上海 1,839 篇中查询“养老”得到 1,380 篇，当前 20 个标题均含关键词；Enter 无匹配词得 0 篇；“清除搜索条件”恢复 1,839 篇且省市不丢失。URL/列表同步，document 和两份索引均复用，`errors=[]`。
- MCA 网络失败：测试边界用 Playwright `page.route('**/data/mca-catalog/index.v1.json*', route => route.abort())`，新 document 打开 `?q=和平`，真实资源请求失败。页面出现 `role=alert`：“这次没能加载机构目录”，提供“重试加载”、官方平台出口及真实 `Failed to fetch` 信息，没有伪造空结果。snapshot 已读取确认可见错误与操作。解除拦截后实际点击“重试加载”，恢复“匹配 139 条 · 第 1/14 页”，输入与 URL 均保留“和平”，`timeOrigin=1796981637677.3` 在重试前后不变，错误 alert 消失，恢复阶段 `errors=[]`。故障注入产生的 1 条预期网络 console error 不作为应用 runtime 缺陷；未改源码或数据。

## 证据位置

基线：同目录 `query-speed-baseline-metrics.json`、`query-speed-baseline-snapshot.yml`、`query-speed-page-baseline-snapshot.yml`、`query-speed-before.png`。

后测脚本和截图按主 Agent 要求留在 Temp，未复制进源码：

- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-after.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-edge-after.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-mobile-after.png`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-after.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-desktop-after.png`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-mobile-after.png`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-zoom-after.png`（CSS zoom 压力检查）
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-after.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-repeat.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-desktop-after.png`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-mobile-after.png`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-zoom-after.png`（CSS zoom 压力检查）
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-after-ready.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-after-ready.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-qcc-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-official-single-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-guangzhou-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-guangzhou-return-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-guangzhou-detail-static.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-guangdong-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-guangdong-ready-static.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-articles-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-articles-ready-static.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-failure-static.js`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-failure-static.yml`
- `C:/Users/Lenovo/AppData/Local/Temp/query-speed-mca-retry-static.js`

命令入口：`rtk proxy npx --yes --package @playwright/cli playwright-cli -s=query-speed goto|snapshot|run-code --filename=...`。未新建 Playwright 测试框架或安装项目依赖。

## 剩余风险及未来知识库兼容性

- 已完成稳定静态主流程、不同关键词历史输入、跨入口最小 smoke 与 MCA 网络失败/重试；剩余真实浏览器 200% 缩放、完整键盘路径、跨城市切片恢复未测。
- 未测线上、低端移动设备、限速、冷缓存、其他浏览器或所有已接入目录；不能据三入口样本断言所有目录同等提速。
- 全国 MCA 首次仍有约 40MB 解压 JSON，后续可另立任务研究数据分片；本轮未动采集或公开数据生成。
- 保留来源、快照身份和 URL 契约。客户端缓存仅为加速副本，不是权威数据；未来知识库应通过权威数据/adapter 接入，并继续按快照版本校验与失效，不让缓存改变来源语义。
