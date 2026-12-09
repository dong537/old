import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { EnterpriseArticleContent } from '../components/EnterpriseArticleView';
import { EnterpriseArticleDirectoryContent } from '../components/EnterpriseArticleDirectoryView';
import { QccNationalDetailContent } from '../components/QccNationalDetailView';
import type { EnterpriseArticle, EnterpriseArticleIndex, EnterpriseArticleManifest } from '../lib/enterprise-article-types';
import type { QccNationalDetailRecord, QccNationalManifest } from '../lib/qcc-national-types';
import { QCC_SOURCE_FIELD_NAMES } from '../lib/qcc-types';

Object.assign(globalThis, { React });

const provinceSlug = 'p-aabbccddeeff';
const citySlug = 'c-112233445566';
const id = 'qcc-n-' + 'a'.repeat(20);
const source = { id: 'source-1', filename: '北京.xlsx', sha256: 'b'.repeat(64), rowCount: 2 };
const manifest: EnterpriseArticleManifest = {
  schemaVersion: 1, snapshotId: 'v1-article-test', sourceSnapshotId: 'v1-source-test',
  exportedAt: '2026-11-16', publishedAt: '2026-11-30', updatedAt: '2026-11-30',
  total: 1, sourceRowCount: 2, excluded: { missing: 1, invalid: 0 }, chunkSize: 100,
  contentSha256: 'c'.repeat(64), sourceFiles: [source],
  provinces: [{ slug: provinceSlug, name: '北京市', count: 1,
    cities: [{ slug: citySlug, name: '北京市', count: 1, indexPath: provinceSlug + '/' + citySlug + '/index.v1.json' }] }],
};
const article: EnterpriseArticle = {
  id, name: '甲养老服务有限公司', creditCode: '91110101MA00000001',
  province: '北京市', city: '北京市', district: '朝阳区', title: '甲养老服务有限公司：登记资料说明',
  summary: '依据注明日期的登记快照整理，实际服务与运营关系仍需核实。', authorLabel: '本站资料整理',
  publishedAt: '2026-11-30', updatedAt: '2026-11-30', evidenceAsOf: '2026-11-16', registrationStatus: '存续',
  sections: [{ heading: '登记快照', paragraphs: ['登记快照记录成立日期与登记状态。'] },
    { heading: '核对经营关系', paragraphs: ['不能据登记范围推定已经实际经营养老机构。'] }],
  source: { sourceId: source.id, filename: source.filename, sha256: source.sha256, rowNumber: 3 },
  sourceSnapshotId: manifest.sourceSnapshotId,
};
const index: EnterpriseArticleIndex = {
  schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug, citySlug,
  records: [{ id, name: article.name, title: article.title, summary: article.summary, creditCode: article.creditCode,
    sourceId: source.id, rowNumber: 3, chunk: 'chunk-001.v1.json' }],
};

test('enterprise article presents public source date, citation, section anchors and a full registry return', () => {
  const html = renderToStaticMarkup(React.createElement(EnterpriseArticleContent, { manifest, article, provinceSlug, citySlug, from: null }));
  assert.match(html, /<h1[^>]*>甲养老服务有限公司：登记资料说明/);
  assert.match(html, /本站资料整理/);
  assert.match(html, /不代表专家审核/);
  assert.match(html, /2026-11-16/);
  assert.match(html, /企查查高级搜索导出快照/);
  assert.match(html, /复制资料引用/);
  assert.match(html, /填写资料纠错表单/);
  assert.doesNotMatch(html, /北京\.xlsx|原始文件第|资料核对与高级信息|文件校验值/);
  assert.ok(!html.includes(source.sha256));
  assert.match(html, /href="#enterprise-section-0"/);
  assert.match(html, /href="#enterprise-section-1"/);
  assert.match(html, /完整登记档案/);
  assert.ok(html.includes('/quanguo/zhuti/detail/?province=' + provinceSlug + '&amp;city=' + citySlug + '&amp;id=' + id));
  assert.doesNotMatch(html, /<main|评级结果|专家推荐|预约参观/);
});

test('cancelled registry status remains prominent before article sections', () => {
  const html = renderToStaticMarkup(React.createElement(EnterpriseArticleContent, {
    manifest, article: { ...article, registrationStatus: '注销（2025-01-01）' }, provinceSlug, citySlug, from: null,
  }));
  assert.match(html, /role="status">来源快照的登记状态为“注销（2025-01-01）”/);
  assert.ok(html.indexOf('来源快照的登记状态为') < html.indexOf('id="enterprise-section-0"'));
});

test('enterprise article directory has a city form, real article links and clear empty recovery', () => {
  const html = renderToStaticMarkup(React.createElement(EnterpriseArticleDirectoryContent, {
    manifest, index, query: { province: provinceSlug, city: citySlug },
  }));
  assert.match(html, /aria-label="选择文章省份和城市"/);
  assert.match(html, /aria-label="企业资料文章列表"/);
  assert.ok(html.includes('/quanguo/zhuti/wenzhang/detail/?province=' + provinceSlug));
  assert.match(html, /企查查登记资料/);
  assert.doesNotMatch(html, /北京\.xlsx|原始文件第/);
  assert.match(html, /甲养老服务有限公司：登记资料说明/);
  const empty = renderToStaticMarkup(React.createElement(EnterpriseArticleDirectoryContent, {
    manifest, index, query: { province: provinceSlug, city: citySlug, q: '不存在的名字' },
  }));
  assert.match(empty, /没有找到资料文章/);
  assert.match(empty, /查看当前城市全部文章/);
});

test('only valid national registry identities expose an article entry', () => {
  const qccManifest: QccNationalManifest = {
    schemaVersion: 1, snapshotId: manifest.sourceSnapshotId, exportedAt: manifest.exportedAt,
    rowCount: 2, sourceFiles: [source], provinces: manifest.provinces,
  };
  const record: QccNationalDetailRecord = {
    id, rowNumber: 2, name: article.name, province: article.province, city: article.city, district: null,
    subjectType: '企业', registrationStatus: '存续', sourceId: source.id,
    sourceFields: Object.fromEntries(QCC_SOURCE_FIELD_NAMES.map(header => [header, null])),
    creditCode: article.creditCode, codeValidity: 'valid', legalRepresentative: null, establishedAt: null,
    registeredCapital: null, organizationCode: null, registrationNo: null, taxId: null, businessTerm: null,
    insuredPersons: null, insuredYear: null, nationalIndustry: null, address: null, mailingAddress: null,
    businessScope: null, formerName: null, englishName: null, companySize: null,
  };
  const render = (codeValidity: string) => renderToStaticMarkup(React.createElement(QccNationalDetailContent, {
    manifest: qccManifest, record: { ...record, codeValidity }, from: null,
  }));
  assert.match(render('valid'), /阅读登记资料说明/);
  assert.doesNotMatch(render('missing'), /阅读登记资料说明/);
  assert.doesNotMatch(render('invalid_checksum'), /阅读登记资料说明/);
});
