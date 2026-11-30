# 采集数据私有归档范围审计

审计日期：2026-11-30。仅离线只读盘点、SHA-256 比对；未运行采集器，未修改主仓原件，未在本任务中上传或生成归档。服务器验收以归档 Agent 的清单和回执为准。

## 边界与当前结论

首包清单为 `output/scraped-data-sync-20261130/manifest.v1.json`，覆盖桌面 2026-11-30 合并批次 7 件、WorkBuddy 历史数据 6 件和 `search/newdata` 原始镜像 1,836 件，共 1,849 个逻辑文件。`sourceSha256` 用于判断原文件是否已覆盖，不能将 SQLite 冻结或脱敏后的 `archiveSha256` 当作原件 SHA。

主仓 `C:/Users/Lenovo/Desktop/search/eldercare-sources/data/private` 仍有首包之外的历史业务原件，已把下列明确范围交给补充归档任务。因此不能仅凭首包宣称所有历史原件都已同步。镜像不是权威数据源；若正文相同，只保存一份内容对象并保留来源路径关联。

当前 worktree 的 `data/private` 只有 11-24、11-30 的规范导出 CSV、失败隔离 CSV 和空 `generated` 目录。这些是已备份原数据库的派生产物，没有发现该 worktree 独有的业务原始来源。

## 明确需要补充的源组

以下均相对于主仓 `data/private`。件数为逻辑文件数，不能相加充当机构数量；补包仍须跨组按原 SHA 去重并脱敏。

| 源组 | 本轮核对范围 | 原始字节 | 首包比对与处理 |
| --- | ---: | ---: | --- |
| `national-official-source/raw` | 126 件 | 17,687,105 | 官方 HTML、附件、原始 CSV；保留，不按 CSV 扩展名排除 |
| `national-official-source/research-20261118/raw/nanjing-202611-rendered-table.json` | 1 件 | 46,658 | DOM 原始表格采集，保留 |
| `official-downloads` | 4 件 | 24,197 | 两份 XLSX 和对应 `.source.json`；首包无同 SHA |
| `official-html-lists` | 6 件 | 657,176 | 三份 HTML 和对应 `.source.json`；首包无同 SHA；排除派生 `candidate-index.json` |
| `peer-platforms/raw` | 267 份 HTML | 20,086,791 | 商业站原始响应；首包无同 SHA，附必要来源清单 |
| `registration-full/raw` | 126 件 | 303,451 | 工商接口原始 JSON；首包无同 SHA |
| `guangdong-eldercare-source/api-raw` | 654 件 | 1,756,335 | 原响应，首包无同 SHA；另 654 份 `*.request.json` 为请求配置，排除 |
| `guangdong-eldercare-source/source-raw` | 74 件 | 11,435,652 | 原始官方附件/图片名单等；图片裁切 `part_*` 可在保留原 WebP 后排除 |
| `guangdong-eldercare-source/research-batch25-mass-entity-search/**/*.response.json` | 682 件 | 979,889 | 独立实体查询响应，首包无同 SHA |
| `guangdong-eldercare-source/research-batch27-entity-search/**/*.response.json` | 795 件 | 1,035,458 | 独立实体查询响应，首包无同 SHA |
| `guangdong-eldercare-source/research-batch28-xlsx-gap/**/*.response.json` | 31 件 | 57,295 | 独立实体/工商响应，首包无同 SHA |
| `guangdong-eldercare-source/research-batch17-open-data/files` | 661 件 | 22,981,419 | 535 XLSX、126 XLS；保留，配最终来源映射；`requests/` 排除 |
| `mca-institutions-2026-11-18` 中原始 pages/detail-checkpoints/details JSON | 未覆盖 67 件 | 1,549,123 | 747 件业务原件中 680 件已同 SHA 覆盖；只追加差集 |
| `mca-v6-short-id-recovery-20261120` 的机构 ID `7451` 原响应 | 3 件 | 10,141 | 两个详情接口响应和合并详情；不是 7,451 家机构 |
| `eldercare-multisource-b3-20261118` 扁平响应及来源 meta | 140 件候选 | 3,840,364 | 按下述有限规则选原件，再去重/脱敏 |
| `eldercare-regional-b4-20261118` 扁平响应及来源 meta | 6 件候选 | 701,850 | 三份 HTML 和三个 meta |
| `yanglaocn-20261118/access` | 2 件 | 510,441 | `detail-direct.response.bin` 与 `homepage-direct.response.bin` |
| `qcc-institution-reference/养老机构信息.xlsx` | 1 件 | 4,691,840 | 用户提供的 41,955 行历史参照表副本；来源/资料时点沿用既有说明 |
| `family_fields_official.2026-09-23.raw.csv` | 1 件 | 34,119 | 广州 235 家官方原始九字段输入，SHA `9260f573915bd78497906e3c75b3dab2f306b68a8fafeb68de2c1af112b5eace` |

