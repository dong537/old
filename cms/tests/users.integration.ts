import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { setTimeout } from 'node:timers/promises'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { postgresAdapter } from '@payloadcms/db-postgres'
import { getPayload } from 'payload'
import config from '../src/payload.config'

const source = new URL(process.env.DATABASE_URL || 'postgres://invalid/invalid')
if (process.env.CMS_INTEGRATION_TEST !== '1' || !['127.0.0.1', 'localhost'].includes(source.hostname) || !source.pathname.includes('test')) {
  throw new Error('账号并发集成测试须显式使用本机独立 test 数据库')
}

test('真实 PostgreSQL：最后所有者、过期角色与批量降权保护', async t => {
  const databaseName = `eldercare_cms_owner_test_${randomUUID().replaceAll('-', '')}`
  const control = await getPayload({ config, key: `${databaseName}-control` })
  let isolated: Awaited<ReturnType<typeof getPayload>> | undefined
  let created = false
  try {
    // Only a newly generated database is created/dropped. Existing accounts and
    // content in the configured local test database are never changed.
    await control.db.pool.query(`CREATE DATABASE "${databaseName}"`)
    created = true
    const isolatedURL = new URL(source)
    isolatedURL.pathname = `/${databaseName}`
    const base = await config
    isolated = await getPayload({ key: databaseName, config: Promise.resolve({ ...base,
      db: { ...base.db, ...postgresAdapter({ pool: { connectionString: isolatedURL.toString() }, idType: 'uuid', push: false,
        migrationDir: fileURLToPath(new URL('../src/migrations/', import.meta.url)) }) },
      collections: base.collections.map(collection => collection.slug !== 'users' ? collection : { ...collection,
        hooks: { ...collection.hooks, beforeChange: [...(collection.hooks.beforeChange || []), async args => {
          // Widen the real count/write race without replacing database behavior.
          if (args.operation === 'update' && args.originalDoc?.role === 'owner' && args.data.role === 'editor') await setTimeout(75)
          return args.data
        }] },
      }),
    }) })
    await isolated.db.migrate()
    const payload = isolated
    const password = `Test-${randomUUID()}-9a!`
    const first = await payload.create({ collection: 'users', overrideAccess: true, context: { bootstrapOwner: true },
      data: { name: '并发测试所有者 A', email: 'owner-a@example.test', role: 'owner', password } })
    const firstUser = { ...first, collection: 'users' as const }
    const second = await payload.create({ collection: 'users', overrideAccess: false, user: firstUser,
      data: { name: '并发测试所有者 B', email: 'owner-b@example.test', role: 'owner', password } })
    const secondUser = { ...second, collection: 'users' as const }

    await t.test('存在两名 owner 时也禁止批量修改账号', async () => {
      for (const overrideAccess of [false, true]) {
        await assert.rejects(payload.update({ collection: 'users', overrideAccess, user: firstUser,
          where: { role: { equals: 'owner' } }, data: { role: 'editor' } }), { status: overrideAccess ? 400 : 403 })
      }
      assert.equal((await payload.count({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } } })).totalDocs, 2)
    })

    await t.test('两名 owner 并发互相降权只能成功一次', async () => {
      const outcomes = await Promise.allSettled([
        payload.update({ collection: 'users', id: first.id, overrideAccess: false, user: secondUser, data: { role: 'editor' } }),
        payload.update({ collection: 'users', id: second.id, overrideAccess: false, user: firstUser, data: { role: 'editor' } }),
      ])
      assert.equal(outcomes.filter(result => result.status === 'fulfilled').length, 1)
      const failure = outcomes.find(result => result.status === 'rejected')
      assert.ok(failure && failure.status === 'rejected')
      assert.ok([400, 403].includes(failure.reason.status))
      assert.equal((await payload.count({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } } })).totalDocs, 1)
    })

    const remaining = await payload.find({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } }, limit: 1 })
    const currentOwner = { ...remaining.docs[0]!, collection: 'users' as const }
    const staleOwner = currentOwner.id === first.id ? secondUser : firstUser
    await t.test('已降权账号不能凭过期 user 对象创建或修改角色', async () => {
      await assert.rejects(payload.create({ collection: 'users', overrideAccess: false, user: staleOwner,
        data: { name: '不能创建', email: 'denied@example.test', role: 'owner', password } }), { status: 403 })
      await assert.rejects(payload.update({ collection: 'users', id: staleOwner.id, overrideAccess: false, user: staleOwner,
        data: { role: 'owner' } }), { status: 403 })
    })
    await t.test('最后 owner 的普通降权和批量降权均被拒绝', async () => {
      await assert.rejects(payload.update({ collection: 'users', id: currentOwner.id, overrideAccess: false, user: currentOwner,
        data: { role: 'editor' } }), { status: 400 })
      for (const overrideAccess of [false, true]) {
        await assert.rejects(payload.update({ collection: 'users', overrideAccess, user: currentOwner,
          where: { role: { equals: 'owner' } }, data: { role: 'editor' } }), { status: overrideAccess ? 400 : 403 })
      }
      assert.equal((await payload.count({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } } })).totalDocs, 1)
    })
  } catch (error) {
    t.diagnostic(error instanceof Error ? error.stack! : String(error))
    throw error
  } finally {
    await isolated?.db.pool.end()
    await isolated?.destroy()
    if (created) await control.db.pool.query(`DROP DATABASE "${databaseName}"`)
    await control.db.pool.end()
    await control.destroy()
  }
})
