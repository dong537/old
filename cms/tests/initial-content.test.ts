import assert from 'node:assert/strict'
import test from 'node:test'
import { cloudStoragePlugin } from '@payloadcms/plugin-cloud-storage'
import { createLocalReq, type Payload, type RequestContext } from 'payload'
import {
  initialArticles,
  initialInstitutionFacts,
  initialReferences,
  validateInitialContent,
} from '../src/features/news/initial-content.js'
import {
  assertLocalTestTarget,
  formatDryRunSummary,
  importInitialContent,
  parseArguments,
} from '../scripts/seed-initial-content.js'

test('初始内容清单包含三类草稿及可追溯的燕园知识事实', () => {
  assert.doesNotThrow(validateInitialContent)
  assert.equal(initialReferences.length, 3)
  assert.equal(initialArticles.length, 3)
  assert.deepEqual(new Set(initialArticles.map(article => article.contentKind)), new Set(['knowledge', 'news', 'product']))
  const careArticle = initialArticles.find(article => article.contentKind === 'knowledge')
  const policyArticle = initialArticles.find(article => article.contentKind === 'news')
  const productArticle = initialArticles.find(article => article.contentKind === 'product')
  assert.equal(careArticle?.sources[0].dateKind, 'unknown')
  assert.equal(careArticle?.sources[0].date, undefined)
  assert.ok([policyArticle, productArticle].every(article =>
    article?.sources[0].dateKind === 'observed' && article.sources[0].date === '2026-12-10'))
  assert.equal(initialInstitutionFacts.length, 6)
  assert.ok(initialInstitutionFacts.every(fact => fact.institutionId === '' && fact.verificationStatus === 'needs_review'))
  assert.ok(initialInstitutionFacts.every(fact =>
    fact.sourceDateKind === 'observed' && fact.sourceDate === '2026-12-10'))
  assert.deepEqual(
    initialArticles.find(article => article.contentKind === 'product')?.relatedKnowledgeKeys,
    initialInstitutionFacts.map(fact => fact.knowledgeKey),
  )
})

test('命令行默认 dry-run，写入需要本机测试目标', () => {
  assert.deepEqual(parseArguments(['--pdf-dir', 'C:/资料']), {
    apply: false,
    help: false,
    pdfDirectory: 'C:/资料',
  })
  assert.equal(parseArguments(['--apply', '--target=local-test', '--pdf-dir=C:/资料']).apply, true)
  assert.throws(() => parseArguments(['--apply', '--pdf-dir=C:/资料']), /local-test/)
  assert.throws(() => parseArguments(['--target=local-test', '--pdf-dir=C:/资料']), /仅能与 --apply/)
})

test('apply 目标只接受名称含 test 的 loopback PostgreSQL 和 S3', () => {
  const original = {
    database: process.env.DATABASE_URL,
    endpoint: process.env.S3_ENDPOINT,
    nodeEnv: process.env.NODE_ENV,
  }
  try {
    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@127.0.0.1:5432/eldercare_cms_test')
    Reflect.set(process.env, 'S3_ENDPOINT', 'http://localhost:9000')
    Reflect.set(process.env, 'NODE_ENV', 'test')
    assert.doesNotThrow(assertLocalTestTarget)

    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@db.example.invalid:5432/eldercare_cms_test')
    assert.throws(assertLocalTestTarget, /本机 PostgreSQL/)
    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@127.0.0.1:5432/eldercare_cms')
    assert.throws(assertLocalTestTarget, /本机 PostgreSQL/)
    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@127.0.0.1:5432/eldercare_cms_test?host=remote.example.invalid')
    assert.throws(assertLocalTestTarget, /query 参数或 fragment/)
    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@127.0.0.1:5432/eldercare_cms_test#remote')
    assert.throws(assertLocalTestTarget, /query 参数或 fragment/)
    Reflect.set(process.env, 'DATABASE_URL', 'postgresql://cms:secret@127.0.0.1:5432/eldercare_cms_test')
    Reflect.set(process.env, 'S3_ENDPOINT', 'https://bucket.example.invalid')
    assert.throws(assertLocalTestTarget, /本机 HTTP 或 HTTPS/)
    Reflect.set(process.env, 'S3_ENDPOINT', 'http://localhost:9000')
    Reflect.set(process.env, 'NODE_ENV', 'production')
    assert.throws(assertLocalTestTarget, /NODE_ENV=production/)
  } finally {
    if (original.database === undefined) Reflect.deleteProperty(process.env, 'DATABASE_URL')
    else Reflect.set(process.env, 'DATABASE_URL', original.database)
    if (original.endpoint === undefined) Reflect.deleteProperty(process.env, 'S3_ENDPOINT')
    else Reflect.set(process.env, 'S3_ENDPOINT', original.endpoint)
    if (original.nodeEnv === undefined) Reflect.deleteProperty(process.env, 'NODE_ENV')
    else Reflect.set(process.env, 'NODE_ENV', original.nodeEnv)
  }
})

