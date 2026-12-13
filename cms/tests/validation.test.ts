import assert from 'node:assert/strict'
import test from 'node:test'
import { assertInitialNewsSeedCreate, assertInstitutionKnowledge, assertNewsContent, assertNewsWrite, assertRelatedKnowledgeReady } from '../src/features/news/validation.js'

const body = { root: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: '真实资讯正文', format: 0 }] }] } }
const article = () => ({ title: '养老服务资讯', slug: 'care-news', summary: '面向读者的资讯摘要', category: 'service', body,
  contentKind: 'news', sources: [{ name: '编辑整理', type: 'original', dateKind: 'unknown' }] })

test('完整文章通过发布校验，不完整草稿可以保存', () => {
  assert.doesNotThrow(() => assertNewsContent(article(), undefined, true))
  assert.doesNotThrow(() => assertNewsContent({ title: '稍后补充' }))
  assert.throws(() => assertNewsContent({ title: '稍后补充' }, undefined, true), /必填/)
})
test('slug 一旦保存不可更改，也不接受 URL 路径', () => {
  assert.throws(() => assertNewsContent({ ...article(), slug: 'new-slug' }, article()), /不可修改/)
  assert.throws(() => assertNewsContent({ ...article(), slug: '../admin' }), /slug/)
})

test('文章 slug 不占用管理、媒体或框架路由，空网址不能发布', () => {
  for (const slug of ['admin', 'api', 'preview', 'media', '_next']) {
    assert.throws(() => assertNewsContent({ ...article(), slug }), /保留/)
  }
  assert.throws(() => assertNewsContent({ ...article(), slug: '' }, undefined, true), /必填/)
  assert.throws(() => assertNewsContent({ ...article(), slug: '/' }), /slug/)
  assert.doesNotThrow(() => assertNewsContent({ slug: '' }))
  for (const slug of ['admin-guide', 'api-guide', 'preview-guide', 'media-guide']) {
    assert.doesNotThrow(() => assertNewsContent({ ...article(), slug }, undefined, true))
  }
})
test('来源 URL 仅 HTTP(S)，日期必须有真实日期语义', () => {
  assert.throws(() => assertNewsContent({ ...article(), sources: [{ name: '外部', type: 'reference', dateKind: 'unknown', url: 'javascript:alert(1)' }] }), /HTTP/)
  assert.throws(() => assertNewsContent({ ...article(), sources: [{ name: '外部', type: 'reference', dateKind: 'published' }] }, undefined, true), /日期/)
  assert.throws(() => assertNewsContent({ ...article(), sources: [{ name: '外部', type: 'reference', dateKind: 'unknown', date: '2026-12-11' }] }), /未知/)
  assert.throws(() => assertNewsContent({ ...article(), sources: [{ name: '外部', type: 'reference', dateKind: 'published', date: '2026-02-30' }] }), /日期/)
})

test('未完成的来源行可随草稿保存，发布时仍须填写完整', () => {
  for (const source of [{}, { name: '', type: '', dateKind: '' }, { name: '待核实', type: 'reference', dateKind: 'published', date: '' }]) {
    assert.doesNotThrow(() => assertNewsContent({ sources: [source] }))
    assert.throws(() => assertNewsContent({ ...article(), sources: [source] }, undefined, true), /来源|日期/)
  }
  assert.throws(() => assertNewsContent({ sources: [{ type: 'invented' }] }), /类型/)
  assert.throws(() => assertNewsContent({ sources: [{ dateKind: 'invented' }] }), /语义/)
})
test('正文拒绝任意 HTML、不安全链接和空正文发布', () => {
  assert.throws(() => assertNewsContent({ body: { root: { type: 'root', children: [{ type: 'html', html: '<script/>' }] } } }), /节点/)
  assert.throws(() => assertNewsContent({ body: { root: { type: 'root', children: [{ type: 'link', fields: { url: 'data:text/html,test' }, children: [] }] } } }), /HTTP/)
  assert.throws(() => assertNewsContent({ ...article(), body: { root: { type: 'root', children: [] } } }, undefined, true), /正文/)
})
test('参考文件最多五份，拒绝未知分类', () => {
  assert.throws(() => assertNewsContent({ references: [1, 2, 3, 4, 5, 6] }), /5/)
  assert.throws(() => assertNewsContent({ category: 'invented' }), /分类/)
})

