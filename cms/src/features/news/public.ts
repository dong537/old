import { GetObjectCommand } from '@aws-sdk/client-s3'
import { getPayload, type Payload, type Where } from 'payload'
import config from '@payload-config'
import { getStorageClient, storageBucket, storageKey } from '../uploads/storage'
import { isContentId, projectArticle, projectSummary, type Category } from './projection'

// This is the only anonymous news read boundary. The CMS API itself stays private.
// Elevated reads below always fix draft=false, publication filters, and a field whitelist.
if (!process.env.PUBLIC_SITE_URL) throw new Error('缺少环境变量 PUBLIC_SITE_URL')
export const publicOrigin = new URL(process.env.PUBLIC_SITE_URL).origin
const summarySelect = { title: true, slug: true, summary: true, category: true, contentKind: true, publishedAt: true, updatedAt: true, cover: true } as const
const published: Where = { _status: { equals: 'published' } }

export async function listNews({ page = 1, category }: { page?: number; category?: Category } = {}) {
  const payload = await getPayload({ config })
  const where = category ? { and: [published, { category: { equals: category } }] } : published
  if (page > 10) {
    const { totalDocs } = await payload.count({ collection: 'news', overrideAccess: true, where })
    const totalPages = Math.ceil(totalDocs / 12)
    if (page > totalPages) return { docs: [], page, totalPages, totalDocs }
  }
  const result = await payload.find({
    collection: 'news', overrideAccess: true, draft: false, depth: 0,
    where,
    select: summarySelect, sort: ['-publishedAt', '-id'], page, limit: 12,
  })
  return { docs: result.docs.map(projectSummary), page: result.page || 1, totalPages: result.totalPages, totalDocs: result.totalDocs }
}

export async function getNews(slug: string) {
  const payload = await getPayload({ config })
  const result = await payload.find({
    collection: 'news', overrideAccess: true, draft: false, depth: 0, limit: 1,
    where: { and: [published, { slug: { equals: slug } }] },
    select: { ...summarySelect, body: true, sources: true, region: true, tags: true },
  })
  return result.docs[0] ? projectArticle(result.docs[0]) : null
}

export async function sitemapEntries() {
  const payload = await getPayload({ config })
  const entries: { slug: string; updatedAt: string }[] = []
  let page = 1
  let hasNextPage = true
  while (hasNextPage) {
    const result = await payload.find({
      collection: 'news', overrideAccess: true, draft: false, depth: 0, where: published,
      select: { slug: true, updatedAt: true }, sort: 'id', page, limit: 500,
    })
    entries.push(...result.docs.map(doc => ({ slug: String(doc.slug), updatedAt: String(doc.updatedAt) })))
    hasNextPage = result.hasNextPage
    page++
  }
  return entries
}

export async function getPublishedImage(id: string) {
  if (!isContentId(id)) return null
  const payload = await getPayload({ config })
  const articles = await payload.find({
    collection: 'news', overrideAccess: true, draft: false, depth: 0, limit: 1,
    select: { slug: true }, where: { and: [published, { publicImages: { in: [id] } }] },
  })
  if (!articles.docs.length) return null
  return getStoredImage(payload, id)
}

// Internal storage reader. Callers must authorize the publication or staff identity first.
export async function getStoredImage(payload: Payload, id: string) {
  const images = await payload.find({
    collection: 'media', overrideAccess: true, depth: 0, limit: 1,
    where: { id: { equals: id } }, select: { filename: true, mimeType: true, filesize: true },
  })
  const file = images.docs[0]
  if (!file) return null
  if (typeof file.filename !== 'string' || typeof file.mimeType !== 'string') throw new Error('图片的文件信息缺失')
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.mimeType)) throw new Error('已发布图片类型无效')
  const object = await getStorageClient().send(new GetObjectCommand({ Bucket: storageBucket(), Key: storageKey('media', file.filename) }))
  if (!object.Body) throw new Error('图片存储返回了空响应')
  return { body: object.Body.transformToWebStream(), mimeType: file.mimeType, size: object.ContentLength }
}
