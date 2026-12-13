import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { randomUUID } from 'node:crypto'
import { DeleteObjectCommand, GetObjectCommand, PutObjectCommand } from '@aws-sdk/client-s3'
import { getPayload, handleEndpoints } from 'payload'
import config from '../src/payload.config'
import { getNews, listNews, getPublishedImage, sitemapEntries } from '../src/features/news/public'
import { getStorageClient, storageBucket, storageKey } from '../src/features/uploads/storage'
import { docx, docxMIME, pdf } from './file-fixtures'

// Tests only target the dedicated local database and real local S3 adapter.
const dbURL = new URL(process.env.DATABASE_URL || 'postgres://invalid/invalid')
if (process.env.CMS_INTEGRATION_TEST !== '1' || !['127.0.0.1', 'localhost'].includes(dbURL.hostname) || !dbURL.pathname.includes('test')) {
  throw new Error('集成测试须显式使用 CMS_INTEGRATION_TEST=1 和本机独立 test 数据库')
}
const payload = await getPayload({ config })
after(async () => { await payload.destroy() })
const suffix = randomUUID().slice(0, 8)
const password = `Test-${randomUUID()}-9a!`
const body = (text: string) => ({ root: { type: 'root', version: 1, direction: 'ltr' as const, format: '' as const, indent: 0,
  children: [{ type: 'paragraph', version: 1, direction: 'ltr' as const, format: '' as const, indent: 0,
    children: [{ type: 'text', version: 1, text, format: 0, detail: 0, mode: 'normal', style: '' }] }] } })

