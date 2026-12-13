import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { GetObjectCommand } from '@aws-sdk/client-s3'
import { getStorageClient, storageBucket, storageKey } from '../src/features/uploads/storage.js'
import { validateUpload } from '../src/features/uploads/validation.js'
import {
  initialArticles,
  initialInstitutionFacts,
  initialReferences,
  validateInitialContent,
} from '../src/features/news/initial-content.js'

type Arguments = { apply: boolean; target?: string; pdfDirectory?: string; help: boolean }
type SeedDocument = Record<string, unknown> & { id: string | number }
type CMS = {
  find(args: Record<string, unknown>): Promise<{ docs: SeedDocument[] }>
  create(args: Record<string, unknown>): Promise<SeedDocument>
  destroy(): Promise<void>
}
type CheckedReference = { seedKey: string; title: string; filename: string; data: Buffer; contentSha256: string }

function relationId(value: unknown): string | undefined {
  const id = value && typeof value === 'object' ? (value as Record<string, unknown>).id : value
  return typeof id === 'string' || typeof id === 'number' ? String(id) : undefined
}

function relationIds(value: unknown): Set<string> {
  if (!Array.isArray(value)) return new Set()
  return new Set(value.map(relationId).filter((id): id is string => Boolean(id)))
}

function usage(): string {
  return [
    '用法：',
    '  npx tsx scripts/seed-initial-content.ts --pdf-dir <PDF目录>',
    '  npx tsx scripts/seed-initial-content.ts --apply --target=local-test --pdf-dir <PDF目录>',
    '',
    '默认只校验并预览。写入仅限名称含 test 的本机 PostgreSQL 和本机 S3。',
  ].join('\n')
}

export function parseArguments(argv: string[]): Arguments {
  const parsed: Arguments = { apply: false, help: false }
  for (let index = 0; index < argv.length; index++) {
    const argument = argv[index]
    if (argument === '--apply') parsed.apply = true
    else if (argument === '--help' || argument === '-h') parsed.help = true
    else if (argument.startsWith('--target=')) parsed.target = argument.slice('--target='.length)
    else if (argument === '--target') parsed.target = argv[++index]
    else if (argument.startsWith('--pdf-dir=')) parsed.pdfDirectory = argument.slice('--pdf-dir='.length)
    else if (argument === '--pdf-dir') parsed.pdfDirectory = argv[++index]
    else throw new Error(`未知参数：${argument}`)
  }
  if (parsed.help) return parsed
  if (!parsed.pdfDirectory?.trim()) throw new Error('请通过 --pdf-dir 指定三份 PDF 所在目录')
  if (parsed.apply && parsed.target !== 'local-test') throw new Error('写入必须同时指定 --target=local-test')
  if (!parsed.apply && parsed.target) throw new Error('--target 仅能与 --apply 一起使用')
  return parsed
}

function sha256(data: Buffer): string {
  return createHash('sha256').update(data).digest('hex')
}

function isLoopback(hostname: string): boolean {
  const normalized = hostname.toLowerCase().replace(/^\[|\]$/g, '')
  return normalized === 'localhost' || normalized === '::1' || normalized === '127.0.0.1' || /^127(?:\.\d{1,3}){3}$/.test(normalized)
}

