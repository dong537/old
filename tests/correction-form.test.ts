import test from 'node:test';
import assert from 'node:assert/strict';
import { correctionFormHref } from '../lib/correction-channel';
import {
  parseCorrectionContext,
  submitCorrection,
  validateCorrectionDraft,
  type CorrectionDraft,
} from '../lib/correction-form';

const completeDraft: CorrectionDraft = {
  institutionName: '广州市示例养老院',
  correctionType: 'address',
  description: '页面中的地址与最新官方名单不一致，请核对。',
  references: 'https://www.gov.cn/example',
  contact: '',
  context: {
    recordId: '440100_123',
    pageUrl: '/eldercare/quanguo/pingtai/440100_123/',
  },
};

test('机构详情生成站内纠错链接并保留预填上下文', () => {
  assert.equal(
    correctionFormHref({
      institutionName: '广州市示例养老院',
      recordId: '440100_123',
      pageUrl: '/eldercare/quanguo/pingtai/440100_123/',
    }),
    '/corrections/?institution=%E5%B9%BF%E5%B7%9E%E5%B8%82%E7%A4%BA%E4%BE%8B%E5%85%BB%E8%80%81%E9%99%A2&record=440100_123&page=%2Feldercare%2Fquanguo%2Fpingtai%2F440100_123%2F',
  );
});

test('纠错上下文只接受受限记录编号和本站页面地址', () => {
  assert.deepEqual(parseCorrectionContext(new URLSearchParams({
    institution: '  广州市示例养老院  ',
    record: '440100_123',
    page: '/eldercare/quanguo/pingtai/440100_123/',
  }), 'https://example.test'), {
    institutionName: '广州市示例养老院',
    recordId: '440100_123',
    pageUrl: '/eldercare/quanguo/pingtai/440100_123/',
  });

  assert.deepEqual(parseCorrectionContext(new URLSearchParams({
    institution: '甲'.repeat(200),
    record: '../private',
    page: 'https://evil.example/collect',
  }), 'https://example.test'), {
    institutionName: '甲'.repeat(120),
  });
});

test('纠错草稿要求机构、类型、具体描述和参考资料', () => {
  assert.deepEqual(validateCorrectionDraft({
    ...completeDraft,
    institutionName: '',
    correctionType: 'unknown' as CorrectionDraft['correctionType'],
    description: '太短',
    references: '',
  }), {
    institutionName: '请填写机构名称。',
    correctionType: '请选择纠错类型。',
    description: '请具体说明哪里有误，至少填写 10 个字。',
    references: '请填写可核实的资料链接或资料名称。',
  });
  assert.deepEqual(validateCorrectionDraft(completeDraft), {});
});

test('接口未配置时不发送请求并明确返回不可提交', async () => {
  let called = false;
  const result = await submitCorrection(undefined, completeDraft, async () => {
    called = true;
    return new Response();
  });
  assert.equal(called, false);
  assert.deepEqual(result, { kind: 'unavailable', message: '在线纠错服务尚未开通，当前暂不可提交。' });
});

test('接口只有返回真实受理编号才算提交成功', async () => {
  const invalid = await submitCorrection('https://correction.example.test/submit', completeDraft, async () =>
    new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'content-type': 'application/json' } }));
  assert.deepEqual(invalid, { kind: 'error', message: '服务返回结果不完整，本次没有确认提交成功。' });

  const success = await submitCorrection('https://correction.example.test/submit', completeDraft, async (_input, init) => {
    const payload = JSON.parse(String(init?.body)) as Record<string, unknown>;
    assert.equal(payload.institutionName, '广州市示例养老院');
    assert.equal(payload.contact, undefined);
    return new Response(JSON.stringify({ ok: true, reference: 'YC-20261205-001' }), {
      status: 200,
      headers: { 'content-type': 'application/json' },
    });
  });
  assert.deepEqual(success, { kind: 'success', reference: 'YC-20261205-001' });
});

test('接口明确拒绝时保留真实失败原因而不伪装成功', async () => {
  const result = await submitCorrection('https://correction.example.test/submit', completeDraft, async () =>
    new Response(JSON.stringify({ ok: false, code: 'duplicate', message: '请勿重复提交相同内容。' }), {
      status: 409,
      headers: { 'content-type': 'application/json' },
    }));
  assert.deepEqual(result, { kind: 'duplicate', message: '请勿重复提交相同内容。' });
});
