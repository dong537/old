import assert from 'node:assert/strict'
import test from 'node:test'
import type { CollectionBeforeChangeHook, CollectionBeforeOperationHook } from 'payload'
import { InstitutionKnowledge } from '../src/collections/InstitutionKnowledge'
import { uploadCollection } from '../src/collections/uploads'

const knowledgeBeforeChange = InstitutionKnowledge.hooks!.beforeChange![0]
const referenceBeforeOperation = uploadCollection('references').hooks!.beforeOperation![0]
const fact = () => ({
  knowledgeKey: 'yan-yuan.opening-date', institutionName: '泰康之家燕园', institutionId: null,
  factKey: 'openingDate', factValue: '2015-06-01', sourceName: '泰康之家燕园资料',
  sourceDateKind: 'unknown', verificationStatus: 'verified', reference: 'reference-one',
})

test('更换知识原件后必须重新核验，相同关系的展开形态保持核验状态', async () => {
  const run = (data: Record<string, unknown>) => knowledgeBeforeChange({ data, originalDoc: fact() } as Parameters<CollectionBeforeChangeHook>[0])
  assert.equal((await run({ reference: 'reference-two' })).verificationStatus, 'needs_review')
  assert.equal((await run({ reference: { id: 'reference-one', title: '原件' } })).verificationStatus, undefined)
  assert.equal((await run({ factValue: '2015-06-02', verificationStatus: 'verified' })).verificationStatus, 'needs_review')
})

test('后台编辑种子原件可回传未变的隐藏标识，不能新增或修改标识', async () => {
  const saved = { id: 'reference-one', seedKey: 'yan-yuan-pdf', contentSha256: 'a'.repeat(64) }
  const run = (data: Record<string, unknown>, operation = 'update', context: Record<string, unknown> = {}) => referenceBeforeOperation({
    operation, overrideAccess: false, args: { id: saved.id, data },
    req: { context, user: { role: 'owner' }, payload: { findByID: async () => saved } },
  } as unknown as Parameters<CollectionBeforeOperationHook>[0])
  await assert.doesNotReject(async () => { await run({ title: '修订资料名称', seedKey: saved.seedKey, contentSha256: saved.contentSha256 }) })
  await assert.rejects(async () => { await run({ seedKey: 'changed-key' }) }, /不能修改已保存/)
  await assert.rejects(async () => { await run({ contentSha256: 'b'.repeat(64) }) }, /不能修改已保存/)
  await assert.rejects(async () => { await run({ seedKey: saved.seedKey }, 'create') }, /受限初始内容导入/)
  await assert.rejects(async () => { await run({ seedKey: saved.seedKey }, 'update', { initialContentSeed: true }) }, /只能创建/)
})
