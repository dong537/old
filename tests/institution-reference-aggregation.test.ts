import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import {
  aggregateReferenceRecords, loadReferenceIndex, loadReferenceManifest, loadReferenceRecordGroup,
  referenceRecordGroupKey, selectPrimaryReferenceRecord,
} from '../lib/institution-reference-search';
import { REFERENCE_SOURCE_FIELD_NAMES } from '../lib/institution-reference-types';
import type { ReferenceDetailRecord, ReferenceIndex, ReferenceManifest } from '../lib/institution-reference-types';
import { sitePath } from '../lib/site-path';

const fields = Object.fromEntries(REFERENCE_SOURCE_FIELD_NAMES.map(key => [key, null]));
const base: ReferenceDetailRecord = {
  id: 'qi-test-2', sourceRow: 2, name: '甲养老院', region: '甲省甲市甲区',
  address: null, beds: 0, creditCode: null, codeStatus: 'missing', sourceFields: fields,
};

function record(overrides: Partial<ReferenceDetailRecord>): ReferenceDetailRecord {
  return { ...base, ...overrides, sourceFields: { ...fields, ...overrides.sourceFields } };
}

test('reference grouping uses name without whitespace and region, never the credit code', () => {
  assert.equal(referenceRecordGroupKey(base), referenceRecordGroupKey({ ...base, name: '甲 养\t老院' }));
  assert.notEqual(referenceRecordGroupKey(base), referenceRecordGroupKey({ ...base, region: '甲省甲市乙区' }));
  assert.notEqual(referenceRecordGroupKey(base), referenceRecordGroupKey({ ...base, name: '乙养老院' }));
  assert.throws(() => aggregateReferenceRecords([base, { ...base, name: '乙养老院' }]), /名称和地区/);
  assert.throws(() => aggregateReferenceRecords([]), /没有/);
});

test('reference primary selection ranks real address, positive beds, then credit code', () => {
  const bare = record({ id: 'qi-test-3', sourceRow: 3 });
  const credit = record({ id: 'qi-test-4', sourceRow: 4, creditCode: '52110101MJ0189463E', codeStatus: 'valid' });
  const beds = record({ id: 'qi-test-5', sourceRow: 5, beds: 50 });
  const address = record({ id: 'qi-test-6', sourceRow: 6, address: '宝华路115号' });
  assert.equal(selectPrimaryReferenceRecord([bare, credit])?.id, credit.id);
  assert.equal(selectPrimaryReferenceRecord([credit, beds])?.id, beds.id);
  assert.equal(selectPrimaryReferenceRecord([beds, address])?.id, address.id);
  assert.equal(selectPrimaryReferenceRecord([record({ sourceRow: 9 }), record({ sourceRow: 8 })])?.sourceRow, 8);
  assert.equal(selectPrimaryReferenceRecord([]), null);
});

test('reference aggregation supplements only empty fields and preserves zero and original rows', () => {
  const primary = record({
    address: '宝华路115号', sourceFields: { ...fields, '城市': '甲市', '床位数': 0 },
  });
  const supplement = record({
    id: 'qi-test-3', sourceRow: 3, name: '甲 养老院', beds: 50,
    creditCode: '52110101MJ0189463E', codeStatus: 'valid',
    sourceFields: { ...fields, '城市': '乙市', '区县': '甲区', '床位数': 50, '经度': 0 },
  });
  const originalPrimary = structuredClone(primary);
  const group = aggregateReferenceRecords([supplement, primary]);
  assert.equal(group.primary.id, primary.id);
  assert.equal(group.primary.beds, 0, 'zero is a recorded value and must not be overwritten');
  assert.equal(group.primary.creditCode, supplement.creditCode);
  assert.equal(group.primary.codeStatus, 'valid');
  assert.equal(group.primary.sourceFields['城市'], '甲市');
  assert.equal(group.primary.sourceFields['区县'], '甲区');
  assert.equal(group.primary.sourceFields['床位数'], 0);
  assert.equal(group.primary.sourceFields['经度'], 0);
  assert.deepEqual(group.sourceRows, [2, 3]);
  assert.deepEqual(group.bedVariants, [{ sourceRow: 2, value: 0 }, { sourceRow: 3, value: 50 }]);
  assert.deepEqual(primary, originalPrimary, 'merging must not mutate the source observations');
});

test('reference aggregation retains conflicting observations with their source rows', () => {
  const group = aggregateReferenceRecords([
    record({ address: '甲路1号', beds: 50 }),
    record({ id: 'qi-test-3', sourceRow: 3, address: '乙路2号', beds: 80 }),
    record({ id: 'qi-test-4', sourceRow: 4, address: '甲路1号', beds: 50 }),
  ]);
  assert.deepEqual(group.addressVariants, [
    { sourceRow: 2, value: '甲路1号' }, { sourceRow: 3, value: '乙路2号' }, { sourceRow: 4, value: '甲路1号' },
  ]);
  assert.deepEqual(group.bedVariants, [
    { sourceRow: 2, value: 50 }, { sourceRow: 3, value: 80 }, { sourceRow: 4, value: 50 },
  ]);
});

