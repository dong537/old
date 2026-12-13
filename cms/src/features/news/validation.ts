import { categories, projectBody, publicURL, relationId, type PublicNode } from './projection'

const nonempty = (value: unknown): boolean => typeof value === 'string' && value.trim().length > 0
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('字段格式无效')
  return value as Record<string, unknown>
}
const contentKinds = ['knowledge', 'news', 'product'] as const
const sourceDateKinds = ['published', 'effective', 'observed', 'unknown'] as const
const verificationStatuses = ['needs_review', 'verified', 'rejected'] as const

function validDate(value: unknown): boolean {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}(?:T.*)?$/.test(value)) return false
  const parsed = new Date(value)
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value.slice(0, 10)
}
function meaningful(node: PublicNode): boolean {
  return (node.type === 'text' && nonempty(node.text)) || node.type === 'image' || Boolean(node.children?.some(meaningful))
}

export function assertNewsContent(data: Record<string, unknown>, previous?: Record<string, unknown>, publishing = false): void {
  const doc = { ...previous, ...data }
  if (previous?.slug && data.slug !== undefined && data.slug !== previous.slug) throw new Error('slug 保存后不可修改')
  if (typeof doc.slug === 'string' && ['admin', 'api', 'preview', 'media', '_next'].includes(doc.slug)) throw new Error('slug 不能使用系统保留路由名称')
  if (doc.slug !== undefined && doc.slug !== null && doc.slug !== '' && (typeof doc.slug !== 'string' || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(doc.slug) || doc.slug.length > 120)) throw new Error('slug 仅允许小写字母、数字和中间连字符，最长 120 字符')
  for (const [key, label, max] of [['title', '标题', 160], ['summary', '摘要', 500], ['region', '地区', 100]] as const) {
    if (doc[key] != null && (typeof doc[key] !== 'string' || doc[key].length > max)) throw new Error(`${label}格式无效或超过 ${max} 字符`)
  }
  if (doc.category != null && !Object.hasOwn(categories, String(doc.category))) throw new Error('分类无效')
  if (doc.contentKind != null && !contentKinds.includes(String(doc.contentKind) as typeof contentKinds[number])) throw new Error('内容用途无效')
  if (doc.references != null && (!Array.isArray(doc.references) || doc.references.length > 5)) throw new Error('参考文件最多 5 份')
  if (doc.publishedAt != null && !validDate(doc.publishedAt)) throw new Error('发布时间必须是有效日期')
  let hasBody = false
  if (doc.body != null) hasBody = meaningful(projectBody(doc.body))
  if (doc.sources != null) {
    if (!Array.isArray(doc.sources) || doc.sources.length > 20) throw new Error('来源最多 20 项')
    for (const raw of doc.sources) {
      const source = object(raw)
      if (source.name != null && (typeof source.name !== 'string' || source.name.length > 200)) throw new Error('来源名称格式无效或超过 200 字符')
      if (publishing && !nonempty(source.name)) throw new Error('来源名称必填')
      if ((publishing || source.type != null && source.type !== '') && !['original', 'official', 'reference'].includes(String(source.type))) throw new Error('来源类型无效')
      if ((publishing || source.dateKind != null && source.dateKind !== '') && !['published', 'effective', 'observed', 'unknown'].includes(String(source.dateKind))) throw new Error('来源日期语义无效')
      if (source.url) { try { publicURL(source.url) } catch { throw new Error('来源链接必须使用 HTTP 或 HTTPS') } }
      if (source.dateKind === 'unknown') {
        if (source.date) throw new Error('未知日期不能同时填写日期')
      } else if ((publishing || source.date != null && source.date !== '') && !validDate(source.date)) throw new Error('来源日期必填且必须为有效日期')
    }
  }
  if (publishing) {
    if (!nonempty(doc.title) || !nonempty(doc.slug) || !nonempty(doc.summary) || !doc.category || !contentKinds.includes(String(doc.contentKind) as typeof contentKinds[number]) || !Array.isArray(doc.sources) || doc.sources.length === 0) throw new Error('发布必填：标题、slug、摘要、内容用途、分类和至少一项来源')
    if (!hasBody) throw new Error('发布必须填写正文')
  }
}

