import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { validateProvinceHistoryOutput } from '../scripts/check-province-history-output';
import { scanPublicOutput } from '../scripts/check-public-output';
import type { ReferenceChunk, ReferenceManifest } from '../lib/institution-reference-types';
import type { ProvinceOfficialHistoryCatalog } from '../lib/province-history-types';
import type { ProvinceCatalog } from '../lib/province-types';
import allHistory from '../public/data/guangdong-official-history.v1.json';
import allSources from '../public/data/guangdong-source-records.v1.json';
import referenceManifest from '../public/data/qcc-institutions/manifest.v1.json';
import dongguanChunk from '../public/data/qcc-institutions/p-ee410024807c/c-82a1c1f6deb7/chunk-001.v1.json';

function fixture() {
  const history = structuredClone(allHistory) as ProvinceOfficialHistoryCatalog;
  history.records = history.records.filter(record => record.recordId === 'gd-src-000673');
  const source = structuredClone(allSources) as ProvinceCatalog;
  source.records = source.records.filter(record => record.id === 'gd-src-000673');
  const manifest = structuredClone(referenceManifest) as ReferenceManifest;
  const chunk = structuredClone(dongguanChunk) as ReferenceChunk;
  chunk.records = chunk.records.filter(record => history.records[0].associations.some(association => association.referenceId === record.id));
  const files = () => new Map([
    ['data/qcc-institutions/manifest.v1.json', JSON.stringify(manifest)],
    ['data/qcc-institutions/p-ee410024807c/c-82a1c1f6deb7/chunk-001.v1.json', JSON.stringify(chunk)],
  ]);
  const check = () => validateProvinceHistoryOutput(JSON.stringify(history), JSON.stringify(source), files());
  return { history, source, manifest, chunk, files, check };
}

test('public history output preserves all 781 source identities and exact code/address associations', () => {
  const files = new Map<string, string>([['data/qcc-institutions/manifest.v1.json', JSON.stringify(referenceManifest)]]);
  const province = referenceManifest.provinces.find(item => item.name === '广东省');
  assert.ok(province);
  for (const city of province.cities) {
    const directory = path.join('public/data/qcc-institutions', province.slug, city.slug);
    for (const name of readdirSync(directory).filter(name => /^chunk-\d{3}\.v1\.json$/.test(name))) {
      files.set(['data/qcc-institutions', province.slug, city.slug, name].join('/'), readFileSync(path.join(directory, name), 'utf8'));
    }
  }
  assert.equal(allHistory.records.length, 781);
  validateProvinceHistoryOutput(JSON.stringify(allHistory), JSON.stringify(allSources), files);
});

test('history output rejects stale snapshots, missing records, and changed source identities', () => {
  fixture().check();
  for (const field of ['sourceSnapshotId', 'referenceSnapshotId'] as const) {
    const value = fixture();
    value.history[field] = 'v1-0000000000000000';
    assert.throws(value.check, /版本|快照/);
  }
  for (const field of ['name', 'city', 'sourceUrl', 'sourcePublishedAt'] as const) {
    const value = fixture();
    value.history.records[0][field] = field === 'sourceUrl' ? 'https://example.gov.cn/changed' : 'changed';
    assert.throws(value.check, /身份不一致/);
  }
  const value = fixture();
  value.source.records.push({ ...value.source.records[0], id: 'gd-src-999999' });
  assert.throws(value.check, /覆盖范围/);
});

test('history output rejects missing or falsely verified code/address links and cross-province records', () => {
  const absent = fixture();
  absent.history.records[0].associations = [];
  assert.throws(absent.check, /关联不一致/);
  const falseVerified = fixture();
  falseVerified.chunk.records[0].address = '东莞市企石镇其他地址';
  falseVerified.history.records[0].associations[0] = {
    ...falseVerified.history.records[0].associations[0], status: 'verified', addressMatch: 'match',
  };
  assert.throws(falseVerified.check, /关联不一致/);
  const differentCode = fixture();
  differentCode.chunk.records[0].creditCode = '52110101MJ0189463E';
  assert.throws(differentCode.check, /关联不一致/);
  const differentProvince = fixture();
  differentProvince.chunk.records[0].sourceFields['省份'] = '北京市';
  assert.throws(differentProvince.check, /关联不一致/);
});

test('address normalization permits only whitespace and fullwidth ASCII equivalence', () => {
  const value = fixture();
  const reference = value.chunk.records.find(record => record.id === 'qi-6bc157e26959-32175');
  assert.ok(reference);
  reference.address = '东莞市　企石镇宝华路１１５号';
  value.check();
  reference.address = '企石镇宝华路115号';
  assert.throws(value.check, /关联不一致/);
  const association = value.history.records[0].associations.find(item => item.referenceId === reference.id);
  assert.ok(association);
  association.status = 'address-different';
  association.addressMatch = 'different';
  value.check();
});

test('public output scan runs history validation and rejects missing public dependencies', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'eldercare-history-output-'));
  try {
    mkdirSync(path.join(root, 'data'));
    writeFileSync(path.join(root, 'data/guangdong-official-history.v1.json'), JSON.stringify(fixture().history));
    await assert.rejects(scanPublicOutput(root), /缺少广东来源目录/);
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test('approved historical credit codes do not exempt other private markers or identifiers', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'eldercare-history-isolation-'));
  try {
    mkdirSync(path.join(root, 'data'));
    const file = path.join(root, 'data/guangdong-official-history.v1.json');
    const history = fixture().history;
    const creditCode = history.records[0].creditCode;
    assert.ok(creditCode);
    writeFileSync(file, JSON.stringify(history));
    await assert.rejects(scanPublicOutput(root, [creditCode]), /缺少广东来源目录/);
    for (const value of ['companyCreditCode', 'qy_live_abcdefghijkl', 'private-known-id']) {
      history.records[0].sourceTitle = value;
      writeFileSync(file, JSON.stringify(history));
      await assert.rejects(scanPublicOutput(root, ['private-known-id']), /私有/, value);
    }
  } finally { rmSync(root, { recursive: true, force: true }); }
});