test('内容用途必须属于三种业务类型', () => {
  assert.throws(() => assertNewsContent({ contentKind: 'invented' }), /内容用途/)
  assert.throws(() => assertNewsContent({ ...article(), contentKind: 'invented' }, undefined, true), /内容用途/)
  assert.doesNotThrow(() => assertNewsContent({ ...article(), contentKind: 'product' }, undefined, true))
})

test('机构知识事实需有稳定标识、来源和准确日期语义', () => {
  const fact = { knowledgeKey: 'yan-yuan.opening-date', institutionName: '泰康之家燕园', institutionId: null,
    factKey: 'openingDate', factValue: '2015-06-01', sourceName: '泰康之家燕园资料', sourceDateKind: 'observed',
    sourceDate: '2026-12-10', verificationStatus: 'needs_review', reference: 'reference-id' }
  assert.doesNotThrow(() => assertInstitutionKnowledge(fact))
  assert.throws(() => assertInstitutionKnowledge({ ...fact, institutionId: 'bj-mzj-20260210-0011' }), /32 位/)
  assert.throws(() => assertInstitutionKnowledge({ ...fact, sourceDate: '2026-02-30' }), /有效日期/)
  assert.throws(() => assertInstitutionKnowledge({ ...fact, sourceDateKind: 'unknown', sourceDate: '2026-12-10' }), /未知日期/)
  assert.throws(() => assertInstitutionKnowledge({ ...fact, reference: null }), /私有参考原件/)
})

test('发布稿关联的机构知识必须已核验且保留原件', () => {
  assert.doesNotThrow(() => assertRelatedKnowledgeReady([{ verificationStatus: 'verified', reference: 'reference-id' }]))
  assert.throws(() => assertRelatedKnowledgeReady([{ verificationStatus: 'needs_review', reference: 'reference-id' }]), /尚未核验/)
  assert.throws(() => assertRelatedKnowledgeReady([{ verificationStatus: 'verified', reference: null }]), /缺少/)
})

test('初始资讯种子仅接受受限入口新建的草稿', () => {
  assert.doesNotThrow(() => assertInitialNewsSeedCreate('create', true, { draft: true, data: { seedKey: 'care-guide', _status: 'draft' } }))
  assert.throws(() => assertInitialNewsSeedCreate('update', true, { draft: true, data: { seedKey: 'care-guide' } }), /仅允许/)
  assert.throws(() => assertInitialNewsSeedCreate('create', false, { draft: true, data: { seedKey: 'care-guide' } }), /仅允许/)
  assert.throws(() => assertInitialNewsSeedCreate('create', true, { data: { seedKey: 'care-guide', _status: 'published' } }), /仅允许/)
})
test('editor 只能显式保存草稿，不能利用默认 REST 发布或撤回', () => {
  assert.doesNotThrow(() => assertNewsWrite('editor', { draft: true, data: { _status: 'draft' } }))
  assert.throws(() => assertNewsWrite('editor', { data: { title: '默认调用' } }), /草稿/)
  assert.throws(() => assertNewsWrite('editor', { draft: true, data: { _status: 'published' } }), /发布/)
  assert.throws(() => assertNewsWrite('editor', { draft: true, unpublishAllLocales: true }), /撤回/)
  assert.doesNotThrow(() => assertNewsWrite('publisher', { data: { _status: 'published' } }))
  assert.throws(() => assertNewsWrite(undefined, { draft: true }), /登录/)
})

test('所有角色的保存草稿请求都不能同时请求发布', () => {
  for (const role of ['owner', 'publisher', 'editor']) {
    for (const publish of [{ data: { _status: 'published' } }, { publishAllLocales: true }, { publishSpecificLocale: 'zh' }]) {
      assert.throws(() => assertNewsWrite(role, { draft: true, ...publish }), /发布/)
    }
    assert.doesNotThrow(() => assertNewsWrite(role, { draft: true, data: { _status: 'draft' } }))
  }
})