test('dry-run 摘要只报告原件校验结果和待建记录数量', () => {
  const summary = formatDryRunSummary([{
    seedKey: 'test-reference',
    filename: 'source.pdf',
    title: '测试原件',
    data: Buffer.from('%PDF-1.7\n%%EOF'),
    contentSha256: 'a'.repeat(64),
  }])
  assert.match(summary, /Dry-run 预览/)
  assert.match(summary, /SHA-256 a{64}/)
  assert.match(summary, /文章草稿：3 篇/)
  assert.match(summary, /机构知识事实：6 条（全部 needs_review）/)
  assert.match(summary, /没有连接数据库或对象存储/)
})

test('连续导入三份原件时每个请求均通过真实上传 hooks 保存对应字节', async () => {
  const storedFiles = new Map<string, Buffer>()
  const config = cloudStoragePlugin({
    collections: {
      references: {
        prefix: 'references',
        adapter: () => ({
          name: 'capture-upload-boundary',
          async handleUpload({ data, file, storageFilePath }) {
            storedFiles.set(storageFilePath, Buffer.from(file.buffer))
            // The installed S3 adapter returns data, which triggers a nested metadata update.
            return data
          },
          handleDelete() { assert.fail('创建原件不应删除文件') },
          staticHandler: () => new Response(null, { status: 404 }),
        }),
      },
    },
  })({ collections: [{ slug: 'references', fields: [], upload: true }] } as never)
  const hooks = config.collections![0].hooks!
  const payload = {
    config: { admin: { user: 'users' } },
    logger: { error(error: unknown) { throw error } },
    async update({ req }: { req: Parameters<typeof createLocalReq>[0]['req'] }) {
      // Exercise Payload's actual request-context handling used by the nested update.
      await createLocalReq({ req }, payload)
      return {}
    },
  } as unknown as Payload
  let nextID = 0
  const cms = {
    async find() { return { docs: [] } },
    async create(options: Record<string, unknown>) {
      const data = options.data as Record<string, unknown>
      const doc = { id: ++nextID, ...data }
      if (options.collection !== 'references') return doc
      const file = options.file as NonNullable<Parameters<typeof createLocalReq>[0]['req']>['file']
      const req = await createLocalReq({
        context: options.context as RequestContext,
        req: { i18n: { t: () => '' } as never },
      }, payload)
      req.file = file
      const fileDoc = { ...doc, filename: file!.name, mimeType: file!.mimetype, filesize: file!.size }
      for (const hook of hooks.beforeChange!) {
        await hook({ data: fileDoc, operation: 'create', req } as unknown as Parameters<typeof hook>[0])
      }
      for (const hook of hooks.afterChange!) {
        await hook({ doc: fileDoc, operation: 'create', previousDoc: undefined, req } as Parameters<typeof hook>[0])
      }
      return fileDoc
    },
    async destroy() { assert.fail('核心导入不应关闭调用方持有的 CMS') },
  }
  const files = initialReferences.map((reference, index) => ({
    ...reference,
    data: Buffer.from(`%PDF-1.7\nfixture-${index}\n%%EOF`),
    contentSha256: String(index + 1).repeat(64),
  }))

  await importInitialContent(cms, files)

  assert.equal(storedFiles.size, files.length)
  for (const file of files) {
    assert.deepEqual(storedFiles.get(`references/${file.filename}`), file.data)
  }
})
