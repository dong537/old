import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { InstitutionRegistrySnapshotFacts } from '../components/InstitutionRegistrySnapshotFacts';
import { loadReferenceRegistrySnapshots } from '../lib/institution-reference-registry';
import type { ReferenceRegistrySnapshot } from '../lib/institution-reference-registry';
import type { ReferenceDetailRecord, ReferenceIndex, ReferenceManifest } from '../lib/institution-reference-types';
import type { InstitutionRegistryCityLinks, InstitutionRegistryTarget } from '../lib/institution-registry-types';
import type { QccDetailRecord } from '../lib/qcc-types';
import { QCC_SOURCE_FIELD_NAMES } from '../lib/qcc-types';
import { sitePath } from '../lib/site-path';
import { findReferenceRecord, loadReferenceChunk, loadReferenceIndex, loadReferenceManifest } from '../lib/institution-reference-search';

Object.assign(globalThis, { React });

const p = 'p-aaaaaaaaaaaa';
const c = 'c-bbbbbbbbbbbb';
const refId = 'qi-aaaaaaaaaaaa-2';
const signal = new AbortController().signal;
const reference: ReferenceDetailRecord = {
  id: refId, sourceRow: 2, name: '甲养老院', region: '广东省广州市', address: null,
  beds: 0, creditCode: '91441900MA4WJE2B8X', codeStatus: 'valid', sourceFields: {},
};
const manifest: ReferenceManifest = {
  schemaVersion: 1, snapshotId: 'v1-reference', receivedAt: '2026-11-17', rowCount: 1,
  source: { title: '来源线索', sha256: 'a'.repeat(64), asOf: null },
  provinces: [{ slug: p, name: '广东省', count: 1, cities: [
    { slug: c, name: '广州市', count: 1, indexPath: `${p}/${c}/index.v1.json` },
  ] }],
};
const index: ReferenceIndex = {
  schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug: p, citySlug: c,
  records: [{ id: refId, sourceRow: 2, name: reference.name, region: reference.region,
    address: null, beds: 0, chunk: 'chunk-001.v1.json' }],
};
const guangdongTarget: InstitutionRegistryTarget = {
  kind: 'guangdongRegistry', id: 'gd-qcc-' + 'd'.repeat(20), provinceSlug: null, citySlug: null,
  province: '广东省', city: '广州', name: '甲养老服务有限公司',
};
const nationalTarget: InstitutionRegistryTarget = {
  kind: 'nationalRegistry', id: 'qcc-n-' + 'e'.repeat(20), provinceSlug: p, citySlug: c,
  province: '广东省', city: '广州', name: '甲养老服务有限公司',
};
const registry: QccDetailRecord = {
  id: guangdongTarget.id, rowNumber: 2, name: guangdongTarget.name, city: '广州', district: null,
  subjectType: '有限责任公司', registrationStatus: '存续', creditCode: reference.creditCode,
  codeValidity: 'valid', legalRepresentative: '张某', establishedAt: null, registeredCapital: '100万元',
  organizationCode: null, registrationNo: null, taxId: null, businessTerm: '长期', insuredPersons: null,
  insuredYear: null, nationalIndustry: null, address: null, mailingAddress: null, businessScope: '养老服务',
  formerName: null, englishName: null, companySize: null,
  sourceFields: Object.fromEntries(QCC_SOURCE_FIELD_NAMES.map(field => [field, null])),
};
const cityPath = `/data/qcc-institution-registry-links/${p}/${c}/links.v1.json`;
const guangdongChunkPath = '/data/qcc/chunk-001.v1.json';
const nationalChunkPath = `/data/qcc-national/${p}/${c}/chunk-001.v1.json`;

