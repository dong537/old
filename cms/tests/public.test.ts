import assert from 'node:assert/strict'
import test from 'node:test'
import { isContentId, projectArticle, projectSummary, parseDirectoryQuery, publishedImageIds, MAX_DIRECTORY_PAGE } from '../src/features/news/projection.js'

const body = { root: { type: 'root', children: [
  { type: 'paragraph', children: [{ type: 'text', text: '真实正文', format: 1 }] },
  { type: 'upload', relationTo: 'media', value: { id: 17, filename: 'private-key.png', url: 'https://private.invalid' }, fields: { alt: '照护示意' } },
] } }
const article = { id: 1, slug: 'care-guide', title: '照护指南', summary: '摘要', category: 'care', contentKind: 'knowledge', body, cover: 12,
  sources: [{ name: '参考来源', type: 'reference', url: 'https://example.org/source', dateKind: 'unknown' }],
  publishedAt: '2026-12-11T00:00:00.000Z', updatedAt: '2026-12-11T01:00:00.000Z',
  references: [{ id: 99, filename: 'private.pdf' }], createdBy: { email: 'private@example.org' }, _status: 'published' }

test('公开投影只保留阅读字段，不暴露原件、账号或存储位置', () => {
  const result = projectArticle(article)
  assert.equal(result.title, '照护指南')
  assert.equal(result.contentKind, 'knowledge')
  assert.equal(result.body.children?.[0]?.children?.[0]?.text, '真实正文')
  assert.deepEqual(result.body.children?.[1], { type: 'image', id: '17', alt: '照护示意' })
  const json = JSON.stringify(result)
  for (const privateValue of ['private.pdf', 'private-key', 'private@example', 'private.invalid', 'createdBy', 'references']) assert.ok(!json.includes(privateValue))
  assert.equal('body' in projectSummary(article), false)
})

test('旧文章缺少用途字段时映射为政策资讯，未知用途拒绝进入公开投影', () => {
  const { contentKind: _contentKind, ...olderArticle } = article
  assert.equal(projectSummary(olderArticle).contentKind, 'news')
  assert.throws(() => projectSummary({ ...article, contentKind: 'internal' }), /用途/)
})

test('图片引用来自封面和受控正文，去重且不含参考附件', () => {
  assert.deepEqual(publishedImageIds(article), ['12', '17'])
})

test('危险链接与未知正文节点拒绝公开，错误不伪装成空正文', () => {
  assert.throws(() => projectArticle({ ...article, body: { root: { type: 'root', children: [{ type: 'link', fields: { url: 'javascript:alert(1)' }, children: [] }] } } }), /链接/)
  assert.throws(() => projectArticle({ ...article, body: { root: { type: 'root', children: [{ type: 'html', html: '<script />' }] } } }), /正文节点/)
})

test('目录参数限定分页和分类，非法输入返回校验错误', () => {
  assert.deepEqual(parseDirectoryQuery({}), { page: 1, category: undefined })
  assert.deepEqual(parseDirectoryQuery({ page: '2', category: 'care' }), { page: 2, category: 'care' })
  for (const page of ['0', '-1', '1.5', '99999999999999999', 'abc']) assert.throws(() => parseDirectoryQuery({ page }), /页码/)
  assert.equal(parseDirectoryQuery({ page: String(MAX_DIRECTORY_PAGE) }).page, MAX_DIRECTORY_PAGE)
  assert.throws(() => parseDirectoryQuery({ page: String(MAX_DIRECTORY_PAGE + 1) }), /页码/)
  assert.throws(() => parseDirectoryQuery({ category: 'arbitrary' }), /分类/)
})

test('媒体与预览标识遵循数据库UUID，拒绝数字和路径输入', () => {
  assert.equal(isContentId('5fb780f9-e4f0-4de0-b75b-a47188ad6280'), true)
  for (const value of ['1', '../admin', 'invalid', '', '5fb780f9-e4f0-4de0-b75b-a47188ad6280/']) assert.equal(isContentId(value), false)
})
