import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { InstitutionReferenceDirectoryContent } from '../components/InstitutionReferenceDirectoryView';
import { InstitutionReferenceProvincePage } from '../components/InstitutionReferenceProvincePage';
import { InstitutionReferenceDetailContent } from '../components/InstitutionReferenceDetailView';
import { REFERENCE_SOURCE_FIELD_NAMES } from '../lib/institution-reference-types';
import type { ReferenceDetailRecord, ReferenceIndex, ReferenceManifest } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });

const manifest: ReferenceManifest = {
  schemaVersion: 1, snapshotId: 'layout-test', receivedAt: '2026-11-17', rowCount: 1,
  source: { title: '企查查来源表', sha256: 'a'.repeat(64), asOf: null },
  provinces: [{ slug: 'hebei', name: '河北省', count: 1, cities: [{ slug: 'shijiazhuang', name: '石家庄市', count: 1, indexPath: 'hebei/shijiazhuang/index.v1.json' }] }],
};
const index: ReferenceIndex = {
  schemaVersion: 1, snapshotId: 'layout-test', provinceSlug: 'hebei', citySlug: 'shijiazhuang',
  records: [{ id: 'row-2', sourceRow: 2, name: '甲养老院', region: '河北省石家庄市', address: '甲路1号', beds: 0, chunk: 'chunk-001.v1.json' }],
};

test('reference directory places visible conditions before results and keeps evidence in each card', () => {
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, {
    manifest, index, query: { province: 'hebei', city: 'shijiazhuang' },
  }));
  assert.match(html, /class="[^"]*reference-directory-flow/);
  assert.match(html, /<details[^>]*aria-label="查找条件"/);
  assert.ok(html.indexOf('aria-label="查找条件"') < html.indexOf('aria-label="全国养老机构来源线索列表"'));
  assert.match(html, /<summary[^>]*>[^]*查找条件/);
  assert.match(html, /<footer[^>]*aria-label="来源与核对"/);
  assert.match(html, /资料时点未知/);
  assert.match(html, /原表床位数[\s\S]{0,80}?0 张/);
  // 缺失字段合并成一行说明，但仍逐项列出字段名（见 DirectoryUi.RecordFacts）
  assert.match(html, /<dt>本来源未提供<\/dt><dd>护理型床位、月费用、机构星级<\/dd>/);
});

test('reference search leads into region filters above full-width results', () => {
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, {
    manifest, index, query: { province: 'hebei', city: 'shijiazhuang' },
  }));
  assert.match(html, /<section class="reference-directory-filter-band" aria-label="地区筛选"/);
  assert.match(html, /<details[^>]*class="filter-panel directory-filter-panel reference-directory-filter-panel" aria-label="查找条件"/);
  assert.match(html, /class="directory-results reference-directory-results"/);
  assert.match(html, /class="reference-directory-controls"/);
  assert.match(html, /aria-label="选择线索省份和可选城市" class="reference-directory-location-form"/);
  assert.ok(html.indexOf('aria-label="检索养老机构来源线索"') < html.indexOf('aria-label="查找条件"'));
  assert.ok(html.indexOf('aria-label="查找条件"') < html.indexOf('aria-label="全国养老机构来源线索列表"'));
});

test('static province page keeps city selection above source rows and the original return route', () => {
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceProvincePage, {
    data: { manifest, province: manifest.provinces[0], page: 1, pageCount: 1, records: [{ ...index.records[0], citySlug: 'shijiazhuang', detailId: index.records[0].id }] },
  }));
  assert.match(html, /class="[^"]*directory-flow/);
  assert.match(html, /<section class="directory-filter-band" aria-label="地区分组"/);
  assert.ok(html.indexOf('aria-label="地区分组"') < html.indexOf('aria-label="河北省来源线索列表"'));
  assert.match(html, /<footer[^>]*aria-label="来源与核对"/);
  assert.match(html, /from=%2Fquanguo%2Fcankao%2Fsheng%2Fhebei%2F/);
  assert.match(html, /aria-label="检索本省养老机构来源线索"/);
  assert.ok(html.indexOf('aria-label="检索本省养老机构来源线索"') < html.indexOf('aria-label="地区分组"'));
  assert.match(html, /<dt>本来源未提供<\/dt><dd>护理型床位、月费用、机构星级<\/dd>/);
});

test('QCC source detail offers an explicitly unverified MCA name search', () => {
  const record: ReferenceDetailRecord = {
    id: 'row-2', sourceRow: 2, name: '甲养老院', region: '河北省石家庄市',
    address: '甲路1号', beds: 0, creditCode: null, codeStatus: 'missing',
    sourceFields: Object.fromEntries(REFERENCE_SOURCE_FIELD_NAMES.map(key => [key, null])),
  };
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, {
    manifest, record,
    provinceName: '河北省', cityName: '石家庄市', from: null,
  }));
  assert.match(html, /href="(?:\/eldercare)?\/quanguo\/pingtai\/\?q=%E7%94%B2%E5%85%BB%E8%80%81%E9%99%A2"/);
  assert.match(html, /候选，未核同一机构/);
  assert.match(html, /资料来源/);
  assert.match(html, /资料日期/);
  assert.match(html, /填写资料纠错表单/);
  assert.doesNotMatch(html, /资料核对与高级信息|文件校验值|工作表第|快照记录/);
  assert.doesNotMatch(html, /已关联民政部平台机构/);
  assert.doesNotMatch(html, /id="(?:official|registry)"|href="#(?:official|registry)"|同省同名官方来源候选|同代码登记主体候选/);
});
