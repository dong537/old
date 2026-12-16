import assert from 'node:assert/strict';
import test from 'node:test';
import { findProvinceOfficialHistoryAssociations, findProvinceOfficialHistoryGroupAssociations, isProvinceOfficialHistoryCatalog, loadProvinceOfficialHistory } from '../lib/province-history';
import { provinceOfficialHistory } from '../lib/province-public';
import type { ProvinceHistoryAssociation } from '../lib/province-history-types';

const retainedAliasAssociation: ProvinceHistoryAssociation = {
  referenceId: 'qi-6bc157e26959-32157',
  status: 'address-unavailable',
  creditCodeMatch: 'match',
  addressMatch: 'reference-missing',
};

test('official history is versioned, source-bound, and preserves published zero values', () => {
  assert.ok(isProvinceOfficialHistoryCatalog(provinceOfficialHistory));
  const matches = findProvinceOfficialHistoryAssociations(provinceOfficialHistory, 'qi-6bc157e26959-32175');
  assert.equal(matches.length, 1);
  assert.equal(matches[0].record.recordId, 'gd-src-000673');
  assert.equal(matches[0].record.vacantBeds, 0);
  assert.equal(matches[0].record.totalBeds, 50);
  assert.equal(matches[0].association.status, 'verified');
  assert.deepEqual(findProvinceOfficialHistoryAssociations(provinceOfficialHistory, 'missing'), []);
});

test('official history group prefers a canonical association over its retained merged alias', () => {
  const historical = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(historical);
  const catalog = { ...provinceOfficialHistory, records: [{
    ...historical,
    associations: [...historical.associations, retainedAliasAssociation],
  }] };
  const sources = [
    { referenceId: 'qi-6bc157e26959-32157', sourceRow: 32157, creditCode: '12441900457229665F', beds: null, mergedAlias: true },
    { referenceId: 'qi-6bc157e26959-32175', sourceRow: 32175, creditCode: '12441900457229665F', beds: 50, mergedAlias: false },
  ];
  const matches = findProvinceOfficialHistoryGroupAssociations(catalog, sources);
  assert.equal(matches.length, 1);
  assert.equal(matches[0].referenceId, 'qi-6bc157e26959-32175');
  assert.equal(matches[0].sourceRow, 32175);
  assert.equal(matches[0].association.status, 'verified');
  assert.equal(matches[0].sourceBedsValue, 50);
  assert.equal(matches[0].mergedAlias, false);
});

test('official history can resolve an explicit merged alias without assigning the current row beds', () => {
  const historical = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(historical);
  const catalog = { ...provinceOfficialHistory, records: [{
    ...historical,
    associations: [retainedAliasAssociation],
  }] };
  const matches = findProvinceOfficialHistoryGroupAssociations(catalog, [
    { referenceId: 'qi-6bc157e26959-32157', sourceRow: 32157, creditCode: '12441900457229665F', beds: null, mergedAlias: true },
  ]);
  assert.equal(matches.length, 1);
  assert.equal(matches[0].referenceId, 'qi-6bc157e26959-32157');
  assert.equal(matches[0].sourceRow, 32157);
  assert.equal(matches[0].association.status, 'address-unavailable');
  assert.equal(matches[0].sourceBedsValue, null);
  assert.equal(matches[0].mergedAlias, true);
  assert.deepEqual(findProvinceOfficialHistoryGroupAssociations(catalog, [
    { referenceId: 'qi-6bc157e26959-32157', sourceRow: 32157, creditCode: 'different-code', beds: 0, mergedAlias: true },
  ]), []);
});

test('history loading uses the configured base path and rejects failed or invalid projections', async () => {
  const signal = new AbortController().signal;
  const requested: string[] = [];
  const previous = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const loaded = await loadProvinceOfficialHistory(signal, (async (url) => {
      requested.push(String(url));
      return new Response(JSON.stringify(provinceOfficialHistory), { status: 200 });
    }) as typeof fetch);
    assert.equal(loaded.sourceSnapshotId, provinceOfficialHistory.sourceSnapshotId);
    assert.deepEqual(requested, ['/eldercare/data/guangdong-official-history.v1.json']);
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
    else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previous;
  }
  await assert.rejects(loadProvinceOfficialHistory(signal, (async () => new Response('', { status: 404 })) as typeof fetch), /HTTP 404/);
  await assert.rejects(loadProvinceOfficialHistory(signal, (async () => new Response(JSON.stringify({ ...provinceOfficialHistory, records: [] }))) as typeof fetch), /格式无效/);
});

test('history validation rejects duplicate identities and false verified associations', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  assert.equal(isProvinceOfficialHistoryCatalog({ ...provinceOfficialHistory, records: [record, record] }), false);
  assert.equal(isProvinceOfficialHistoryCatalog({
    ...provinceOfficialHistory,
    records: [{ ...record, totalBeds: -1 }],
  }), false);
  assert.equal(isProvinceOfficialHistoryCatalog({
    ...provinceOfficialHistory,
    records: [{ ...record, associations: [{ ...record.associations[0], status: 'verified', addressMatch: 'reference-missing' }] }],
  }), false);
});

test('published building area supports finite decimals and zero without accepting invalid measurements', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  for (const buildingAreaSquareMeters of [null, 0, 123.45]) {
    assert.equal(isProvinceOfficialHistoryCatalog({
      ...provinceOfficialHistory,
      records: [{ ...record, buildingAreaSquareMeters }],
    }), true);
  }
  for (const buildingAreaSquareMeters of [-1, Infinity, NaN, '123.45', undefined]) {
    assert.equal(isProvinceOfficialHistoryCatalog({
      ...provinceOfficialHistory,
      records: [{ ...record, buildingAreaSquareMeters }],
    }), false);
  }
});

test('history schema rejects extra, missing, and duplicated association fields', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  const catalog = { ...provinceOfficialHistory, records: [record] };
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, phone: 'unexpected' }), false);
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [{ ...record, contact: 'unexpected' }] }), false);
  const { sourceRow: _row, ...missingField } = record;
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [missingField] }), false);
  const association = record.associations[0];
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [{ ...record, associations: [{ ...association, nameMatch: true }] }] }), false);
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [{ ...record, associations: [association, association] }] }), false);
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [{ ...record, creditCode: null }] }), false);
});

test('history is bound to source snapshots and public source URLs', async () => {
  const record = provinceOfficialHistory.records[0];
  const catalog = { ...provinceOfficialHistory, records: [record] };
  for (const sourceUrl of ['https://user:password@example.gov.cn/source', 'file:///private/source', 'javascript:void(0)', 'not-a-url']) {
    assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, records: [{ ...record, sourceUrl }] }), false);
  }
  assert.equal(isProvinceOfficialHistoryCatalog({ ...catalog, snapshotId: 'v1-0000000000000000-official-history' }), false);
  assert.equal(isProvinceOfficialHistoryCatalog(catalog, { sourceSnapshotId: 'v1-0000000000000000' }), false);
  assert.equal(isProvinceOfficialHistoryCatalog(catalog, { referenceSnapshotId: 'v1-0000000000000000' }), false);
  await assert.rejects(loadProvinceOfficialHistory(new AbortController().signal,
    (async () => new Response(JSON.stringify(catalog))) as typeof fetch,
    { referenceSnapshotId: 'v1-0000000000000000' }), /快照不一致/);
});