广东 `research-*` 的原始附件还分布在 `raw`、`source-raw`、`discovery-raw`、`sources`、`files` 及扁平目录中，不能仅按目录名 `raw` 决定是否为原件。补包使用有限后缀集合 `.html/.pdf/.xlsx/.xls/.docx/.bin/.raw/.png/.jpg/.webp` 加 `*.response.json`，并排除请求配置、开发环境、扫描预览、裁切/放大图、解析和汇总产物。最终精确清单及总字节以补包 manifest 为准。

扁平源组规则：选择 `.html/.bin/.raw` 或文件名匹配 `(?:-response|[-.]meta)\.json$`，排除 robots、headers、parsed、derived、reconciliation、summary、candidates。meta 是原响应的来源关联证据，不是把整个运行目录归档。

## 已覆盖或明确排除

- `mca-detail-collection` 的 72 件业务原始 JSON（1,406,180 字节）、`mca-newpage-detail-collection` 的 3 件（72,475 字节）、`mca-unified-detail-raw-v1` 的 36 件（822,858 字节），均逐 SHA 与首包一致，不重复保存正文。
- 旧 `mca-v6-short-id-recovery-mirror-20261120` 的 1,273 个内容对象中，1,249 个同 SHA 已覆盖；剩余 24 个共 428,431 字节，混合运行账本、证明记录及少量业务正文。业务正文优先取对应权威原路径差集，运行账本不纳入原始业务备份；不能把 24 个对象当成 24 家新增机构。
- `generated`、`cleaned`、`exports`、机构缺口/对照/去重报告、候选队列、scheduler/controller 状态、跨 lane 采用记录、统计、余额、账本和运行日志均为派生或运行材料，不作为原始业务文件重复备份。
- `guangdong-eldercare-source/snapshots` 两个历史回退目录是旧副本；不再递归纳入其依赖、可执行程序、缓存和镜像。主源集合的业务原件按 SHA 保存。
- `research-batch17-open-data/requests/` 是请求与失败探测；它与 `files/` 中真实公开下载附件是不同集合。排除前者不能推导整个批次没有数据。
- `national-official-source/research-20261118/analyze-nanjing.py` 与 `nanjing-diff.json` 为脚本/派生差异；排除。`raw` 内两份 `anhui-suzhou-business-report-*` HTML 是原件，不能因为文件名含 report 而误排。
- 配置、凭据、认证/会话文件、SQLite WAL/SHM、第三方脚本及开发环境均不备份。JSON 原始响应包装可能含 request/authorization，必须按字段脱敏并保留原 SHA 与归档 SHA；不把敏感包装放进公开目录。

## 与公开网站的关系

`data/raw/national-official-source-manifest.json` 锁定 23 个官方来源。主仓原始文件中有 24 个文件命中这 23 个来源 SHA（济南同一来源有一份重复），说明这些来源已有公开目录投影；原始附件本身仍需私有备份。原件未与公开 JSON 字节相同，不等于该来源的机构从未展示。

机构 ID `7451` 的三件旧响应或首包之外的原始列表，均不能直接作为新增公开机构数量；只有通过正式导入合同与字段核对后才能进入公开目录。本任务仅确定私有保存范围，不扩大公开字段和数据可信度声明。

## 尚需闭环

最终补包范围已独立复核：`output/scraped-data-sync-20261130-history/scope.v1.json`，5,544 个逻辑文件、201,775,937 原始字节，清单 SHA-256 为 `916a23be1763651adb1009ea00d5f4fc312910e0be85a2f8a6f5df5ed2e1c0ae`。它从初始候选中剔除 24 张有原 PDF/WebP 的派生图、1 份站点配置响应、17 份 HTTP headers 文本与 1 份第三方 JavaScript。未纳入请求配置、运行日志、开发环境或旧快照目录；官方接口返回的 preview HTML/JSON 与原始 DOM 表格仍保留。

归档 Agent 正按该清单冻结封包、逐 SHA 去重、扫描脱敏及独立校验。父 Agent 按服务器私有目录的上传回执、哈希和权限核对，确认补包覆盖后再将本报告的“需补充”更新为“已覆盖”。本报告不替代服务器验收，不宣称任意未审计的本机目录都已归档。
