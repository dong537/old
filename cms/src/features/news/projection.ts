export const categories = { service: '养老服务', policy: '政策解读', care: '照护知识', site: '站点动态' } as const
export type Category = keyof typeof categories
export const contentKinds = { knowledge: '养老知识', news: '政策资讯', product: '机构产品' } as const
export type ContentKind = keyof typeof contentKinds
export const MAX_DIRECTORY_PAGE = 1000
export type PublicNode = { type: string; children?: PublicNode[]; text?: string; format?: number; tag?: string; url?: string; id?: string; alt?: string; start?: number }
export type PublicSource = { name: string; type: string; url?: string; dateKind: string; date?: string }
export type NewsSummary = { id: string; slug: string; title: string; summary: string; category: Category; contentKind: ContentKind; publishedAt: string; updatedAt: string; coverId?: string }
export type NewsArticle = NewsSummary & { body: PublicNode; sources: PublicSource[]; region?: string; tags: string[] }
export function isContentId(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('资讯字段格式无效')
  return value as Record<string, unknown>
}
function text(value: unknown): string { return typeof value === 'string' ? value : '' }
export function relationId(value: unknown): string | undefined {
  const id = value && typeof value === 'object' ? (value as Record<string, unknown>).id : value
  return typeof id === 'number' || typeof id === 'string' ? String(id) : undefined
}
export function publicURL(value: unknown): string {
  const url = new URL(text(value))
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) throw new Error('链接必须使用 HTTP 或 HTTPS')
  return url.href
}
export function parseDirectoryQuery(params: { page?: string | string[]; category?: string | string[] }): { page: number; category?: Category } {
  const rawPage = params.page ?? '1'
  if (typeof rawPage !== 'string' || !/^[1-9]\d*$/.test(rawPage) || !Number.isSafeInteger(Number(rawPage)) || Number(rawPage) > MAX_DIRECTORY_PAGE) throw new Error('页码无效，请从资讯首页重新选择')
  const category = params.category || undefined
  if (category && (typeof category !== 'string' || !Object.hasOwn(categories, category))) throw new Error('分类无效，请重新选择')
  return { page: Number(rawPage), category: category as Category | undefined }
}
export function projectBody(value: unknown): PublicNode {
  let count = 0
  const walk = (raw: unknown, depth = 0): PublicNode => {
    if (++count > 10000 || depth > 40) throw new Error('正文过长或嵌套过深')
    const node = record(raw)
    const type = text(node.type)
    if (type === 'text') return { type, text: text(node.text), format: typeof node.format === 'number' ? node.format : 0 }
    if (type === 'linebreak' || type === 'horizontalrule') return { type }
    if (type === 'upload') {
      const id = relationId(node.value)
      if (node.relationTo !== 'media' || !id) throw new Error('正文图片引用无效')
      const fields = node.fields && typeof node.fields === 'object' ? node.fields as Record<string, unknown> : {}
      return { type: 'image', id, alt: text(fields.alt) }
    }
    if (!['root', 'paragraph', 'heading', 'quote', 'list', 'listitem', 'link', 'autolink'].includes(type)) throw new Error(`不支持的正文节点：${type}`)
    const result: PublicNode = { type, children: Array.isArray(node.children) ? node.children.map(child => walk(child, depth + 1)) : [] }
    if (type === 'heading') result.tag = ['h2', 'h3', 'h4', 'h5', 'h6'].includes(text(node.tag)) ? text(node.tag) : 'h2'
    if (type === 'list') { result.tag = node.listType === 'number' || node.tag === 'ol' ? 'ol' : 'ul'; result.start = typeof node.start === 'number' ? node.start : 1 }
    if (type === 'link' || type === 'autolink') {
      const fields = node.fields && typeof node.fields === 'object' ? node.fields as Record<string, unknown> : node
      try { result.url = publicURL(fields.url) } catch { throw new Error('正文链接必须使用 HTTP 或 HTTPS') }
    }
    return result
  }
  return walk(record(value).root)
}
export function projectSummary(raw: unknown): NewsSummary {
  const doc = record(raw)
  if (!text(doc.publishedAt)) throw new Error('已发布资讯的分类或日期无效')
  return { ...summaryFields(doc), publishedAt: text(doc.publishedAt) }
}
function summaryFields(doc: Record<string, unknown>): Omit<NewsSummary, 'publishedAt'> {
  if (!Object.hasOwn(categories, text(doc.category))) throw new Error('资讯分类无效')
  const contentKind = doc.contentKind === undefined ? 'news' : text(doc.contentKind)
  if (!Object.hasOwn(contentKinds, contentKind)) throw new Error('内容用途无效')
  return { id: String(doc.id), slug: text(doc.slug), title: text(doc.title), summary: text(doc.summary), category: doc.category as Category,
    contentKind: contentKind as ContentKind, updatedAt: text(doc.updatedAt), coverId: relationId(doc.cover) }
}
export function projectArticle(raw: unknown): NewsArticle {
  const doc = record(raw)
  return { ...projectSummary(doc), ...articleFields(doc) }
}
export function projectPreviewArticle(raw: unknown): Omit<NewsArticle, 'publishedAt'> & { publishedAt?: string } {
  const doc = record(raw)
  return { ...summaryFields(doc), publishedAt: text(doc.publishedAt) || undefined, ...articleFields(doc) }
}
function articleFields(doc: Record<string, unknown>): Pick<NewsArticle, 'body' | 'region' | 'tags' | 'sources'> {
  return { body: projectBody(doc.body), region: text(doc.region) || undefined,
    tags: Array.isArray(doc.tags) ? doc.tags.map(tag => text(record(tag).tag)).filter(Boolean) : [],
    sources: Array.isArray(doc.sources) ? doc.sources.map(rawSource => {
      const source = record(rawSource)
      return { name: text(source.name), type: text(source.type), dateKind: text(source.dateKind), date: text(source.date) || undefined, url: source.url ? publicURL(source.url) : undefined }
    }) : [],
  }
}
export function publishedImageIds(raw: unknown): string[] {
  const doc = record(raw)
  const ids = new Set<string>()
  const cover = relationId(doc.cover)
  if (cover) ids.add(cover)
  const walk = (node: PublicNode) => { if (node.type === 'image' && node.id) ids.add(node.id); node.children?.forEach(walk) }
  walk(projectBody(doc.body))
  return [...ids]
}
