import { isDeepStrictEqual } from 'node:util'
import { APIError, type CollectionConfig } from 'payload'
import { relationId } from '../features/news/projection'
import { assertInstitutionKnowledge } from '../features/news/validation'
import { canPublish, staff } from './access'

const factFields = ['institutionName', 'institutionId', 'factKey', 'factValue', 'sourceName', 'sourceUrl', 'sourcePage', 'sourceDateKind', 'sourceDate'] as const

export const InstitutionKnowledge: CollectionConfig = {
  slug: 'institution-knowledge',
  labels: { singular: '机构知识事实', plural: '机构知识库' },
  admin: {
    useAsTitle: 'factKey',
    defaultColumns: ['institutionName', 'factKey', 'verificationStatus', 'sourceName', 'updatedAt'],
    description: '每条记录只保存一项可追溯事实。核验通过后，关联文章才可发布。',
  },
  access: { create: staff, read: staff, update: staff, delete: () => false },
  lockDocuments: { duration: 300 },
  indexes: [{ fields: ['institutionId', 'verificationStatus'] }],
  hooks: {
    beforeOperation: [async ({ args, operation, req }) => {
      if (operation !== 'update' || !('data' in args) || args.data?.knowledgeKey === undefined) return
      const id = 'id' in args && (typeof args.id === 'string' || typeof args.id === 'number') ? args.id : undefined
      if (id === undefined) throw new APIError('知识标识保存后不可修改', 400)
      const current = await req.payload.findByID({ collection: 'institution-knowledge', id, depth: 0, overrideAccess: true, req })
      if (args.data.knowledgeKey !== current.knowledgeKey) throw new APIError('知识标识保存后不可修改', 400)
    }],
    beforeChange: [({ data, originalDoc }) => {
      const changedFact = factFields.some(key => data[key] !== undefined && !isDeepStrictEqual(data[key], originalDoc?.[key]))
      const changedReference = data.reference !== undefined && relationId(data.reference) !== relationId(originalDoc?.reference)
      if (changedFact || changedReference) data.verificationStatus = 'needs_review'
      try { assertInstitutionKnowledge(data, originalDoc) } catch (error) {
        throw new APIError((error as Error).message, 400)
      }
      return data
    }],
  },
  fields: [
    { name: 'knowledgeKey', type: 'text', label: '知识标识', required: true, unique: true, index: true, maxLength: 160,
      admin: { description: '用于初始内容导入去重，保存后不要复用。' } },
    { name: 'institutionName', type: 'text', label: '机构名称', required: true, maxLength: 200 },
    { name: 'institutionId', type: 'text', label: '机构稳定 ID', maxLength: 32,
      validate: (value: unknown) => value == null || value === '' || typeof value === 'string' && /^[a-f\d]{32}$/.test(value) || '机构 ID 必须是 32 位小写十六进制标识' },
    { name: 'factKey', type: 'text', label: '事实字段', required: true, maxLength: 100 },
    { name: 'factValue', type: 'textarea', label: '事实内容', required: true, maxLength: 2000 },
    { name: 'sourceName', type: 'text', label: '来源名称', required: true, maxLength: 200 },
    { name: 'sourceUrl', type: 'text', label: '来源链接', maxLength: 2000 },
    { name: 'sourcePage', type: 'text', label: '来源页码或定位', maxLength: 200 },
    { name: 'sourceDateKind', type: 'select', label: '来源日期含义', required: true, defaultValue: 'unknown', options: [
      { label: '发布日期', value: 'published' }, { label: '生效日期', value: 'effective' },
      { label: '资料核对日期', value: 'observed' }, { label: '日期未知', value: 'unknown' },
    ] },
    { name: 'sourceDate', type: 'date', label: '来源日期', admin: {
      condition: (_, siblingData) => siblingData.sourceDateKind !== 'unknown',
      date: { pickerAppearance: 'dayOnly', displayFormat: 'yyyy-MM-dd' },
    } },
    { name: 'verificationStatus', type: 'select', label: '核验状态', required: true, defaultValue: 'needs_review',
      access: { create: ({ req }) => canPublish(req), update: ({ req }) => canPublish(req) },
      options: [{ label: '待核验', value: 'needs_review' }, { label: '已核验', value: 'verified' }, { label: '不采用', value: 'rejected' }] },
    { name: 'verificationNote', type: 'textarea', label: '内部核验备注', maxLength: 3000,
      admin: { description: '仅管理端可见，不会进入公开文章。' } },
    { name: 'reference', type: 'relationship', label: '私有来源原件', relationTo: 'references', required: true },
  ],
}
