# 用户 DevTools 请求清单（2026-11-21）

## 证据与安全边界

用户提供的本地粘贴文本包含 16 段 curl 请求文本，同一目标机构 ID 为 `73b3cb4d5bc6414da08ba9ac35b04405`。该 ID 不在当前公开的 3,726 个 MCA ID 快照内。本文只记录端点路径与参数形状，不复制文件 ID、Cookie、动态认证头、签名或完整请求。文本混有 “Unsupported URL scheme ;” 和插入的数字行，不能原样当作可运行采集脚本。它证明浏览器曾发起这些请求，**不证明各请求返回成功、返回字段、所有机构均需调用相同端点，或今日接口仍不变**。

## 请求结构

| 次数 | 端点 | 参数形状 | 初步用途与待验证项 |
| ---: | --- | --- | --- |
| 3 | /console/dsrpt/dict/typeWithapp | GET: type、appId | 字典请求；需核对返回值与业务字段映射 |
| 1 | /ylfwpt/ylfw/orgBaseDetail | POST 表单: axbe0001 | 基本详情；现有双端点采集已覆盖该路径 |
| 1 | /ylfwpt/personalCenter/orgEvaluate | POST 表单: current=1、size=10、axbe0001 | 评价第一页；需核对 total、分页、正文及隐私范围 |
| 8 | /ylptinterface/comm/file/downloadUrl | GET: fileId | 8 个互不相同的 32 字符文件 ID；需核对返回 URL 类型、有效期、展示授权与图片关联 |
| 1 | /ylfwpt/ylfw/yangLaoOrgDetail | POST 表单: axbe0001 | 机构养老补充详情；现有双端点采集已覆盖该路径 |
| 1 | /ylfwpt/ylfw/chuanXiOrgDetail | POST 表单: axbe0001 | 喘息服务详情；是否所有机构需要该端点须按真实服务类别/前端触发条件验证 |
| 1 | /ylfwpt/ylfw/riTuoOrgDetail | POST 表单: axbe0001 | 日托服务详情；同上 |

附件没有列表页的 XHR 请求，也没有可归因于 communityServiceList 的列表或详情请求。因此不能据此新增社区机构数、社区 DTO 字段或宣称列表覆盖。浏览器顶部截图的末页 3561 是该次界面的分页显示；2026-11-21 15:26:42 UTC 本机另以无显式筛选请求得到 total=39,376、size=10、expectedPages=3,938。两者筛选与采集时点不同，不能混写成同一全量。

## 对现行项目的含义

当前 131 个“有详情”表示已经取得并投影 orgBaseDetail 与 yangLaoOrgDetail，**不等于已取得官网详情页全部网络数据**。如果后续要逐家复现页面，还需在明确触发条件及返回结构后采集评价、适用的附加服务端点、图片 URL，并保留各端点未采、源站空值和请求失败三种不同状态。现有 3,595 缺双端点详情的队列也只是已观察快照的一部分，不覆盖截图所示约 3.5 万条列表结果。

任何真实请求继续使用项目共享站点锁、请求账本、校时、低频及 403/429 停止规则；不得重放附件中的过期认证头或把一次浏览会话的 Cookie 提交到仓库。
