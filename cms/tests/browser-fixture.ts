// Explicitly local test data; this script is never run during build or deployment.
import { randomUUID } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { getPayload } from 'payload'
import sharp from 'sharp'
import config from '../src/payload.config'
import { pdf, docx } from './file-fixtures'

const database = new URL(process.env.DATABASE_URL!)
if (process.env.CMS_INTEGRATION_TEST !== '1' || database.hostname !== '127.0.0.1' || !database.pathname.includes('test')) {
  throw new Error('浏览器fixture只允许显式本机test数据库')
}
const payload = await getPayload({ config })
try {
  const owners = await payload.find({ collection: 'users', overrideAccess: true, where: { role: { equals: 'owner' } }, limit: 1 })
  if (!owners.docs[0]) throw new Error('须先运行真实集成测试创建测试owner')
  const owner = { ...owners.docs[0], collection: 'users' as const }
  const email = `browser-${randomUUID().slice(0, 8)}@example.test`, password = `Test-${randomUUID()}-9a!`
  const user = await payload.create({ collection: 'users', user: owner, overrideAccess: false,
    data: { name: '本机浏览器验收发布者', email, password, role: 'publisher' } })
  const staff = { ...user, collection: 'users' as const }
  const png = await sharp({ create: { width: 1200, height: 600, channels: 3, background: '#dce9e4' } }).png().toBuffer()
  const image = await payload.create({ collection: 'media', user: staff, overrideAccess: false,
    data: { alt: '本机浏览器测试图片：浅绿色背景' }, file: { data: png, name: 'browser.png', mimetype: 'image/png', size: png.length } })
  const slug = `browser-review-${randomUUID().slice(0, 8)}`
  const body = { root: { type: 'root', version: 1, direction: 'ltr' as const, format: '' as const, indent: 0,
    children: ['本机测试内容，仅验证资讯发布流程。', '这是较长的中英文混排正文，用来检查阅读宽度、字形与自动换行。Care information and accessible reading.']
      .map(text => ({ type: 'paragraph', version: 1, direction: 'ltr' as const, format: '' as const, indent: 0,
        children: [{ type: 'text', version: 1, text, format: 0, detail: 0, mode: 'normal', style: '' }] })) } }
  const article = await payload.create({ collection: 'news', user: staff, overrideAccess: false, draft: false,
    data: { title: '本机验收：养老照护资讯的长标题与中英文内容阅读检查——文章上传、编辑、发布和撤回流程',
      slug, summary: '仅用于本机验收。检查长标题、真实图片、来源日期、分类导航和阅读回访路径。',
      category: 'care', contentKind: 'news', cover: image.id, body,
      sources: [{ name: '本机浏览器验收原创稿', type: 'original', dateKind: 'unknown' }], _status: 'published' } })
  const folder = new URL('../../output/cms-local/', import.meta.url)
  await mkdir(folder, { recursive: true })
  await writeFile(new URL('browser-account.json', folder), JSON.stringify({ email, password, slug, id: article.id, imageId: image.id }))
  await writeFile(new URL('browser-reference.pdf', folder), pdf)
  await writeFile(new URL('browser-reference.docx', folder), docx())
  await writeFile(new URL('browser-image.png', folder), png)
  console.log('本机fixture已保存到忽略目录 output/cms-local；未输出账号密码。')
} finally { await payload.destroy() }