export function assertLocalTestTarget(): void {
  if (process.env.NODE_ENV === 'production') throw new Error('NODE_ENV=production 时禁止导入初始内容')
  const databaseURL = process.env.DATABASE_URL
  const storageEndpoint = process.env.S3_ENDPOINT
  if (!databaseURL || !storageEndpoint) throw new Error('apply 需要 DATABASE_URL 和 S3_ENDPOINT 环境变量')

  let database: URL
  let storage: URL
  try {
    database = new URL(databaseURL)
    storage = new URL(storageEndpoint)
  } catch {
    throw new Error('DATABASE_URL 或 S3_ENDPOINT 格式无效')
  }
  if (database.search || database.hash) throw new Error('本机测试数据库 URL 不能包含 query 参数或 fragment')
  const databaseName = decodeURIComponent(database.pathname.replace(/^\//, '')).toLowerCase()
  if (!['postgres:', 'postgresql:'].includes(database.protocol) || !databaseName.includes('test') || !isLoopback(database.hostname)) {
    throw new Error('数据库必须是名称包含 test 的本机 PostgreSQL 数据库')
  }
  if (!['http:', 'https:'].includes(storage.protocol) || storage.username || storage.password || !isLoopback(storage.hostname)) {
    throw new Error('S3_ENDPOINT 必须是无凭据的本机 HTTP 或 HTTPS endpoint')
  }
}

export async function validateSeedPDFs(pdfDirectory: string): Promise<CheckedReference[]> {
  validateInitialContent()
  return Promise.all(initialReferences.map(async reference => {
    const filePath = path.resolve(pdfDirectory, reference.filename)
    const data = await readFile(filePath)
    if (data.length === 0 || data.length > 25 * 1024 * 1024) throw new Error(`${reference.filename} 为空或超过 25 MiB`)
    if (!/^%PDF-\d\.\d/.test(data.subarray(0, 8).toString('ascii')) || !data.subarray(-1024).includes(Buffer.from('%%EOF'))) {
      throw new Error(`${reference.filename} 不是有效的 PDF 文件`)
    }
    await validateUpload('references', { data, name: reference.filename, mimetype: 'application/pdf', size: data.length })
    return { ...reference, data, contentSha256: sha256(data) }
  }))
}

export function formatDryRunSummary(files: CheckedReference[], applying = false): string {
  const lines = [applying ? '本机测试写入预览' : 'Dry-run 预览']
  for (const file of files) lines.push(`原件：${file.title}，${file.data.length} bytes，SHA-256 ${file.contentSha256}`)
  lines.push(`文章草稿：${initialArticles.length} 篇`)
  lines.push(`机构知识事实：${initialInstitutionFacts.length} 条（全部 needs_review）`)
  if (!applying) lines.push('没有连接数据库或对象存储，也没有写入数据。')
  return `${lines.join('\n')}\n`
}

async function findSeedDocuments(cms: CMS, collection: string, field: string, keys: string[], draft = false): Promise<Map<string, SeedDocument>> {
  const result = await cms.find({
    collection,
    overrideAccess: true,
    ...(draft ? { draft: true } : {}),
    depth: 0,
    pagination: false,
    limit: Math.max(keys.length, 1),
    where: { [field]: { in: keys } },
  })
  const documents = new Map<string, SeedDocument>()
  for (const document of result.docs) {
    const key = document[field]
    if (typeof key !== 'string') throw new Error(`${collection} 存在缺少 ${field} 的匹配记录`)
    if (documents.has(key)) throw new Error(`${collection} 的 ${field}=${key} 存在重复记录`)
    documents.set(key, document)
  }
  return documents
}

async function verifyStoredReference(document: SeedDocument, expected: CheckedReference): Promise<void> {
  if (document.contentSha256 !== expected.contentSha256) throw new Error(`已导入原件 ${expected.seedKey} 的 SHA-256 与本地 PDF 不一致`)
  if (typeof document.filename !== 'string') throw new Error(`已导入原件 ${expected.seedKey} 缺少存储文件名`)
  const response = await getStorageClient().send(new GetObjectCommand({
    Bucket: storageBucket(),
    Key: storageKey('references', document.filename),
  }))
  if (!response.Body) throw new Error(`无法读取已导入原件 ${expected.seedKey}`)
  const storedData = Buffer.from(await response.Body.transformToByteArray())
  if (sha256(storedData) !== expected.contentSha256) throw new Error(`对象存储中的原件 ${expected.seedKey} 与本地 PDF 不一致`)
}

async function loadPayload(): Promise<CMS> {
  const [{ getPayload }, { default: config }] = await Promise.all([
    import('payload'),
    import('../src/payload.config.js'),
  ])
  return await getPayload({ config }) as unknown as CMS
}

export async function importInitialContent(cms: CMS, files: CheckedReference[]): Promise<void> {
  const referenceKeys = files.map(file => file.seedKey)
  const articleKeys = initialArticles.map(article => article.seedKey)
  const knowledgeKeys = initialInstitutionFacts.map(fact => fact.knowledgeKey)
  const [references, articles, facts] = await Promise.all([
    findSeedDocuments(cms, 'references', 'seedKey', referenceKeys),
    findSeedDocuments(cms, 'news', 'seedKey', articleKeys, true),
    findSeedDocuments(cms, 'institution-knowledge', 'knowledgeKey', knowledgeKeys),
  ])
  const seededSlugs = await findSeedDocuments(cms, 'news', 'slug', initialArticles.map(article => article.slug), true)

  for (const article of initialArticles) {
    const existing = articles.get(article.seedKey)
    if (existing?._status === 'published') throw new Error(`种子文章 ${article.seedKey} 已发布，拒绝按初始导入状态跳过`)
    const slugMatch = seededSlugs.get(article.slug)
    if (slugMatch && slugMatch.seedKey !== article.seedKey) throw new Error(`文章 slug ${article.slug} 已被其他记录占用`)
    if (existing && existing.slug !== article.slug) throw new Error(`种子文章 ${article.seedKey} 的 slug 与初始清单不符`)
    if (existing && !references.has(article.referenceSeedKey)) throw new Error(`已有文章 ${article.seedKey} 所需的种子原件不存在，拒绝创建替代原件`)
  }
  for (const fact of initialInstitutionFacts) {
    const existing = facts.get(fact.knowledgeKey)
    if (!existing) continue
    if (existing.institutionName !== fact.institutionName) throw new Error(`知识事实 ${fact.knowledgeKey} 的机构名称与初始清单不符`)
    if (!references.has(fact.referenceSeedKey)) throw new Error(`已有知识事实 ${fact.knowledgeKey} 所需的种子原件不存在，拒绝创建替代原件`)
  }

  for (const file of files) {
    const existing = references.get(file.seedKey)
    if (existing) await verifyStoredReference(existing, file)
  }
  for (const article of initialArticles) {
    const existing = articles.get(article.seedKey)
    if (!existing) continue
    const reference = references.get(article.referenceSeedKey)
    const linkedReferences = relationIds(existing.references)
    if (!reference || !linkedReferences.has(String(reference.id))) throw new Error(`已有文章 ${article.seedKey} 未关联对应的原始参考文件`)
  }
  for (const fact of initialInstitutionFacts) {
    const existing = facts.get(fact.knowledgeKey)
    if (!existing) continue
    const reference = references.get(fact.referenceSeedKey)
    if (!reference || relationId(existing.reference) !== String(reference.id)) throw new Error(`已有知识事实 ${fact.knowledgeKey} 未关联对应的原始参考文件`)
  }

  for (const file of files) {
    if (references.has(file.seedKey)) continue
    const created = await cms.create({
      collection: 'references',
      overrideAccess: true,
      // Payload upload hooks mutate request context during their nested metadata update.
      context: { initialContentSeed: true },
      data: { title: file.title, seedKey: file.seedKey, contentSha256: file.contentSha256 },
      file: { data: file.data, name: file.filename, mimetype: 'application/pdf', size: file.data.length },
    })
    references.set(file.seedKey, created)
    process.stdout.write(`已上传私有原件：${file.title}\n`)
  }

  for (const fact of initialInstitutionFacts) {
    if (facts.has(fact.knowledgeKey)) continue
    const reference = references.get(fact.referenceSeedKey)
    if (!reference) throw new Error(`找不到知识事实来源原件：${fact.knowledgeKey}`)
    const created = await cms.create({
      collection: 'institution-knowledge',
      overrideAccess: true,
      context: { initialContentSeed: true },
      data: {
        knowledgeKey: fact.knowledgeKey,
        institutionName: fact.institutionName,
        institutionId: fact.institutionId,
        factKey: fact.factKey,
        factValue: fact.factValue,
        sourceName: fact.sourceName,
        sourcePage: fact.sourcePage,
        sourceDateKind: fact.sourceDateKind,
        sourceDate: fact.sourceDate,
        verificationStatus: fact.verificationStatus,
        verificationNote: fact.verificationNote,
        reference: reference.id,
      },
    })
    facts.set(fact.knowledgeKey, created)
    process.stdout.write(`已创建待核验知识事实：${fact.factKey}\n`)
  }

  for (const article of initialArticles) {
    if (articles.has(article.seedKey)) {
      process.stdout.write(`跳过已有文章草稿：${article.title}\n`)
      continue
    }
    const reference = references.get(article.referenceSeedKey)
    if (!reference) throw new Error(`找不到文章来源原件：${article.seedKey}`)
    const relatedKnowledge = article.relatedKnowledgeKeys.map(key => {
      const fact = facts.get(key)
      if (!fact) throw new Error(`找不到关联知识事实：${key}`)
      return fact.id
    })
    await cms.create({
      collection: 'news',
      overrideAccess: true,
      context: { initialContentSeed: true },
      draft: true,
      data: {
        seedKey: article.seedKey,
        slug: article.slug,
        title: article.title,
        summary: article.summary,
        body: article.body,
        category: article.category,
        contentKind: article.contentKind,
        region: article.region,
        tags: article.tags.map(tag => ({ tag })),
        sources: article.sources,
        references: [reference.id],
        relatedInstitutionIds: [],
        relatedServiceIds: [],
        relatedKnowledge,
        _status: 'draft',
      },
    })
    process.stdout.write(`已创建文章草稿：${article.title}\n`)
  }
}

async function applySeeds(files: CheckedReference[]): Promise<void> {
  assertLocalTestTarget()
  const cms = await loadPayload()
  try {
    await importInitialContent(cms, files)
  } finally {
    await cms.destroy()
    getStorageClient().destroy()
  }
}

async function main(): Promise<void> {
  const args = parseArguments(process.argv.slice(2))
  if (args.help) {
    process.stdout.write(`${usage()}\n`)
    return
  }
  validateInitialContent()
  const files = await validateSeedPDFs(path.resolve(args.pdfDirectory!))
  process.stdout.write(formatDryRunSummary(files, args.apply))
  if (!args.apply) {
    return
  }
  await applySeeds(files)
}

const scriptPath = process.argv[1] ? path.resolve(process.argv[1]) : ''
if (scriptPath === fileURLToPath(import.meta.url)) {
  main().catch(error => {
    process.stderr.write(`${error instanceof Error ? error.message : '初始内容导入失败'}\n`)
    process.exitCode = 1
  })
}
