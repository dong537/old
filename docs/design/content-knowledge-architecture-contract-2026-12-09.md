# 养老信源内容与知识库前端兼容契约

日期：2026-12-09
状态：前端兼容性设计与字段规划；不代表管理后台、知识库接口或云资源已经建设

## 目标

让现有前端可以逐步接入人工上传资料、采集数据、知识库文章、审核发布和增量更新，同时保持普通用户界面简洁、真实、可追溯。当前页面继续使用已有真实数据；没有审核通过的内容时不展示空栏目或虚假入口。

## 内容类型

| 类型 | 公开栏目 | 主要关联 |
| --- | --- | --- |
| `knowledge` | 养老知识 | 主题、地区、服务；可选关联机构 |
| `news` | 政策资讯 | 发布单位、政策主题、地区、来源 |
| `product` | 机构或服务详情中的相关内容 | 机构、服务、地区、来源 |

类型是内容用途，不等于权威等级。科普、资讯和产品内容都必须单独声明真实来源；AI 辅助生成不改变来源性质，也不能替代人工审核。

## 建议统一字段契约

以下是前端需要兼容的最小公开内容模型。名称用于约束未来接口与本地快照，不要求本轮立即创建类型或接口。

```ts
type ContentKind = 'knowledge' | 'news' | 'product';
type ReviewStatus = 'draft' | 'in_review' | 'approved' | 'published' | 'withdrawn';
type SourceDateKind = 'as_of' | 'published' | 'exported' | 'retrieved' | 'unknown';

interface PublicContentRecord {
  schemaVersion: string;
  contentId: string;
  revision: number;
  kind: ContentKind;
  title: string;
  slug: string;
  stablePath: string;
  summary: string | null;
  body: ContentBlock[];
  regions: RegionRef[];
  institutionIds: string[];
  serviceIds: string[];
  topicIds: string[];
  tags: string[];
  sources: SourceReference[];
  reviewStatus: ReviewStatus;
  publishedAt: string | null;
  updatedAt: string | null;
  locale: 'zh-CN';
}

interface SourceReference {
  sourceId: string;
  sourceType: 'official' | 'third_party' | 'platform_organized';
  name: string;
  publisher: string | null;
  originalUrl: string | null;
  dateKind: SourceDateKind;
  date: string | null;
  note: string | null;
}

interface RegionRef {
  provinceCode: string | null;
  provinceName: string;
  cityCode: string | null;
  cityName: string | null;
  districtCode: string | null;
  districtName: string | null;
}
```

`ContentBlock` 可以承载段落、标题、列表、表格、引用和经授权媒体，但公开投影不得包含编辑器内部状态、审核意见、提示词、模型输出日志或私密附件地址。

## 字段语义

1. `contentId` 是稳定、不可复用的内容标识；标题和 slug 改变时仍能追踪同一内容。
2. `stablePath` 是公开引用地址。历史地址迁移时应保留重定向或 canonical 关系。
3. `revision` 递增，不覆盖旧版本的审计记录；公开页面默认只读取当前已发布版本。
4. `reviewStatus` 供发布门禁使用。普通用户页面只渲染 `published`，不展示内部审核流程。
5. 来源日期必须用 `dateKind` 区分快照日期、资料截至日期、发布时间、导出日期和获取日期；未知时明确为 `unknown`，不得用收录日期替代。
6. `institutionIds` 和 `serviceIds` 使用稳定业务标识，不以机构名称作为唯一关系键。
7. 自动关系必须保留依据和置信边界。名称相似、同地区或同关键词只能产生候选关系，不能自动成为公开确定关联。

## 公开投影与管理数据边界

- 公开前端只接收已审核可发布字段，联系方式和个人信息按公开合规结果投影。
- 管理后台未来可保留原件位置、审核意见、编辑记录、模型信息和内部核验字段，但这些字段不进入公开内容接口。
- “复制资料引用”读取公开投影中的标题/机构名、来源、带日期语义的日期和稳定 URL。
- 原始数据下载、校验信息或版本清单若有公开价值，应通过独立资料核验入口提供，不混入普通正文。

## 可复用前端边界

后续实现优先收敛为以下职责，而不是按栏目复制页面：

- `ArticleLayout`：文章标题、摘要、正文、目录、日期和阅读宽度。
- `SourceSummary`：来源名称、日期语义、原文入口、稳定引用和纠错。
- `ContentList`：按分类、地区、主题和来源展示已发布内容。
- `RelatedContent`：根据真实关系展示相关政策、科普、服务或机构内容；无结果时不渲染。
- `InstitutionDetail`：机构事实与未来产品类文章插槽，事实数据和文章内容分开。
- `ContentRepository`：屏蔽本地静态文件、COS 对象和未来知识库接口的差异。

现有 `InstitutionCitationPanel`、来源详情组件、文章详情组件和机构详情组件应作为后续收敛起点，避免并行创建多套相同来源卡片。

## 初始 HTML、索引与引用

- 标题、摘要、正文、来源、日期和稳定 URL 必须存在于初始 HTML；客户端增强不能是核心事实的唯一来源。
- 使用真实的 `h1/h2/h3`、`article`、`time`、来源链接和可见文本。结构化数据只能使用公开且真实的字段。
- 正式开放索引前需单独确认 robots、canonical、公开范围和隐私，不因建设知识库而自动开放所有内容。
- 已撤回内容需要明确状态页或合适的 HTTP/重定向策略，不得静默改成其他文章。

## 增量发布与 COS 兼容方向

推荐使用版本化公开投影，而不是让前端直接读取采集数据库：

```text
content/manifest.v1.json
content/indexes/{kind}/{region-or-topic}.v1.json
content/items/{contentId}/revisions/{revision}.json
content/items/{contentId}/current.json
```

- manifest 只保存版本、更新时间和分区入口；列表按分类、地区或主题读取小型索引。
- 单篇内容按 ID 和 revision 读取，配合 ETag、Cache-Control 或版本 URL 缓存。
- 发布新版本时先写不可变内容对象，再原子更新 `current` 或版本清单；失败不影响旧版本。
- 前端通过可替换 repository 获取内容，未来可以从本地快照迁移到 COS 或知识库接口。
- 不把全国全量文章序列化进单页 HTML，也不要求每次新增文章全站重建。具体采用按需服务端渲染、缓存再验证或增量导出，需要在后台架构确定后另行选择。

## 导航与空栏目

- 导航结构预留“养老知识”分组位置，但只有当公开内容索引中存在至少一篇 `published` 的知识文章时才显示。
- 管理后台、AI 生成、草稿箱和审核入口不出现在普通用户导航。
- 首页相关内容模块遵循同一规则：有真实发布内容才渲染，无内容时整个模块省略。

## 每轮报告必填：未来知识库兼容性

每次前端修改报告至少回答：

1. 本轮是否把业务内容写死进组件；如有，为什么是界面文案而不是可管理内容。
2. 是否复用了文章、来源、列表、相关内容和机构详情组件。
3. 是否保持稳定 ID、日期语义、来源、地区和关联字段。
4. 核心内容是否仍在初始 HTML 中。
5. 是否新增必须全站构建才能更新的耦合。
6. 是否向普通用户暴露内部技术字段或尚不可用的后台能力。

## 本轮未决定事项

- 管理后台技术栈、账号和权限模型。
- AI 模型、提示词、知识库检索和生成流程。
- 审核角色、审批层级和发布权限。
- COS 桶、域名、费用、生命周期和私有资源策略。
- 内容 API 形态、缓存层和最终渲染策略。

这些事项必须在后续专项中单独评估和授权，本契约不构成创建后台、数据库或云资源的许可。
