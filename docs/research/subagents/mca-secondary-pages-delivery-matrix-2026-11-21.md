# 全国养老门户二级页面交付矩阵（2026-11-21）

## 用途与证据

这是给本站下一轮页面开发使用的决策矩阵，不是官网页面视觉验收。官网当期路由包只证明路由声明和部分静态文案（R）；2026-11-19 首页与 2026-11-21 单家机构详情截图是实见（V），不能外推到下列二级页。2026-11-21 官网列表访问返回 403/WAF（B）；本轮未重试官网、未访问数据接口。原始证据及逐字段说明见 docs/research/subagents/mca-full-pages-2026-11-21.md、mca-secondary-pages-audit-2026-11-21.md 和 docs/research/official-site-page-inventory-2026-11-21.md。以下“保留外链”指本站明确标识离站，不能承诺官网目标当前可打开。

## 路由、本站落点与发布条件

| 优先级 | 任务组及官网 Hash 路由（R） | 本站入口和已具备能力 | 下一步最小交付；上线前置条件 |
| --- | --- | --- | --- |
| P1 | 机构来源核对：/index/institutionList；指定单家 /index/orgServicesDetail | 首页机构搜索、主导航服务查询进入 /quanguo/cankao/；另有 /quanguo/laiyuan/ 的地方官方快照，详情来源可追溯。指定详情有 V 级单页截图。 | 继续完善本站真实目录的筛选→详情→来源→返回；三个事实类型（来源线索、地方快照、登记主体）保持分开。官网列表的当前版式和交互为 B，不能声称一比一。 |
| P2 | 办事指南：/index/personGuideList、personGuideDetail、institutionGuideList、institutionGuideDetail | SiteHeader 在线办理与 HomeOnlineTabs 三标签均提供标注的官网出口；本站不接收申请。 | 如需本地指南库，先取得地区、事项、实施主体、材料、版本、原文及更新责任。下载和提交结果需真实浏览器/权限验收；此前保持外链。 |
| P2 | 其他服务：/index/assessmentServicesList、chuanXiServicesList、riTuoServicesList、homeServiceList、foodAreaList、foodAreaDetail、communityServiceList | 首页喘息和日托卡外链；能力评估在热点条外链；居家卡明确不可用；无全国助餐、社区设施或评估库。 | 每一服务类型独立定义设施/服务身份、地区、服务项目与来源，勿合并为养老机构。现行列表、详情、筛选、价格与状态未实见；有可发布逐点来源后才建本站页面。 |
| P3 | 养老地图：/elderlyCareMap、/websiteMapElderlyCareServices | SiteHeader 外链；本站首页仅省份文字索引与官网出口。V 级首页截图中官网地图主画布空白。 | 先取得有发布权且核过坐标系、精度及设施类型的点位，再做地图与列表联动。地址或未经核验的原表坐标不能作为点位。官网现行点选、缩放与移动布局仍待实见。 |
| P3 | 政策资讯：/index/newLasterList、lawList、policeDocumentList、standardList 及详情路由 | SiteHeader 政策资讯外链；/rules/ 是本站收录方法，不是政策库。 | 若建内容库，逐篇保存发布机关、原文、发布日期、效力/版本与许可，明确搜索和分类；详情精确路由与当前列表布局尚未实见。 |
| P4 | 人才/辅助器具：/index/nurseQuery、nurseQueryResult、recruitList、talentEvaluation、qualityCourses、aidsRentalList | SiteHeader 人才栏目外链护理员查询；本站无护理员、职位、课程、租赁供给。 | 先取得授权数据及身份/隐私边界；查询结果、招聘投递、评价、报名或租赁均不能用静态成功态代替真实流程。 |
| P4 | 安全教育：/index/fireSafetyPublicity、illegalFundraisingPublicity | SiteHeader 外链消防宣传；本站无独立内容库。 | 核对可发布原文、出处和时效后再建内容页；列表/详情的现行视觉、分享和下载结果未知。 |
| 待核 | 养老服务消费补贴：独立二级路由未证；/index/grantApplication 不能仅凭名称认定为该栏目 | SiteHeader 明确以官网 /homePage 作兜底外链，本站没有资格、申请、审批功能。 | 先实测主栏最终 URL、地区资格、申请身份和材料，再定义本站信息页；未取得完整业务接口前不做申领。 |

## 本轮与后续验收

本站现有二级能力集中在机构线索、官方来源和登记主体，后三者不能因统一门户外观而变成“当前在营养老机构”。二级栏目目前只有 R 级路由/文案证据，没有当期渲染截图；V 级首页和机构详情不构成其视觉验收。若官网正常访问，每条高优先路径保存最终 URL、1440/375px 截图、主操作、筛选/分页、详情与返回、空/错态、登录/权限及控制台记录；本站对应测试需核验出入站提示、真实来源和恢复路径。若继续 403，保持待核，不绕过风控。

本轮只读核对 SiteHeader.tsx、HomeOnlineTabs.tsx、app/page.tsx 与既有研究记录；没有修改业务、公开数据或私有采集原件。