test('reference aggregation retains observations preserved by cleanup without restoring discarded addresses', () => {
  const group = aggregateReferenceRecords([record({
    sourceRow: 10758, beds: 244, address: '甲路1号', addressOriginal: '甲养老院',
    mergedFrom: [{ id: 'qi-test-10776', sourceRow: 10776, reason: 'official_verified_duplicate', beds: 498, address: '乙路2号' }],
  })]);
  assert.deepEqual(group.sourceRows, [10758, 10776]);
  assert.deepEqual(group.bedVariants, [{ sourceRow: 10758, value: 244 }, { sourceRow: 10776, value: 498 }]);
  assert.deepEqual(group.addressVariants, [{ sourceRow: 10758, value: '甲路1号' }, { sourceRow: 10776, value: '乙路2号' }]);
  assert.equal(group.records.length, 1, 'cleanup evidence must not be invented into a complete source record');
});

test('reference addresses reject institution names, redaction markers and contacts', () => {
  for (const address of ['甲养老院', '甲 养老院', '[已遮蔽]', '［已遮蔽］', '联系13800000000', 'office@example.com']) {
    const bad = record({ address, sourceFields: { ...fields, '地址': address } });
    const group = aggregateReferenceRecords([bad]);
    assert.equal(group.primary.address, null, address);
    assert.deepEqual(group.addressVariants, [], address);
  }
  const rawOnly = record({ sourceFields: { ...fields, '地址': '甲养老院' } });
  assert.equal(aggregateReferenceRecords([rawOnly]).primary.address, null);
  for (const addressStatus of ['fragment', 'misaligned'] as const) {
    assert.equal(aggregateReferenceRecords([record({ address: '三组', addressStatus })]).primary.address, null);
  }
});

test('reference group loader reads matching records across chunks and accepts original noncontiguous source rows', async () => {
  const manifest: ReferenceManifest = {
    schemaVersion: 1, snapshotId: 'v1-test', receivedAt: '2026-12-15', rowCount: 3,
    source: { title: '来源表', sha256: 'a'.repeat(64), asOf: null },
    provinces: [{ slug: 'p-test', name: '甲省', count: 3, cities: [
      { slug: 'c-test', name: '甲市', count: 3, indexPath: 'p-test/c-test/index.v1.json' },
    ] }],
  };
  const details = [
    record({ id: 'qi-test-41954', sourceRow: 41954 }),
    record({ id: 'qi-test-41955', sourceRow: 41955, name: '甲 养老院', address: '宝华路115号', beds: 50 }),
    record({ id: 'qi-test-41956', sourceRow: 41956, name: '乙养老院' }),
  ];
  const index: ReferenceIndex = {
    schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug: 'p-test', citySlug: 'c-test',
    records: details.map((detail, at) => ({
      id: detail.id, sourceRow: detail.sourceRow, name: detail.name, region: detail.region,
      address: detail.address, beds: detail.beds, chunk: `chunk-00${at + 1}.v1.json`,
    })),
  };
  const root = '/data/qcc-institutions/p-test/c-test/';
  const files = new Map<string, unknown>([
    [sitePath(root + 'index.v1.json'), index],
    ...details.map((detail, at): [string, unknown] => [sitePath(root + `chunk-00${at + 1}.v1.json`), {
      schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug: 'p-test', citySlug: 'c-test', records: [detail],
    }]),
  ]);
  const requests: string[] = [];
  const fetcher = (async (input: RequestInfo | URL) => {
    const path = String(input);
    requests.push(path);
    return files.has(path) ? new Response(JSON.stringify(files.get(path))) : new Response('missing', { status: 404 });
  }) as typeof fetch;
  const signal = new AbortController().signal;
  const loadedIndex = await loadReferenceIndex(manifest, 'p-test', 'c-test', signal, fetcher);
  const group = await loadReferenceRecordGroup(manifest, loadedIndex, details[0].id, signal, fetcher);
  assert.ok(group);
  assert.equal(group.primary.id, details[1].id);
  assert.equal(group.primary.address, '宝华路115号');
  assert.equal(group.primary.beds, 50);
  assert.deepEqual(group.sourceRows, [41954, 41955]);
  assert.deepEqual(requests, [sitePath(root + 'index.v1.json'), sitePath(root + 'chunk-001.v1.json'), sitePath(root + 'chunk-002.v1.json')]);
  assert.equal(await loadReferenceRecordGroup(manifest, loadedIndex, 'qi-missing', signal, fetcher), null);
  files.delete(sitePath(root + 'chunk-002.v1.json'));
  await assert.rejects(loadReferenceRecordGroup(manifest, loadedIndex, details[0].id, signal, fetcher), /HTTP 404/,
    'a failed group member must not silently produce a partial merged record');
});

test('cleaned Dongguan snapshot renders the actual Qishi Hospital address and fifty beds', async () => {
  const prefix = sitePath('/data/qcc-institutions/');
  const fetcher = (async (input: RequestInfo | URL) => {
    const path = String(input);
    assert.ok(path.startsWith(prefix));
    return new Response(readFileSync(join(process.cwd(), 'public/data/qcc-institutions', path.slice(prefix.length))));
  }) as typeof fetch;
  const signal = new AbortController().signal;
  const manifest = await loadReferenceManifest(signal, fetcher);
  const index = await loadReferenceIndex(manifest, 'p-ee410024807c', 'c-82a1c1f6deb7', signal, fetcher);
  const group = await loadReferenceRecordGroup(manifest, index, 'qi-6bc157e26959-32175', signal, fetcher);
  assert.ok(group);
  assert.equal(group.primary.name, '东莞市企石医院');
  assert.equal(group.primary.address, '东莞市企石镇宝华路115号');
  assert.equal(group.primary.beds, 50);
});