function fixture(target: InstitutionRegistryTarget) {
  const cityLinks: InstitutionRegistryCityLinks = {
    schemaVersion: 1, snapshotId: 'v1-links', referenceSnapshotId: manifest.snapshotId,
    provinceSlug: p, citySlug: c, links: [{ referenceId: refId, target }],
  };
  const files: Record<string, unknown> = {
    '/data/qcc-institution-registry-links/manifest.v1.json': {
      schemaVersion: 1, snapshotId: 'v1-links', referenceSnapshotId: manifest.snapshotId,
      nationalSnapshotId: 'v1-national', guangdongSnapshotId: 'v1-guangdong', referenceRowCount: 1,
      eligibleReferenceCount: 1, uniqueCodeHitCount: 1, linkedReferenceCount: 1, crossProvinceHitCount: 0,
      ambiguousReferenceCount: 0, regionCount: 1,
    },
    [cityPath]: cityLinks,
    '/data/qcc/index.v1.json': {
      schemaVersion: 1, snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', sourceSha256: 'a'.repeat(64),
      records: [{ ...registry, chunk: 'chunk-001.v1.json' }],
    },
    [guangdongChunkPath]: { schemaVersion: 1, snapshotId: 'v1-guangdong', records: [registry] },
    '/data/qcc-national/manifest.v1.json': {
      schemaVersion: 1, snapshotId: 'v1-national', exportedAt: '2026-11-17', rowCount: 1,
      sourceFiles: [{ id: 'source-1', filename: 'registry.xlsx', sha256: 'a'.repeat(64), rowCount: 1 }],
      provinces: [{ slug: p, name: '广东省', count: 1, cities: [
        { slug: c, name: '广州', count: 1, indexPath: `${p}/${c}/index.v1.json` },
      ] }],
    },
    [`/data/qcc-national/${p}/${c}/index.v1.json`]: {
      schemaVersion: 1, snapshotId: 'v1-national', provinceSlug: p, citySlug: c,
      records: [{ ...registry, id: nationalTarget.id, province: '广东省', sourceId: 'source-1', chunk: 'chunk-001.v1.json' }],
    },
    [nationalChunkPath]: {
      schemaVersion: 1, snapshotId: 'v1-national', provinceSlug: p, citySlug: c,
      records: [{ ...registry, id: nationalTarget.id, province: '广东省', sourceId: 'source-1' }],
    },
  };
  const requested: string[] = [];
  const fetcher = (async (input: RequestInfo | URL) => {
    const path = String(input);
    requested.push(path);
    const entry = Object.entries(files).find(([key]) => sitePath(key) === path);
    return entry ? new Response(JSON.stringify(entry[1])) : new Response('missing', { status: 404 });
  }) as typeof fetch;
  return { files, cityLinks, requested, fetcher };
}

test('reference registry detail reads explicit Guangdong and national targets with snapshot provenance', async () => {
  for (const target of [guangdongTarget, nationalTarget]) {
    const { fetcher, requested } = fixture(target);
    const items = await loadReferenceRegistrySnapshots(manifest, index, [reference], signal, fetcher);
    assert.equal(items.length, 1);
    assert.equal(items[0].record.id, target.id);
    assert.equal(items[0].record.legalRepresentative, '张某');
    assert.equal(items[0].snapshotId, target.kind === 'nationalRegistry' ? 'v1-national' : 'v1-guangdong');
    assert.deepEqual(items[0].referenceIds, [refId]);
    assert.deepEqual(items[0].sourceRows, [2]);
    assert.ok(requested.includes(sitePath(target.kind === 'nationalRegistry' ? nationalChunkPath : guangdongChunkPath)));
    assert.equal(requested.filter(request => request === sitePath('/data/qcc-national/manifest.v1.json')).length, 1);
    assert.equal(
      requested.filter(request => request === sitePath('/data/qcc/index.v1.json')).length,
      target.kind === 'guangdongRegistry' ? 1 : 0,
    );
  }
});

test('unlinked references produce no registry block and never request detail chunks', async () => {
  const { fetcher, requested } = fixture(guangdongTarget);
  const items = await loadReferenceRegistrySnapshots(manifest, index,
    [{ ...reference, id: 'qi-aaaaaaaaaaaa-3' }], signal, fetcher);
  assert.deepEqual(items, []);
  assert.ok(!requested.some(path => path.includes('chunk-')));
  assert.equal(renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts, { items })), '');
});

test('redirect aliases and canonical links resolve once and retain the associated source row', async () => {
  const { files, cityLinks, fetcher } = fixture(guangdongTarget);
  const alias = 'qi-aaaaaaaaaaaa-3';
  cityLinks.links.push({ referenceId: refId, redirectedFrom: alias, target: guangdongTarget });
  Object.assign(files['/data/qcc-institution-registry-links/manifest.v1.json'] as object,
    { referenceRowCount: 2, eligibleReferenceCount: 2, uniqueCodeHitCount: 2, linkedReferenceCount: 2 });
  const canonical = await loadReferenceRegistrySnapshots(manifest, index, [reference], signal, fetcher);
  assert.equal(canonical.length, 1);
  assert.deepEqual(canonical[0].sourceRows, [2]);
  const redirected = await loadReferenceRegistrySnapshots(manifest, index,
    [{ ...reference, id: alias, sourceRow: 3 }], signal, fetcher);
  assert.deepEqual(redirected[0].referenceIds, [alias]);
  assert.deepEqual(redirected[0].sourceRows, [3]);
});