test('真实权限、草稿隔离、上传引用、公开投影与撤回', async t => {
  const owners = await payload.find({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } }, limit: 1 })
  const bootstrapOwner = owners.docs[0] || await payload.create({ collection: 'users', context: { bootstrapOwner: true }, overrideAccess: true,
    data: { name: '集成测试管理员', email: `owner-${suffix}@example.test`, password, role: 'owner' } })
  const bootstrapUser = { ...bootstrapOwner, collection: 'users' as const }
  const owner = await payload.create({ collection: 'users', user: bootstrapUser, overrideAccess: false,
    data: { name: '集成测试所有者', email: `test-owner-${suffix}@example.test`, password, role: 'owner' } })
  const ownerUser = { ...owner, collection: 'users' as const }
  const editor = await payload.create({ collection: 'users', user: ownerUser, overrideAccess: false,
    data: { name: '集成测试编辑', email: `editor-${suffix}@example.test`, password, role: 'editor' } })
  const publisher = await payload.create({ collection: 'users', user: ownerUser, overrideAccess: false,
    data: { name: '集成测试发布者', email: `publisher-${suffix}@example.test`, password, role: 'publisher' } })
  const editorUser = { ...editor, collection: 'users' as const }
  const publisherUser = { ...publisher, collection: 'users' as const }
  const login = await payload.login({ collection: 'users', data: { email: publisher.email, password } })
  const ownerLogin = await payload.login({ collection: 'users', data: { email: owner.email, password } })
  assert.ok(login.token)
  assert.ok(ownerLogin.token)
  const rest = (path: string, body?: BodyInit, contentType?: string, token = login.token) => handleEndpoints({ config,
    request: new Request(`${process.env.CMS_SERVER_URL}/api${path}`, { method: 'POST', body,
      headers: { Authorization: `JWT ${token}`, ...(contentType ? { 'Content-Type': contentType } : {}) } }) })

  await t.test('匿名注册、原始资讯/文件读取和编辑者升权被拒绝', async () => {
    await assert.rejects(payload.create({ collection: 'users', overrideAccess: false,
      data: { name: '拒绝注册', email: `denied-${suffix}@example.test`, password, role: 'owner' } }))
    for (const collection of ['news', 'media', 'references', 'users'] as const) {
      await assert.rejects(payload.find({ collection, overrideAccess: false }))
    }
    await assert.rejects(payload.update({ collection: 'users', id: editor.id, user: editorUser, overrideAccess: false, data: { role: 'owner' } }))
  })

  const slug = `integration-${suffix}`
  const article = await payload.create({ collection: 'news', user: editorUser, overrideAccess: false, draft: true,
    data: { title: '本机集成测试：照护资讯', slug, summary: '仅用于本机测试，不部署为生产内容。', category: 'care',
      body: body('公开正文第一版'), sources: [{ name: '测试原始稿', type: 'original', dateKind: 'unknown' }], _status: 'draft' } })

  await t.test('新草稿不可公开，编辑者不可发布或修改稳定slug', async () => {
    assert.equal(await getNews(slug), null)
    await assert.rejects(payload.update({ collection: 'news', id: article.id, user: editorUser, overrideAccess: false,
      data: { _status: 'published' } }))
    await assert.rejects(payload.update({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false,
      data: { slug: `${slug}-changed` } }))
    await assert.rejects(payload.update({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false,
      draft: true, data: { _status: 'published' } }))
  })

  const references: string[] = []
  await t.test('owner 的原生 multipart 后台表单携带默认目录时仍可上传原件', async () => {
    const form = new FormData()
    form.set('_payload', JSON.stringify({ title: '后台表单 PDF', prefix: 'references' }))
    form.set('file', new File([pdf], 'admin-form.pdf', { type: 'application/pdf' }))
    const response = await rest('/references', form, undefined, ownerLogin.token)
    const result = await response.json()
    assert.equal(response.status, 201, JSON.stringify(result))
    references.push(result.doc.id)
    assert.equal(result.doc.prefix, 'references')
    const stored = await getStorageClient().send(new GetObjectCommand({ Bucket: storageBucket(), Key: storageKey('references', result.doc.filename) }))
    assert.deepEqual(Buffer.from(await stored.Body!.transformToByteArray()), pdf)
    const unchanged = await payload.update({ collection: 'references', id: result.doc.id, user: ownerUser, overrideAccess: false,
      data: { filename: 'forged.pdf' } })
    assert.equal(unchanged.filename, result.doc.filename)
  })
  await t.test('owner 仍不能通过 multipart 伪造文件身份或更换存储目录', async () => {
    for (const data of [{ title: '伪造类型', prefix: 'references', mimeType: 'text/html' }, { title: '错误目录', prefix: 'media' }]) {
      const form = new FormData()
      form.set('_payload', JSON.stringify(data))
      form.set('file', new File([pdf], 'forged.pdf', { type: 'application/pdf' }))
      const response = await rest('/references', form, undefined, ownerLogin.token)
      assert.equal(response.status, 400, await response.text())
    }
  })
  await t.test('PDF与DOCX通过真实存储adapter且原件不进入公开媒体边界', async () => {
    for (const [name, mimetype, bytes] of [['test.pdf', 'application/pdf', pdf], ['test.docx', docxMIME, docx()]] as const) {
      const file = await payload.create({ collection: 'references', user: editorUser, overrideAccess: false,
        data: { title: `本机测试资料${name}` }, file: { data: bytes, name, mimetype, size: bytes.length } })
      references.push(file.id)
      const stored = await getStorageClient().send(new GetObjectCommand({ Bucket: storageBucket(), Key: storageKey('references', file.filename!) }))
      assert.deepEqual(Buffer.from(await stored.Body!.transformToByteArray()), bytes)
      assert.equal(await getPublishedImage(file.id), null)
    }
  })

  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+yF9sAAAAASUVORK5CYII=', 'base64')
  const media = await payload.create({ collection: 'media', user: editorUser, overrideAccess: false,
    data: { alt: '本机测试图片' }, file: { data: png, name: 'test.png', mimetype: 'image/png', size: png.length } })
  await t.test('未发布的图片不可匿名读取，文件禁止原地替换和删除', async () => {
    assert.equal(await getPublishedImage(String(media.id)), null)
    await assert.rejects(payload.delete({ collection: 'media', id: media.id, user: ownerUser, overrideAccess: false }))
    await assert.rejects(payload.update({ collection: 'media', id: media.id, user: editorUser, overrideAccess: false,
      data: {}, file: { data: png, name: 'replace.png', mimetype: 'image/png', size: png.length } }))
    const ignored = await payload.update({ collection: 'media', id: media.id, user: editorUser, overrideAccess: false,
      context: { skipCloudStorage: true }, data: { filename: 'forged.png' } })
    assert.equal(ignored.filename, media.filename)
    await assert.rejects(payload.update({ collection: 'media', id: media.id, user: editorUser, overrideAccess: false,
      context: { skipCloudStorage: true }, data: { mimeType: 'text/html' } }))
  })

  await payload.update({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false,
    data: { cover: media.id, references, _status: 'published' } })
  await t.test('发布内容进入DTO/目录/sitemap，引用图片读取真实私有对象', async () => {
    const published = await getNews(slug)
    assert.equal(published?.title, '本机集成测试：照护资讯')
    assert.ok(published?.publishedAt)
    assert.equal('references' in published!, false)
    assert.equal('publicImages' in published!, false)
    const paginationDocs = []
    try {
      for (let index = 0; index < 132; index++) {
        paginationDocs.push(await payload.create({ collection: 'news', user: publisherUser, overrideAccess: false, draft: false,
          data: { title: `分页验证 ${suffix} ${index}`, slug: `pagination-${suffix}-${index}`, summary: '仅用于本机集成测试的真实已发布内容。',
            category: 'care', contentKind: 'news', body: body('用于验证公开分页边界。'),
            sources: [{ name: '集成分页测试', type: 'original', dateKind: 'unknown' }], _status: 'published' } }))
      }
      const expected = await payload.count({ collection: 'news', overrideAccess: true,
        where: { and: [{ _status: { equals: 'published' } }, { category: { equals: 'care' } }] } })
      const page11 = await listNews({ page: 11, category: 'care' })
      assert.equal(page11.page, 11)
      assert.equal(page11.totalDocs, expected.totalDocs)
      assert.equal(page11.totalPages, Math.ceil(expected.totalDocs / 12))
      assert.equal(page11.docs.length, Math.min(12, Math.max(0, expected.totalDocs - 120)))
      const beyondPage = Math.max(11, Math.ceil(expected.totalDocs / 12) + 1)
      const beyond = await listNews({ page: beyondPage, category: 'care' })
      assert.equal(beyond.page, beyondPage)
      assert.equal(beyond.totalDocs, expected.totalDocs)
      assert.equal(beyond.totalPages, Math.ceil(expected.totalDocs / 12))
      assert.deepEqual(beyond.docs, [])
    } finally {
      await Promise.all(paginationDocs.map(({ id }) => payload.delete({ collection: 'news', id, overrideAccess: true })))
    }
    assert.ok((await listNews({ category: 'care' })).docs.some(doc => doc.slug === slug))
    assert.ok((await sitemapEntries()).some(doc => doc.slug === slug))
    const image = await getPublishedImage(String(media.id))
    assert.equal(image?.mimeType, 'image/png')
    assert.deepEqual(Buffer.from(await new Response(image!.body).arrayBuffer()), png)
  })

  await payload.update({ collection: 'news', id: article.id, user: editorUser, overrideAccess: false, draft: true,
    data: { title: '尚未公开的新草稿', body: body('只有后台可见的第二版'), cover: null, _status: 'draft' } })
  await t.test('已发布文章保存新草稿后，旧公开版与图片授权保持', async () => {
    const published = await getNews(slug)
    assert.equal(published?.title, '本机集成测试：照护资讯')
    assert.ok(JSON.stringify(published).includes('公开正文第一版'))
    assert.ok(!JSON.stringify(published).includes('只有后台可见的第二版'))
    assert.ok(await getPublishedImage(String(media.id)))
    const drafts = await payload.find({ collection: 'news', user: editorUser, overrideAccess: false, draft: true, where: { id: { equals: article.id } } })
    assert.equal(drafts.docs[0]?.title, '尚未公开的新草稿')
  })

  await t.test('原生历史版本只可恢复草稿，公开版本保持不变', async () => {
    const versions = await payload.findVersions({ collection: 'news', user: publisherUser, overrideAccess: false,
      where: { parent: { equals: article.id } }, sort: '-updatedAt', limit: 20 })
    const original = versions.docs.find(doc => doc.version.title === '本机集成测试：照护资讯' && doc.version._status === 'published')
    assert.ok(original)
    const withoutDraft = await rest(`/news/versions/${original.id}`)
    assert.equal(withoutDraft.status, 400)
    const restored = await rest(`/news/versions/${original.id}?draft=true`)
    const result = await restored.json()
    assert.equal(restored.status, 200, JSON.stringify(result))
    const draft = await payload.findByID({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false, draft: true })
    assert.equal(draft.title, '本机集成测试：照护资讯')
    assert.equal(draft._status, 'draft')
    assert.equal((await getNews(slug))?.title, '本机集成测试：照护资讯')
  })

  await t.test('存储对象缺失时发布失败，保留已公开版本', async () => {
    const key = storageKey('media', media.filename!)
    await getStorageClient().send(new DeleteObjectCommand({ Bucket: storageBucket(), Key: key }))
    try {
      await assert.rejects(payload.update({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false,
        data: { title: '不应发布的缺失文件版本', _status: 'published' } }))
      assert.equal((await getNews(slug))?.title, '本机集成测试：照护资讯')
    } finally {
      await getStorageClient().send(new PutObjectCommand({ Bucket: storageBucket(), Key: key, Body: png, ContentType: 'image/png' }))
    }
  })

  await payload.update({ collection: 'news', id: article.id, user: publisherUser, overrideAccess: false, data: { _status: 'draft' } })
  await t.test('撤回后下一次读取立即从详情、目录、sitemap和图片授权移除', async () => {
    assert.equal(await getNews(slug), null)
    assert.equal(await getPublishedImage(String(media.id)), null)
    assert.ok(!(await listNews()).docs.some(doc => doc.slug === slug))
    assert.ok(!(await sitemapEntries()).some(doc => doc.slug === slug))
  })
})
