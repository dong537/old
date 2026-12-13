import { isDeepStrictEqual } from 'node:util'
import { APIError, type CollectionConfig } from 'payload'
import { validateUpload } from '../features/uploads/validation'
import { isStaff, staff } from './access'

const fileIdentityFields = ['filename', 'mimeType', 'filesize', 'url', 'prefix', 'sizes', '_objectKey', 'width', 'height'] as const

export function uploadCollection(slug: 'media' | 'references'): CollectionConfig {
  const image = slug === 'media'
  const seedMetadataFields = ['seedKey', 'contentSha256'] as const
  return {
    slug, labels: { singular: image ? '图片' : '参考原件', plural: image ? '图片库' : '参考原件' },
    admin: { useAsTitle: image ? 'alt' : 'title', defaultColumns: image ? ['alt', 'filename', 'updatedAt'] : ['title', 'filename', 'updatedAt'],
      description: image ? '上传 JPEG、PNG、WebP；每张最多 8 MiB。' : 'PDF/DOCX 私有参考原件，每份最多 25 MiB；不会自动转换为文章正文。' },
    access: { create: staff, read: staff, update: staff, delete: () => false },
    upload: { disableLocalStorage: true, filesRequiredOnCreate: true, pasteURL: false, crop: false, focalPoint: false, hideRemoveFile: true,
      mimeTypes: image ? ['image/jpeg', 'image/png', 'image/webp'] : ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'] },
    hooks: { beforeOperation: [async ({ args, operation, overrideAccess, req }) => {
      if (operation !== 'create' && operation !== 'update') return
      const data = 'data' in args ? args.data : undefined
      const initialContentSeed = slug === 'references' && req.context.initialContentSeed === true
      const hasSeedMetadata = !image && data != null && seedMetadataFields.some(key => Object.hasOwn(data, key))
      const documentID = 'id' in args && (typeof args.id === 'string' || typeof args.id === 'number') ? args.id : undefined
      if (hasSeedMetadata && !initialContentSeed && (operation !== 'update' || documentID === undefined)) {
        throw new APIError('种子原件标识只能由受限初始内容导入写入', 403)
      }
      const internalEcho = operation === 'update' && overrideAccess === true && req.context.skipCloudStorage === true
        && !req.file && documentID !== undefined && data?.id === documentID
      if (initialContentSeed && operation !== 'create' && !internalEcho) throw new APIError('初始内容导入只能创建新的私有原件', 403)
      if (initialContentSeed && operation === 'create') {
        if (overrideAccess !== true || !req.file) throw new APIError('初始内容导入必须上传真实私有原件', 403)
        if (!data || typeof data.seedKey !== 'string' || !data.seedKey.trim() || data.seedKey.length > 160
          || typeof data.contentSha256 !== 'string' || !/^[a-f\d]{64}$/.test(data.contentSha256)) {
          throw new APIError('初始原件必须提供有效种子标识和 SHA-256', 400)
        }
      }
      if (!isStaff(req) && !initialContentSeed) throw new APIError('请先登录管理端', 403)
      // Payload's native multipart form includes the collection's fixed S3
      // prefix. Accept that default only while creating a real file.
      const identityFields = fileIdentityFields.filter(key => !(key === 'prefix' && operation === 'create' && req.file && data?.prefix === slug))
      const hasIdentityFields = data && identityFields.some(key => Object.hasOwn(data, key))
      if (hasIdentityFields && !internalEcho) throw new APIError('不能修改文件存储身份', 400)
      if (data && (hasIdentityFields || hasSeedMetadata && operation === 'update')) {
        // The official S3 adapter echoes the saved document through an internal
        // Local API update after uploading. Only accept an unchanged echo.
        const saved = await req.payload.findByID({ collection: slug, id: documentID!, depth: 0, overrideAccess: true, req })
        if (fileIdentityFields.some(key => Object.hasOwn(data, key) && !isDeepStrictEqual(data[key], saved[key as keyof typeof saved]))) {
          throw new APIError('不能修改文件存储身份', 400)
        }
        if (hasSeedMetadata && seedMetadataFields.some(key => Object.hasOwn(data, key) && !isDeepStrictEqual(data[key], saved[key as keyof typeof saved]))) {
          throw new APIError('不能修改已保存的种子原件标识', 400)
        }
      }
      if (operation === 'update' && req.file) throw new APIError('文件不能原位替换，请上传新文件后修改文章引用', 400)
      if (operation === 'create') {
        if (!req.file) throw new APIError('请选择上传文件', 400)
        try { req.file = await validateUpload(slug, req.file) } catch (error) { throw new APIError(error instanceof Error ? error.message : '文件校验失败', 400) }
      }
    }] },
    fields: image
      ? [{ name: 'alt', type: 'text', label: '图片说明', required: true, maxLength: 300 }]
      : [
        { name: 'title', type: 'text', label: '资料名称', required: true, maxLength: 200 },
        { name: 'seedKey', type: 'text', label: '初始原件标识', unique: true, index: true,
          access: { create: ({ req }) => req.context.initialContentSeed === true, update: ({ req }) => req.context.initialContentSeed === true },
          admin: { hidden: true, readOnly: true } },
        { name: 'contentSha256', type: 'text', label: '原件 SHA-256', maxLength: 64,
          access: { create: ({ req }) => req.context.initialContentSeed === true, update: ({ req }) => req.context.initialContentSeed === true },
          admin: { hidden: true, readOnly: true } },
      ],
  }
}