test('registry enrichment rejects code, target and detail snapshot mismatches', async () => {
  const wrongCode = fixture(guangdongTarget);
  await assert.rejects(loadReferenceRegistrySnapshots(manifest, index,
    [{ ...reference, creditCode: '91441900MA4WJE2B8Y' }], signal, wrongCode.fetcher), /信用代码/);
  const wrongName = fixture(guangdongTarget);
  wrongName.files[guangdongChunkPath] = { schemaVersion: 1, snapshotId: 'v1-guangdong', records: [{ ...registry, name: '其他主体' }] };
  await assert.rejects(loadReferenceRegistrySnapshots(manifest, index, [reference], signal, wrongName.fetcher), /目标/);
  const stale = fixture(guangdongTarget);
  stale.files[guangdongChunkPath] = { schemaVersion: 1, snapshotId: 'v1-stale', records: [registry] };
  await assert.rejects(loadReferenceRegistrySnapshots(manifest, index, [reference], signal, stale.fetcher), /索引/);
});

test('registry facts render existing values and provenance while omitting absent fields', () => {
  const item: ReferenceRegistrySnapshot = {
    target: guangdongTarget, record: registry, snapshotId: 'v1-guangdong', exportedAt: '2026-11-17',
    referenceIds: [refId], sourceRows: [2],
  };
  const html = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts, { items: [item] }));
  const text = html.replace(/<[^>]+>/g, '');
  for (const value of ['关联工商登记信息', '张某', '100万元', '存续', '养老服务', '有限责任公司', '长期',
    '快照ID v1-guangdong', '同一统一社会信用代码关联', '非官方备案证明', '对应来源行 2']) assert.ok(text.includes(value), value);
  assert.doesNotMatch(text, /本来源未提供|成立日期|曾用名/);
  assert.ok(html.includes('href="' + sitePath('/guangdong/zhuti/detail/?id=' + guangdongTarget.id) + '"'));
});

test('registry source fields preserve invalid address cells without presenting them as addresses', () => {
  for (const address of ['广州市海珠区甲路1号', registry.name, '[已遮蔽]']) {
    const item: ReferenceRegistrySnapshot = {
      target: guangdongTarget, record: { ...registry, address, mailingAddress: address,
        sourceFields: { ...registry.sourceFields, 注册地址: address, 通信地址: address } },
      snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', referenceIds: [refId], sourceRows: [2],
    };
    const text = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts,
      { items: [item] })).replace(/<[^>]+>/g, '');
    if (address === '广州市海珠区甲路1号') {
      assert.ok(text.includes('注册地址' + address));
      assert.ok(text.includes('通信地址' + address));
    } else if (address === registry.name) {
      assert.match(text, /注册地址（企查查原始值，未作为地址采信）/);
      assert.match(text, /通信地址（企查查原始值，未作为地址采信）/);
      assert.ok(text.includes(address));
    } else {
      assert.match(text, /注册地址（来源已遮蔽）/);
      assert.match(text, /通信地址（来源已遮蔽）/);
      assert.match(text, /\[已遮蔽\]/);
    }
  }
});

test('registry facts retain every nonempty source field including numeric zero', () => {
  const sourceFields = Object.fromEntries(QCC_SOURCE_FIELD_NAMES.map(label => [label, '原始值' + label]));
  sourceFields['注册地址'] = '广州市海珠区甲路1号';
  sourceFields['通信地址'] = '广州市海珠区乙路2号';
  const item: ReferenceRegistrySnapshot = {
    target: guangdongTarget, record: { ...registry, sourceFields: { ...sourceFields, '参保人数': 0 } },
    snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', referenceIds: [refId], sourceRows: [2],
  };
  const text = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts,
    { items: [item] })).replace(/<[^>]+>/g, '');
  for (const [label, value] of Object.entries(item.record.sourceFields)) {
    assert.ok(text.includes(label), label);
    const expectedValue = ['有效手机号', '更多电话', '邮箱'].includes(label) ? '[已遮蔽]' : String(value);
    assert.ok(text.includes(expectedValue), label + ' value');
  }
  assert.match(text, /参保人数0/);
});

