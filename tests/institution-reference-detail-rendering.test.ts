import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { InstitutionReferenceDetailContent } from '../components/InstitutionReferenceDetailView';
import { aggregateReferenceRecords, loadReferenceIndex, loadReferenceManifest, loadReferenceRecordGroup } from '../lib/institution-reference-search';
import type { ReferenceDetailRecord, ReferenceManifest } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });

const manifest: ReferenceManifest = {
  schemaVersion: 1, snapshotId: 'v1-test', receivedAt: '2026-12-15', rowCount: 2,
  source: { title: '机构线索表', sha256: 'a'.repeat(64), asOf: null }, provinces: [],
};
const base: ReferenceDetailRecord = {
  id: 'qi-test-2', sourceRow: 2, name: '甲养老院', region: '甲省甲市',
  address: '甲路1号', beds: 0, creditCode: null, codeStatus: 'missing',
  sourceFields: { 地址: '甲路1号', 床位数: 0, 区县: '[]', 经度: 113, 纬度: 23 },
};
function render(records: ReferenceDetailRecord[], extra = {}) {
  const group = aggregateReferenceRecords(records);
  return renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, {
    manifest, record: group.primary, group, provinceName: '甲省', cityName: '甲市', from: null, ...extra,
  }));
}

test('detail preserves conflicting facts and limits row identifiers to evidence', () => {
  const html = render([base, { ...base, id: 'qi-test-3', sourceRow: 3, address: '乙路2号', beds: 50,
    sourceFields: { ...base.sourceFields, 地址: '乙路2号', 床位数: 50 } }]);
  const text = html.replace(/<[^>]+>/g, '');
  const ordinary = html.split('<section id="sources"')[0].replace(/<[^>]+>/g, '');
  const evidence = html.split('<section id="sources"')[1]?.replace(/<[^>]+>/g, '') ?? '';
  assert.match(ordinary, /来源记录 0 床 \/ 来源记录 50 床/);
  assert.equal((ordinary.match(/甲路1号 \/ 乙路2号/g) ?? []).length, 2);
  assert.doesNotMatch(ordinary, /来源行 [23]|原表行政区划代码|原表坐标/);
  assert.match(evidence, /来源行 2/);
  assert.match(evidence, /来源行 3/);
  assert.match(evidence, /甲路1号/);
  assert.match(evidence, /乙路2号/);
  assert.doesNotMatch(html, /href="#(?:services|reviews)"|id="(?:services|reviews)"/);
  assert.doesNotMatch(text, /原表区县（未核实）\[\]/);
});

test('unsupported reference fields are grouped and missing address remains explicitly missing', () => {
  for (const address of [null, '甲 养老院', '[已遮蔽]']) {
    const html = render([{ ...base, address, sourceFields: { ...base.sourceFields, 地址: address } }]);
    const text = html.replace(/<[^>]+>/g, '');
    assert.match(html, /<dt>详细地址<\/dt><dd>本来源未提供<\/dd>/);
    assert.match(html, /<dt>原表床位数<\/dt><dd[^>]*>0 张<\/dd>/);
    assert.match(text, /来源表未涵盖的资料/);
    assert.equal((text.match(/本来源未提供/g) ?? []).length, 2);
    assert.doesNotMatch(html, /已遮蔽|机构照片|aria-label="月费用明细"|id="registry-snapshots"/);
  }
});

test('registry errors have a recovery action and no fabricated registry facts', () => {
  const html = render([base], { registryError: 'HTTP 503', onRegistryRetry: () => {} });
  assert.match(html, /role="alert"/);
  assert.match(html, /重试工商登记信息/);
  assert.match(html, /href="#registry-snapshots"/);
  assert.doesNotMatch(html, /法定代表人|注册资本/);
});

test('requested Dongguan hospital preserves its address without inventing beds for a retained alias', async () => {
  const fetcher: typeof fetch = async input => new Response(await readFile(join(process.cwd(), 'public', String(input).replace(/^\/eldercare/, '')), 'utf8'));
  const signal = new AbortController().signal;
  const currentManifest = await loadReferenceManifest(signal, fetcher);
  const index = await loadReferenceIndex(currentManifest, 'p-ee410024807c', 'c-82a1c1f6deb7', signal, fetcher);
  const group = await loadReferenceRecordGroup(currentManifest, index, 'qi-6bc157e26959-32175', signal, fetcher);
  assert.ok(group);
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, {
    manifest: currentManifest, record: group.primary, group, provinceName: '广东省', cityName: '东莞市', from: null,
  }));
  const text = html.replace(/<[^>]+>/g, '');
  assert.match(text, /东莞市企石医院/);
  assert.match(text, /东莞市企石镇宝华路115号/);
  assert.match(html, /<dt>原表床位数<\/dt><dd[^>]*>50 张<\/dd>/);
  assert.match(text, /来源行 32157、32175/);
  assert.doesNotMatch(text, /来源记录 0 床|本条线索床位：0 张/);
  assert.doesNotMatch(text, /本来源未提供/);
  assert.doesNotMatch(html, /id="registry-snapshots"/);
});
