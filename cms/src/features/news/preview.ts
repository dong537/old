import { getPayload } from 'payload'
import config from '@payload-config'
import { getStoredImage } from './public'
import { isContentId, projectPreviewArticle } from './projection'

export async function previewArticle(id: string, headers: Headers) {
  if (!isContentId(id)) return null
  const payload = await getPayload({ config })
  const { user } = await payload.auth({ headers })
  if (!user || !['owner', 'publisher', 'editor'].includes(user.role)) return null
  const result = await payload.find({ collection: 'news', user, overrideAccess: false, draft: true, depth: 0,
    where: { id: { equals: id } }, limit: 1 })
  const doc = result.docs[0]
  if (!doc) return null
  return projectPreviewArticle(doc)
}

export async function previewImage(id: string, headers: Headers) {
  if (!isContentId(id)) return null
  const payload = await getPayload({ config })
  const { user } = await payload.auth({ headers })
  if (!user || !['owner', 'publisher', 'editor'].includes(user.role)) return null
  return getStoredImage(payload, id)
}