test('registry source fields preserve dash placeholders while retaining recorded zero', () => {
  const item: ReferenceRegistrySnapshot = {
    target: guangdongTarget,
    record: {
      ...registry,
      establishedAt: '-',
      insuredPersons: '0',
      sourceFields: {
        ...registry.sourceFields,
        '成立日期': '-',
        '注册地址邮编': '-',
        '国标行业门类': '-',
        '参保人数': 0,
      },
    },
    snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', referenceIds: [refId], sourceRows: [2],
  };
  const text = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts, { items: [item] }))
    .replace(/<[^>]+>/g, '');
  assert.match(text, /成立日期-/);
  assert.match(text, /注册地址邮编-/);
  assert.match(text, /国标行业门类-/);
  assert.match(text, /参保人数0/);
});

test('registry facts deduplicate equal fields and retain conflicting raw and normalized values', () => {
  const item: ReferenceRegistrySnapshot = {
    target: guangdongTarget,
    record: { ...registry, sourceFields: { ...registry.sourceFields, '登记状态': '存续', '法定代表人': '李某' } },
    snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', referenceIds: [refId], sourceRows: [2],
  };
  const text = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts,
    { items: [item] })).replace(/<[^>]+>/g, '');
  assert.equal(text.match(/登记状态/g)?.length, 2);
  assert.ok(text.includes('登记状态（原始字段，与整理字段一致）存续'));
  assert.ok(text.includes('法定代表人（整理字段）张某'));
  assert.ok(text.includes('法定代表人（原始字段）李某'));
});

test('registry source fields mark pseudo addresses and retain redaction markers without discarding other fields', () => {
  for (const address of [registry.name, '[已遮蔽]', '13800138000', 'test@example.com']) {
    const item: ReferenceRegistrySnapshot = {
      target: guangdongTarget,
      record: { ...registry, sourceFields: { ...registry.sourceFields, '注册地址': address,
        '通信地址': address, '更多电话': '[已遮蔽]', '企业简介': '提供养老服务' } },
      snapshotId: 'v1-guangdong', exportedAt: '2026-11-17', referenceIds: [refId], sourceRows: [2],
    };
    const text = renderToStaticMarkup(React.createElement(InstitutionRegistrySnapshotFacts,
      { items: [item] })).replace(/<[^>]+>/g, '');
    assert.match(text, /注册地址（来源已遮蔽）|注册地址（企查查原始值，未作为地址采信）/);
    assert.match(text, /通信地址（来源已遮蔽）|通信地址（企查查原始值，未作为地址采信）/);
    assert.match(text, /更多电话\[已遮蔽\]/);
    assert.doesNotMatch(text, /13800138000|test@example\.com/);
    assert.ok(text.includes('企业简介提供养老服务'));
  }
});

test('real reference snapshots resolve a Guangdong target, a redirected national target and an unlinked hospital', async () => {
  const publicRoot = join(process.cwd(), 'public');
  const prefix = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH ?? '';
  const fetcher = (async (input: RequestInfo | URL) => {
    const path = String(input);
    assert.ok(path.startsWith(prefix + '/data/'));
    return new Response(readFileSync(join(publicRoot, path.slice(prefix.length + 1))));
  }) as typeof fetch;
  const sourceManifest = await loadReferenceManifest(signal, fetcher);
  for (const sample of [
    { province: 'p-ee410024807c', city: 'c-82a1c1f6deb7', id: 'qi-6bc157e26959-32158', target: 'gd-qcc-5fde2f8643c49af27bd7' },
    { province: 'p-2e9414cac2ca', city: 'c-e8be3ae868e3', id: 'qi-6bc157e26959-10758', target: 'qcc-n-ed362e29c3497aa19dd4' },
    { province: 'p-ee410024807c', city: 'c-82a1c1f6deb7', id: 'qi-6bc157e26959-32175', target: null },
  ]) {
    const sourceIndex = await loadReferenceIndex(sourceManifest, sample.province, sample.city, signal, fetcher);
    const indexed = findReferenceRecord(sourceIndex.records, sample.id);
    assert.ok(indexed);
    const chunk = await loadReferenceChunk(sourceManifest, sourceIndex, indexed.chunk, signal, fetcher);
    const record = chunk.records.find(item => item.id === sample.id);
    assert.ok(record);
    const items = await loadReferenceRegistrySnapshots(sourceManifest, sourceIndex, [record], signal, fetcher);
    assert.deepEqual(items.map(item => item.record.id), sample.target ? [sample.target] : []);
    for (const item of items) {
      assert.equal(item.record.creditCode, record.creditCode);
      assert.deepEqual(item.sourceRows, [record.sourceRow, ...(record.mergedFrom ?? []).map(alias => alias.sourceRow)].sort((a, b) => a - b));
    }
  }
});
