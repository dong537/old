import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const files = [
  'components/McaPublicDetailView.tsx',
  'app/guangzhou/jigou/[id]/page.tsx',
  'app/guangdong/jigou/[id]/page.tsx',
  'components/NationalOfficialDetailView.tsx',
  'components/InstitutionReferenceDetailView.tsx',
  'components/QccDetailView.tsx',
  'components/QccNationalDetailView.tsx',
  'components/EnterpriseArticleView.tsx',
];

test('public detail source sections do not render internal provenance fields', () => {
  const source = files.map(file => readFileSync(new URL('../' + file, import.meta.url), 'utf8')).join('\n');
  for (const phrase of [
    '文件校验值：', '来源文件校验值：', '公开记录编号为', '来源记录编号：',
    '采集器记录：', '资料状态原值：', '本批次最晚采集时间：',
  ]) assert.doesNotMatch(source, new RegExp(phrase), phrase);
});

test('national institution detail keeps source date, original source and correction affordances', () => {
  const mca = readFileSync(new URL('../components/McaPublicDetailView.tsx', import.meta.url), 'utf8');
  assert.match(mca, /资料日期/);
  assert.match(mca, /打开原始来源/);
  assert.match(mca, /填写资料纠错表单/);
  assert.match(mca, /InstitutionCitationPanel/);
});
