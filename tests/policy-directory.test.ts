import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildPolicyDirectoryItems,
  officialPolicyLink,
  queryPolicyDirectory,
  sourceLooksSuspicious,
} from '../lib/policy-directory';
import type { PolicyItem } from '../lib/policy-content-types';

const fixtures: PolicyItem[] = [
  {
    id: 'shared',
    title: '养老服务体系建设政策解读',
    section: 'zhengce',
    source: '民政部',
    docNo: '民发〔2026〕1号',
    releaseTime: '2026-09-02',
    content: `<p>${'这是不应进入目录传输的完整正文。'.repeat(60)}</p>`,
  },
  {
    id: 'shared',
    title: '养老服务体系建设政策解读',
    section: 'zixun',
    source: '民政部',
    releaseTime: '2026-09-02',
    content: '<p>同一资料也被收录为资讯。</p>',
  },
  {
    id: 'law-1',
    title: '中华人民共和国老年人权益保障法',
    section: 'fagui',
    source: '全国人民代表大会常务委员会',
    releaseTime: '2025-01-01',
    content: '<p>法律正文。</p>',
  },
  {
    id: 'standard-1',
    title: '养老机构服务安全基本规范',
    section: 'biaozhun',
    source: '国家市场监督管理总局',
    releaseTime: '2024-01-01',
    content: '<p>标准正文。</p>',
  },
];

test('directory projection omits full content while retaining a factual excerpt', () => {
  const items = buildPolicyDirectoryItems(fixtures);
  assert.equal(items.length, fixtures.length);
  assert.ok(items[0].excerpt?.includes('完整正文'));
  assert.equal('content' in items[0], false);
  assert.ok(JSON.stringify(items).length < JSON.stringify(fixtures).length);
});

test('all view groups cross-classified records without deleting category occurrences', () => {
  const items = buildPolicyDirectoryItems(fixtures);
  const all = queryPolicyDirectory(items, { type: 'all' }, 10);
  const policies = queryPolicyDirectory(items, { type: 'zhengce' }, 10);
  const news = queryPolicyDirectory(items, { type: 'zixun' }, 10);

  assert.equal(all.total, 3);
  assert.deepEqual(all.items[0].sections, ['zhengce', 'zixun']);
  assert.equal(policies.total, 1);
  assert.equal(news.total, 1);
});

test('query trims keywords, searches true metadata and clamps invalid URL state', () => {
  const items = buildPolicyDirectoryItems(fixtures);
  const byDoc = queryPolicyDirectory(items, { type: 'zhengce', q: '  民发〔2026〕1号  ', page: '99' }, 10);
  assert.equal(byDoc.q, '民发〔2026〕1号');
  assert.equal(byDoc.page, 1);
  assert.equal(byDoc.total, 1);

  const fallback = queryPolicyDirectory(items, { type: 'unknown', page: '-2' }, 2);
  assert.equal(fallback.type, 'zhengce');
  assert.equal(fallback.page, 1);
});

test('suspicious source artifacts are identified without changing source text', () => {
  assert.equal(sourceLooksSuspicious('ADDDFGG信息来源信息来源信息来源'), true);
  assert.equal(sourceLooksSuspicious('中华人民共和国民政部'), false);
  assert.equal(sourceLooksSuspicious(undefined), false);
});

test('official links only claim exact originals for routes supported by real section data', () => {
  assert.deepEqual(officialPolicyLink(fixtures[0]), {
    href: 'https://yanglao.mca.gov.cn/#/index/policeDocumentDetail?id=shared',
    label: '查看官方原文',
    exact: true,
  });
  assert.equal(officialPolicyLink(fixtures[2]).href, 'https://yanglao.mca.gov.cn/#/index/lawDetail?id=law-1');
  assert.deepEqual(officialPolicyLink(fixtures[3]), {
    href: 'https://yanglao.mca.gov.cn/#/index/policyCompilationManage',
    label: '到官方栏目核对',
    exact: false,
  });
});
