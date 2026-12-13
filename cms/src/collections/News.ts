import { HeadObjectCommand } from '@aws-sdk/client-s3'
import { APIError, type CollectionConfig, type PayloadRequest } from 'payload'
import { categories, publishedImageIds, relationId } from '../features/news/projection'
import { assertInitialNewsSeedCreate, assertNewsContent, assertNewsWrite, assertRelatedKnowledgeReady } from '../features/news/validation'
import { getStorageClient, storageBucket, storageKey } from '../features/uploads/storage'
import { canPublish, staff, staffRole } from './access'

async function assertStored(req: PayloadRequest, collection: 'media' | 'references', ids: string[]): Promise<void> {
  await Promise.all(ids.map(async id => {
    const file = await req.payload.findByID({ collection, id, depth: 0, overrideAccess: false, req })
    if (typeof file.filename !== 'string') throw new APIError('引用文件缺少存储记录', 400)
    await getStorageClient().send(new HeadObjectCommand({ Bucket: storageBucket(), Key: storageKey(collection, file.filename) }))
  }))
}

export const News: CollectionConfig = {
  slug: 'news', labels: { singular: '资讯', plural: '资讯文章' },
  admin: { useAsTitle: 'title', defaultColumns: ['title', 'contentKind', 'category', '_status', 'publishedAt', 'updatedAt'],
    components: { edit: {
      beforeDocumentControls: ['/components/admin/NewsUnpublishControls#NewsUnpublishControls'],
      UnpublishButton: '/components/admin/NewsUnpublishControls#NoUnpublishMenuItem',
    } },
    preview: doc => doc.id ? `${process.env.CMS_SERVER_URL}/zixun/preview/${doc.id}/` : null },
  access: { create: staff, read: staff, update: staff, readVersions: staff, delete: () => false },
  versions: { drafts: { autosave: { interval: 1500, showSaveDraftButton: true }, validate: false }, maxPerDoc: 100 },
  lockDocuments: { duration: 300 },
  indexes: [{ fields: ['_status', 'publishedAt'] }],
  hooks: {
    beforeOperation: [async ({ args, operation, overrideAccess, req }) => {
      if (!['create', 'update', 'restoreVersion'].includes(operation)) return
      const write = args as unknown as Record<string, unknown>
      const data = write.data && typeof write.data === 'object' ? write.data as Record<string, unknown> : {}
      if (req.context.initialContentSeed === true) {
        try { assertInitialNewsSeedCreate(operation, overrideAccess === true, write) } catch (error) { throw new APIError((error as Error).message, 403) }
      } else {
        if (Object.hasOwn(data, 'seedKey')) {
          const id = 'id' in write && (typeof write.id === 'string' || typeof write.id === 'number') ? write.id : undefined
          if (operation !== 'update' || id === undefined) throw new APIError('种子标识只能由受限初始内容导入写入', 403)
          const saved = await req.payload.findByID({ collection: 'news', id, depth: 0, overrideAccess: true, req })
          if (data.seedKey !== saved.seedKey) throw new APIError('种子标识不能由管理端或 REST 修改', 403)
        }
        try { assertNewsWrite(staffRole(req), write) } catch (error) { throw new APIError((error as Error).message, 403) }
      }
      if (operation === 'restoreVersion' && write.draft !== true) throw new APIError('历史版本必须先恢复为草稿，再确认发布', 400)
      req.context.newsSaveDraft = write.draft === true
      req.context.newsRestoreDraft = operation === 'restoreVersion'
    }],
    beforeChange: [async ({ data, originalDoc, req }) => {
      // Payload may refill a published document's status after field access removes it.
      // The validated explicit draft intent must survive that native merge.
      if (req.context.newsSaveDraft === true || req.context.newsRestoreDraft === true) data._status = 'draft'
      if (staffRole(req) === 'editor' && (req.context.newsSaveDraft !== true || data._status === 'published')) throw new APIError('编辑者只能保存草稿', 403)
      const combined = { ...originalDoc, ...data }
      const publishing = combined._status === 'published'
      try { assertNewsContent(data, originalDoc, publishing) } catch (error) { throw new APIError((error as Error).message, 400) }
      data.publishedAt = originalDoc?.publishedAt ?? (publishing ? new Date().toISOString() : null)
      // This derived index is never accepted from an API caller, including on drafts/restores.
      data.publicImages = combined.body ? publishedImageIds(combined) : [relationId(combined.cover)].filter(Boolean)
      if (publishing) {
        const knowledgeIds = Array.isArray(combined.relatedKnowledge) ? combined.relatedKnowledge.map(relationId).filter((id: string | undefined): id is string => Boolean(id)) : []
        const knowledgeRecords = await Promise.all(knowledgeIds.map((id: string) => req.payload.findByID({
          collection: 'institution-knowledge', id, depth: 0, overrideAccess: true, req,
        })))
        try { assertRelatedKnowledgeReady(knowledgeRecords as unknown as Array<Record<string, unknown>>) } catch (error) {
          throw new APIError((error as Error).message, 400)
        }
        await assertStored(req, 'media', data.publicImages)
        await assertStored(req, 'references', Array.isArray(combined.references) ? combined.references.map(relationId).filter((id: string | undefined): id is string => Boolean(id)) : [])
        await assertStored(req, 'references', knowledgeRecords.map(record => relationId(record.reference)).filter((id: string | undefined): id is string => Boolean(id)))
      }
      return data
    }],
  },
  fields: [
    { name: 'title', type: 'text', label: '标题', required: true, maxLength: 160 },
    { name: 'seedKey', type: 'text', label: '初始内容标识', unique: true, index: true, maxLength: 160,
      access: { create: ({ req }) => req.context.initialContentSeed === true, update: ({ req }) => req.context.initialContentSeed === true },
      admin: { hidden: true, readOnly: true } },
    { name: 'slug', type: 'text', label: '固定网址标识', required: true, unique: true, index: true, maxLength: 120,
      admin: { description: '小写字母、数字与连字符；首次保存后不可修改。' } },
    { name: 'summary', type: 'textarea', label: '摘要', required: true, maxLength: 500 },
    { name: 'body', type: 'richText', label: '正文', required: true },
    { name: 'cover', type: 'upload', label: '封面图片', relationTo: 'media' },
    { name: 'category', type: 'select', label: '分类', required: true, options: Object.entries(categories).map(([value, label]) => ({ label, value })) },
    { name: 'contentKind', type: 'select', label: '内容用途', required: true, defaultValue: 'news', options: [
      { label: '养老知识', value: 'knowledge' }, { label: '政策资讯', value: 'news' }, { label: '机构产品', value: 'product' },
    ] },
    { name: 'region', type: 'text', label: '适用地区', maxLength: 100 },
    { name: 'tags', type: 'array', label: '标签', maxRows: 20, fields: [{ name: 'tag', type: 'text', required: true, maxLength: 40 }] },
    { name: 'sources', type: 'array', label: '来源', required: true, minRows: 1, maxRows: 20, fields: [
      { name: 'name', type: 'text', label: '来源名称', required: true, maxLength: 200 },
      { name: 'type', type: 'select', label: '来源类型', required: true, options: [{ label: '原创整理', value: 'original' }, { label: '官方来源', value: 'official' }, { label: '参考资料', value: 'reference' }] },
      { name: 'url', type: 'text', label: '原文链接' },
      { name: 'dateKind', type: 'select', label: '日期含义', required: true, defaultValue: 'unknown', options: [{ label: '发布日期', value: 'published' }, { label: '生效日期', value: 'effective' }, { label: '查阅日期', value: 'observed' }, { label: '日期未知', value: 'unknown' }] },
      { name: 'date', type: 'date', label: '来源日期', admin: { condition: (_, siblingData) => siblingData.dateKind !== 'unknown', date: { pickerAppearance: 'dayOnly', displayFormat: 'yyyy-MM-dd' } } },
    ] },
    { name: 'references', type: 'relationship', label: '私有参考原件', relationTo: 'references', hasMany: true, maxRows: 5 },
    { name: 'publishedAt', type: 'date', label: '首次发布时间', admin: { readOnly: true, position: 'sidebar' } },
    { name: 'publicImages', type: 'relationship', relationTo: 'media', hasMany: true, index: true, admin: { hidden: true, readOnly: true } },
    { name: 'relatedInstitutionIds', type: 'array', label: '关联机构 ID', fields: [{ name: 'id', type: 'text', required: true }] },
    { name: 'relatedKnowledge', type: 'relationship', label: '关联知识事实', relationTo: 'institution-knowledge', hasMany: true, maxRows: 100 },
    { name: 'relatedServiceIds', type: 'array', label: '关联服务 ID', fields: [{ name: 'id', type: 'text', required: true }] },
    // Payload merges this with its native draft field, including the native options.
    { name: '_status', type: 'select', options: [], access: { create: ({ req }) => canPublish(req), update: ({ req }) => canPublish(req) } },
  ],
}
