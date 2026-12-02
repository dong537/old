# 全国养老服务信息平台页面矩阵（2026-11-21）

## 范围、方法与证据等级

本轮只读取得 `https://yanglao.mca.gov.cn/` 的应用壳（HTTP 200），核对当期 Vue 路由包 `js/app.b1ecf853.js` 及首页、助餐、办事指南、地图、资讯与居家服务静态脚本。未调用机构列表或详情数据接口，也未登录。`app.b1ecf853.js` 的本地 SHA-256 为 `9c8d2ef35f2baece25e318c976c1e74fb7865bd88819001384a71bb558b3dd50`；首页共用脚本 `chunk-671542c7.6880ecf1.js` 的 SHA-256 为 `340f0b4b40daee4300715f3210692b7073655c02bfbf6e9fdc232666a66b4cf1`。以下“源码确认”仅证明当期前端声明与文案，不证明接口可用、数据完整或交互成功。

既有桌面首页截图 `C:/Users/Lenovo/AppData/Local/Temp/mca-institution-services-desktop-20261119.png`（2026-11-19，1440px）实见页头、搜索、热点服务、服务查询轮播、在线办理三标签、养老地图分类及底部四卡；地图主体当时未加载。既有移动观察见 `docs/research/subagents/two-site-mobile-layout-2026-11-19.md`：官网在 375px 视口仍呈约 1440px 桌面布局，本站不应复制该横向溢出。2026-11-21 本轮 CUA 浏览宿主不可用，未取得各二级页的当期渲染截图。

## 首页卡片的实际目标

| 首页位置与文案 | 当期源码目标 | 状态与复核条件 |
| --- | --- | --- |
| 服务查询：老年人能力评估 | `#/index/assessmentServicesList` | 路由名已声明；实际打开后内容待浏览器核对 |
| 服务查询：机构服务查询 | `#/index/institutionServicesList` | 同上；另有独立 `#/index/institutionList` 机构养老路由 |
| 服务查询：喘息服务查询 | `#/index/chuanXiServicesList` | 同上 |
| 服务查询：日托服务查询 | `#/index/riTuoServicesList` | 同上 |
| 服务查询：居家上门服务查询 | 声明 `homeServiceList`，点击分支实际调用 `onDevelop()` | 当前首页入口不导航，不能做成已有业务链接；独立路由存在不等于首页按钮已开放 |
| 服务查询：养老助餐点查询 | `#/index/foodAreaList` | 路由名已声明；结果与详情待核对 |
| 底部：养老人才/服务 | `#/index/nurseQuery` | 路由名已声明；查询结果待核对 |
| 底部：养老产品、公开/公示、网签入口 | 无 `routeName`，点击调用 `onDevelop()` | 当前仅“开发中”提示，不得为本站编造有效目标 |

首页在线办理设“个人事项 / 机构事项 / 办事指南”三标签。前两项从接口各取最多三条，具体可见事项依响应而变；第三项固定提供机构办事指南 `#/index/institutionGuideList`、个人办事指南 `#/index/personGuideList`。单项详情携带 `affairId`。不能仅凭首页静态脚本假定任何事项当前可办。

## 二级页面与字段矩阵

下表 URL 均以 `https://yanglao.mca.gov.cn/?#` 为前缀；“可核控件”来自当期静态组件文字。每行仍需对实际页面做桌面、移动、加载、空态、错误、点击结果和登录态浏览器验收。

| 页面组 | 路由 | 源码可核控件与字段 | 视觉证据状态及缺口 |
| --- | --- | --- | --- |
| 首页 | `/homePage` | 地区＋关键词搜索、热点服务、六项服务轮播、在线办理三标签、地图分类及底部四卡 | 2026-11-19 桌面截图已实见；本轮未重拍；手机响应式不成立 |
| 政策资讯 | `/index/newLasterList`、`lawList`、`policeDocumentList`、`standardList` 及对应 Detail | 资讯名称、来源、主题、发布时间、关键词搜索；代码也列政策汇编与详情 | 路由与文案已核，列表/详情的实际排版、分页、文档出口未实见 |
| 机构与社区服务 | `/index/institutionServicesList`、`institutionList`、`communityServiceList`，对应 `institutionServicesDetail`、`orgServicesDetail`、`communityServiceDetail` | 机构/社区服务分类、关键词与详情；机构详情另有既有浏览器单页证据 | 本轮未实见每个独立列表；不得把不同设施类型、服务与机构主体合并 |
| 居家及专项服务 | `/index/homeServiceList`、`assessmentServicesList`、`chuanXiServicesList`、`riTuoServicesList`，另有服务包路由 | 居家服务代码出现关键词、服务项目、功能定位、评价、详细地址等文案 | 路由与文案已核；具体筛选、列表卡和状态尚待浏览器验收；首页居家卡当前显示开发中 |
| 养老助餐 | `/index/foodAreaList`、`foodAreaDetail` | 关键词、助餐点类型/层级/服务模式/运营方式/厨房设施、餐位数、餐费、地址、地图 | 当期 `chunk-1e8f574c.7a378abd.js` 可核文字；无本轮渲染截图，不能确认字段逐家覆盖率 |
| 在线办理 | `/index/institutionGuideList`、`institutionGuideDetail`、`personGuideList`、`personGuideDetail`、`orderElderlyInstitution`、`grantApplication` | 事项名称、实施主体、材料必要性/类型/形式/份数、空表/样表下载与在线办事；有“本地区暂未提供在线办事事项”空态 | 当期 `chunk-c926d93a.892c2fdf.js` 可核文字；申请与预约流程、权限、外跳及状态未实测，不仿造成功提交 |
| 养老地图 | `/elderlyCareMap`、`/websiteMapElderlyCareServices`（独立于 `/index`） | 省市区、机构类型、名称、机构列表、可视区域、总数、重置；养老机构、社区设施、助餐点分类 | 当期 `chunk-1d4fa491.5cd254e9.js` 可核文字；既有首页截图地图主体未加载，点位、定位、路由交互待核 |
| 人才、辅助器具与宣传 | `/index/nurseQuery`、`nurseQueryResult`、`recruitList`、`talentEvaluation`、`qualityCourses`、`aidsRentalList`、`fireSafetyPublicity`、`illegalFundraisingPublicity` 等 | 路由及标题已核；底部人才卡直接指向护理员查询 | 各独立页面的字段、列表和视觉均待浏览器验收 |
| 登录后个人功能 | `/index/myInfo`、`agencyInfo`、`balanceDetail`、`evaluate`、`serviceComplaint` | 当期路由元数据标 `authorization:true` | 未登录，不得凭静态路由制造可匿名提交、支付、评价等成功态 |

## 对本站后续实现的约束

首页布局可按已实见的搜索→热点→服务/办事并列→地图分类→底部入口复刻，但所有按钮必须连到本站真实页面或明确可见“暂未开放”，不能把官网原脚本中的开发中入口改为假链接。二级页面的字段和版式在浏览器取得真实截图前仅是 DTO 候选；可先保留待核字段名与来源状态，不填造值、价格、资格、空床或成功交易。页面级视觉验收需逐路由完成，不能由静态路由存在或单张首页截图推断全站一致。
