import { sql, type PostgresAdapter } from '@payloadcms/db-postgres'
import { APIError, type CollectionConfig } from 'payload'
import { isStaff, owner, staffRole } from './access'

export const Users: CollectionConfig = {
  slug: 'users', labels: { singular: '管理账号', plural: '管理账号' },
  disableBulkEdit: true,
  auth: { tokenExpiration: 8 * 60 * 60, maxLoginAttempts: 5, lockTime: 10 * 60 * 1000,
    cookies: { sameSite: 'Lax', secure: process.env.CMS_SERVER_URL?.startsWith('https://') ?? false } },
  admin: { useAsTitle: 'name', defaultColumns: ['name', 'email', 'role'], hidden: ({ user }) => user?.role !== 'owner' },
  access: {
    admin: ({ req }) => isStaff(req), create: owner, delete: () => false,
    read: ({ req }) => staffRole(req) === 'owner' ? true : req.user ? { id: { equals: req.user.id } } : false,
    update: ({ req }) => staffRole(req) === 'owner' ? true : req.user ? { id: { equals: req.user.id } } : false,
  },
  hooks: {
    beforeOperation: [async ({ args, operation, req }) => {
      if (operation !== 'create' && operation !== 'update') return
      // Payload starts the write transaction before this hook. Serialize user
      // writes before loading actor/target, so count and demotion are atomic.
      const transactionID = await req.transactionID
      const sessions = req.payload.db.sessions as PostgresAdapter['sessions'] | undefined
      const transaction = transactionID == null ? undefined : sessions?.[transactionID]?.db
      if (!transaction) throw new APIError('账号修改需要数据库事务，请检查数据库配置', 503)
      await transaction.execute(sql`SELECT pg_advisory_xact_lock(1868849523, 1)`)
      if (req.user) {
        const actor = await req.payload.findByID({ collection: 'users', id: req.user.id, depth: 0, overrideAccess: true, req })
        req.user = { ...actor, collection: 'users' }
      }
      // Payload bulk updates execute document hooks concurrently in one
      // transaction, so they cannot enforce the last-owner invariant by count.
      if (operation === 'update' && !('id' in args && args.id != null)) throw new APIError('请逐个编辑管理账号，不支持批量修改', 400)
      const write = args as unknown as { data?: Record<string, unknown> }
      if (write.data?.role !== undefined && staffRole(req) !== 'owner' && !(operation === 'create' && req.context.bootstrapOwner === true && !req.user)) {
        throw new APIError('仅所有者可以设置管理账号角色', 403)
      }
    }],
    beforeChange: [async ({ data, operation, originalDoc, req }) => {
      if (!req.user) {
        const count = await req.payload.count({ collection: 'users', overrideAccess: true, req })
        if (operation !== 'create' || req.context.bootstrapOwner !== true || count.totalDocs !== 0 || data.role !== 'owner') throw new APIError('禁止公开注册；初始管理员须由部署脚本创建', 403)
      } else if (!isStaff(req)) throw new APIError('没有管理权限', 403)
      else if (operation === 'create' && staffRole(req) !== 'owner') throw new APIError('仅所有者可以创建管理账号', 403)
      if (operation === 'update' && data.role !== undefined && data.role !== originalDoc?.role && staffRole(req) !== 'owner') throw new APIError('不能修改自己的角色', 403)
      if (operation === 'update' && originalDoc?.role === 'owner' && data.role && data.role !== 'owner') {
        const owners = await req.payload.count({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } }, req })
        if (owners.totalDocs < 2) throw new APIError('必须保留至少一名所有者', 400)
      }
      return data
    }],
  },
  fields: [
    { name: 'name', type: 'text', label: '姓名', required: true, maxLength: 80 },
    { name: 'role', type: 'select', label: '角色', required: true, defaultValue: 'editor',
      access: { create: ({ req }) => staffRole(req) === 'owner', update: ({ req }) => staffRole(req) === 'owner' },
      options: [{ label: '所有者', value: 'owner' }, { label: '发布者', value: 'publisher' }, { label: '编辑者', value: 'editor' }] },
  ],
}