export function assertInstitutionKnowledge(data: Record<string, unknown>, previous?: Record<string, unknown>): void {
  const doc = { ...previous, ...data }
  for (const [key, label, max] of [
    ['knowledgeKey', '知识标识', 160], ['institutionName', '机构名称', 200], ['factKey', '事实字段', 100],
    ['factValue', '事实内容', 2000], ['sourceName', '来源名称', 200], ['sourcePage', '来源定位', 200],
  ] as const) {
    if (doc[key] != null && (typeof doc[key] !== 'string' || doc[key].length > max)) throw new Error(`${label}格式无效或超过 ${max} 字符`)
  }
  if (!nonempty(doc.knowledgeKey) || !nonempty(doc.institutionName) || !nonempty(doc.factKey) || !nonempty(doc.factValue) || !nonempty(doc.sourceName)) {
    throw new Error('知识记录必填：知识标识、机构名称、事实字段、事实内容和来源名称')
  }
  if (doc.institutionId != null && doc.institutionId !== '' && (typeof doc.institutionId !== 'string' || !/^[a-f\d]{32}$/.test(doc.institutionId))) {
    throw new Error('机构 ID 必须是 32 位小写十六进制标识')
  }
  if (!sourceDateKinds.includes(String(doc.sourceDateKind) as typeof sourceDateKinds[number])) throw new Error('来源日期语义无效')
  if (doc.sourceDateKind === 'unknown') {
    if (doc.sourceDate) throw new Error('未知日期不能同时填写日期')
  } else if (!validDate(doc.sourceDate)) throw new Error('来源日期必填且必须为有效日期')
  if (doc.sourceUrl) { try { publicURL(doc.sourceUrl) } catch { throw new Error('来源链接必须使用 HTTP 或 HTTPS') } }
  if (!relationId(doc.reference)) throw new Error('知识记录必须关联私有参考原件')
  if (!verificationStatuses.includes(String(doc.verificationStatus) as typeof verificationStatuses[number])) throw new Error('核验状态无效')
}

export function assertRelatedKnowledgeReady(records: Array<Record<string, unknown>>): void {
  for (const record of records) {
    if (record.verificationStatus !== 'verified') throw new Error('关联知识事实尚未核验，不能发布')
    if (!relationId(record.reference)) throw new Error('关联知识事实缺少私有来源原件，不能发布')
  }
}

export function assertNewsWrite(role: unknown, args: Record<string, unknown>): void {
  if (!['owner', 'publisher', 'editor'].includes(String(role))) throw new Error('请先登录管理端')
  const data = args.data && typeof args.data === 'object' ? args.data as Record<string, unknown> : {}
  if (args.draft === true && (data._status === 'published' || args.publishAllLocales || args.publishSpecificLocale)) throw new Error('保存草稿不能同时请求发布')
  if (role !== 'editor') return
  if (args.unpublishAllLocales) throw new Error('编辑者不能撤回已发布资讯')
  if (data._status === 'published' || args.publishAllLocales || args.publishSpecificLocale) throw new Error('编辑者没有发布权限')
  if (args.draft !== true) throw new Error('编辑者只能显式保存草稿')
}

export function assertInitialNewsSeedCreate(operation: string, overrideAccess: boolean, args: Record<string, unknown>): void {
  const data = args.data && typeof args.data === 'object' ? args.data as Record<string, unknown> : {}
  if (operation !== 'create' || !overrideAccess || args.draft !== true || data._status === 'published' || !nonempty(data.seedKey)) {
    throw new Error('初始内容导入仅允许使用受限上下文创建带种子标识的草稿')
  }
}
