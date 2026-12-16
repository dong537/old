import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { validateInstitutionRegistryLinks, type InstitutionReferenceHistoricalCodeLock } from '../scripts/check-qcc-institution-registry-links-output';

const p = 'p-aaaaaaaaaaaa';
const c = 'c-bbbbbbbbbbbb';
const np = 'p-cccccccccccc';
const nc = 'c-dddddddddddd';
const refId = 'qi-aaaaaaaaaaaa-2';
const targetId = 'qcc-n-' + 'e'.repeat(20);
const alphabet = '0123456789ABCDEFGHJKLMNPQRTUWXY';
const weights = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];
function code(prefix: string): string {
  const total = [...prefix].reduce((sum, char, at) => sum + alphabet.indexOf(char) * weights[at], 0);
  return prefix + alphabet[(31 - total % 31) % 31];
}
const creditCode = code('91440101MA0000001');
const alternateCode = code('91440101MA0000002');
function file(value: unknown): string { return JSON.stringify(value); }

function fixture() {
  const reference = new Map<string, string>();
  const nationalIndexes = new Map<string, { snapshotId: string; provinceSlug: string; citySlug: string; records: { id: string; name: string; province: string; city: string; chunk: string }[] }>();
  const nationalChunks = new Map<string, { snapshotId: string; provinceSlug: string; citySlug: string; records: { id: string; name: string; province: string; city: string; creditCode: string | null; codeValidity: string | null }[] }>();
  const guangdong = new Map<string, string>();
  const links = new Map<string, string>();
  const referenceManifest = { schemaVersion: 1, snapshotId: 'v1-ref', rowCount: 1, provinces: [
    { slug: p, name: '广东省', count: 1, cities: [{ slug: c, name: '广州市', count: 1, indexPath: `${p}/${c}/index.v1.json` }] },
  ], source: { sha256: 'a'.repeat(64) } };
  const sourceLock = { schemaVersion: 1 as const, filename: '养老机构信息.xlsx', sha256: 'a'.repeat(64), bytes: 100, rowCount: 1 };
  const nationalManifest = { schemaVersion: 1, snapshotId: 'v1-national', rowCount: 1, provinces: [
    { slug: np, name: '广东省', count: 1, cities: [{ slug: nc, name: '广州', count: 1, indexPath: `${np}/${nc}/index.v1.json` }] },
  ] };
  const basis = { schemaVersion: 1, referenceSnapshotId: 'v1-ref', nationalSnapshotId: 'v1-national', guangdongSnapshotId: 'v1-guangdong' };
  const snapshotId = 'v1-' + createHash('sha256').update(JSON.stringify(basis) + '\n').digest('hex').slice(0, 16);
  const manifest = { ...basis, snapshotId, referenceRowCount: 1, eligibleReferenceCount: 1, uniqueCodeHitCount: 1, linkedReferenceCount: 1, crossProvinceHitCount: 0, ambiguousReferenceCount: 0, regionCount: 1 };
  const link = { referenceId: refId, target: { kind: 'nationalRegistry', id: targetId, provinceSlug: np, citySlug: nc, province: '广东省', city: '广州', name: '登记主体甲' } };
  const cityFile = { schemaVersion: 1, snapshotId, referenceSnapshotId: 'v1-ref', provinceSlug: p, citySlug: c, links: [link] };
  const linkPath = `data/qcc-institution-registry-links/${p}/${c}/links.v1.json`;
  reference.set('data/qcc-institutions/manifest.v1.json', file(referenceManifest));
  reference.set(`data/qcc-institutions/${p}/${c}/index.v1.json`, file({ schemaVersion: 1, snapshotId: 'v1-ref', provinceSlug: p, citySlug: c, records: [
    { id: refId, name: '养老机构甲', sourceRow: 2, region: '广东省广州市', address: null, beds: 0, chunk: 'chunk-001.v1.json' },
  ] }));
  reference.set(`data/qcc-institutions/${p}/${c}/chunk-001.v1.json`, file({ schemaVersion: 1, snapshotId: 'v1-ref', provinceSlug: p, citySlug: c, records: [
    { id: refId, name: '养老机构甲', sourceRow: 2, region: '广东省广州市', address: null, beds: 0, creditCode, codeStatus: 'valid' },
  ] }));
  nationalIndexes.set(`data/qcc-national/${np}/${nc}/index.v1.json`, { snapshotId: 'v1-national', provinceSlug: np, citySlug: nc, records: [
    { id: targetId, name: '登记主体甲', province: '广东省', city: '广州', chunk: 'chunk-001.v1.json' },
  ] });
  nationalChunks.set(`data/qcc-national/${np}/${nc}/chunk-001.v1.json`, { snapshotId: 'v1-national', provinceSlug: np, citySlug: nc, records: [
    { id: targetId, name: '登记主体甲', province: '广东省', city: '广州', creditCode, codeValidity: 'valid' },
  ] });
  guangdong.set('data/qcc/index.v1.json', file({ schemaVersion: 1, snapshotId: 'v1-guangdong', records: [] }));
  links.set('data/qcc-institution-registry-links/manifest.v1.json', file(manifest));
  links.set(linkPath, file(cityFile));
  const check = (historicalCodeLock?: InstitutionReferenceHistoricalCodeLock) => validateInstitutionRegistryLinks(links, reference, nationalManifest, nationalIndexes, nationalChunks, guangdong, sourceLock, historicalCodeLock);
  const save = () => { links.set('data/qcc-institution-registry-links/manifest.v1.json', file(manifest)); links.set(linkPath, file(cityFile)); };
  return { check, links, manifest, link, cityFile, linkPath, save, nationalChunks, reference, sourceLock };
}

function historicalLock(records: InstitutionReferenceHistoricalCodeLock['records']): InstitutionReferenceHistoricalCodeLock {
  return { schemaVersion: 1, sourceSha256: 'a'.repeat(64), sourceRowCount: 2,
    evidence: { filename: '养老机构信息.xlsx', parser: 'scripts/build-qcc-institutions.py#code_status', verifiedAt: '2026-12-16' },
    records, recordsSha256: createHash('sha256').update(JSON.stringify(records) + '\n').digest('hex') };
}

function mergedFixture(retainCode = true) {
  const files = fixture();
  const chunkPath = `data/qcc-institutions/${p}/${c}/chunk-001.v1.json`;
  const chunk = JSON.parse(files.reference.get(chunkPath)!) as { records: Record<string, unknown>[] };
  const aliasId = 'qi-aaaaaaaaaaaa-3';
  const alias = { id: aliasId, sourceRow: 3, reason: 'official_verified_duplicate', ...(retainCode ? { creditCode } : {}) };
  const detail = chunk.records[0];
  detail.mergedFrom = [alias];
  files.reference.set(chunkPath, file(chunk));
  files.sourceLock.rowCount = 2;
  files.manifest.referenceRowCount = 2;
  files.manifest.eligibleReferenceCount = 2;
  files.manifest.uniqueCodeHitCount = 2;
  files.manifest.linkedReferenceCount = 2;
  const redirected = { ...files.link, redirectedFrom: aliasId };
  files.cityFile.links.push(redirected);
  files.save();
  return { ...files, chunkPath, chunk, detail, alias, aliasId, redirected,
    saveReference: () => files.reference.set(chunkPath, file(chunk)) };
}

test('published code links resolve to the same-province registry detail', () => {
  assert.doesNotThrow(fixture().check);
});

test('code links reject a changed target code and a nonexistent target', () => {
  const files = fixture();
  files.nationalChunks.get(`data/qcc-national/${np}/${nc}/chunk-001.v1.json`)!.records[0].creditCode = alternateCode;
  assert.throws(files.check, /代码|匹配/);
  files.nationalChunks.get(`data/qcc-national/${np}/${nc}/chunk-001.v1.json`)!.records[0].creditCode = creditCode;
  files.link.target.id = 'qcc-n-' + 'f'.repeat(20); files.save();
  assert.throws(files.check, /目标|匹配/);
});

test('code links reject changed routes, missing links and extra fields', () => {
  const files = fixture();
  files.link.target.citySlug = 'c-' + 'f'.repeat(12); files.save();
  assert.throws(files.check, /地区|目标|匹配/);
  files.link.target.citySlug = nc; files.cityFile.links = []; files.save();
  assert.throws(files.check, /链接|关联|计数|缺失/);
  files.cityFile.links = [files.link]; Object.assign(files.link.target, { phone: '13800000000' }); files.save();
  assert.throws(files.check, /字段|白名单/);
  files.links.set('data/qcc-institution-registry-links/unexpected.json', '{}');
  assert.throws(files.check, /文件|白名单/);
});

test('code links reject stale snapshots, altered totals and extra city files', () => {
  const files = fixture();
  files.manifest.nationalSnapshotId = 'v1-stale'; files.save();
  assert.throws(files.check, /快照/);
  files.manifest.nationalSnapshotId = 'v1-national'; files.manifest.linkedReferenceCount = 0; files.save();
  assert.throws(files.check, /计数|关联/);
  files.manifest.linkedReferenceCount = 1; files.save();
  files.links.set('data/qcc-institution-registry-links/extra/links.v1.json', '{}');
  assert.throws(files.check, /文件|白名单/);
});

test('merged source rows retain distinct exact-code links and historical totals', () => {
  const files = mergedFixture();
  assert.doesNotThrow(() => files.check());
  files.cityFile.links.reverse(); files.save();
  assert.doesNotThrow(() => files.check());
  files.manifest.eligibleReferenceCount = 1; files.save();
  assert.throws(() => files.check(), /计数/);
});

test('redirected links reject wrong ownership, repeated aliases and nonexistent aliases', () => {
  const files = mergedFixture();
  files.redirected.referenceId = 'qi-aaaaaaaaaaaa-4'; files.save();
  assert.throws(() => files.check(), /归属|来源ID/);
  files.redirected.referenceId = refId;
  files.cityFile.links.push(files.redirected); files.save();
  assert.throws(() => files.check(), /重复/);
  files.cityFile.links.pop();
  files.redirected.redirectedFrom = 'qi-aaaaaaaaaaaa-4'; files.save();
  assert.throws(() => files.check(), /归属|来源ID/);
  files.redirected.redirectedFrom = files.aliasId;
  files.detail.mergedFrom = [files.alias, files.alias]; files.saveReference(); files.save();
  assert.throws(() => files.check(), /重复/);
});

test('first-round aliases require complete source-verified historical codes', () => {
  const files = mergedFixture(false);
  const lock = historicalLock([{ id: files.aliasId, sourceRow: 3, codeStatus: 'valid', creditCode }]);
  assert.throws(() => files.check(), /历史代码锁/);
  assert.doesNotThrow(() => files.check(lock));
  assert.throws(() => files.check(historicalLock([])), /缺失/);
  assert.throws(() => files.check(historicalLock([lock.records[0], lock.records[0]])), /重复/);
  assert.throws(() => files.check({ ...lock, sourceSha256: 'b'.repeat(64) }), /SHA/);
  assert.throws(() => files.check({ ...lock, recordsSha256: '0'.repeat(64) }), /摘要/);
  assert.throws(() => files.check(historicalLock([{ ...lock.records[0], creditCode: 'INVALID' }])), /代码/);
  assert.throws(() => files.check(historicalLock([{ ...lock.records[0], codeStatus: 'invalid' }])), /状态/);
  assert.throws(() => files.check(historicalLock([{ ...lock.records[0], id: refId }])), /ID/);
});

test('historical aliases never inherit their surviving record code', () => {
  const files = mergedFixture(false);
  files.cityFile.links.pop();
  files.manifest.uniqueCodeHitCount = 1;
  files.manifest.linkedReferenceCount = 1;
  files.save();
  const lock = historicalLock([{ id: files.aliasId, sourceRow: 3, codeStatus: 'valid', creditCode: alternateCode }]);
  assert.doesNotThrow(() => files.check(lock));
  assert.throws(() => files.check(historicalLock([{ ...lock.records[0], creditCode }])), /计数|链接/);
});

test('corrected canonical codes use their original state for the frozen link manifest', () => {
  const files = mergedFixture();
  files.detail.codeFrom = 'merged:' + files.aliasId;
  files.detail.sourceFields = { '统一社会信用代码': 'invalid-original-code' };
  files.saveReference();
  files.cityFile.links.shift();
  files.manifest.eligibleReferenceCount = 1;
  files.manifest.uniqueCodeHitCount = 1;
  files.manifest.linkedReferenceCount = 1;
  files.save();
  const lock = historicalLock([{ id: refId, sourceRow: 2, codeStatus: 'invalid', creditCode: null }]);
  assert.doesNotThrow(() => files.check(lock));
  assert.throws(() => files.check(historicalLock([{ ...lock.records[0], codeStatus: 'missing' }])), /原件字段/);
  assert.throws(() => files.check(historicalLock([...lock.records, { id: files.aliasId, sourceRow: 3, codeStatus: 'valid', creditCode } ])), /多余/);
  files.detail.codeFrom = 'merged:qi-aaaaaaaaaaaa-99'; files.saveReference();
  assert.throws(() => files.check(lock), /合并来源/);
});

test('link validation refuses unknown reference rows and altered retained alias codes', () => {
  const files = mergedFixture();
  files.alias.creditCode = alternateCode; files.saveReference();
  assert.throws(() => files.check(), /归属|计数|代码|来源ID/);
  files.alias.creditCode = creditCode;
  files.alias.sourceRow = 4; files.saveReference();
  assert.throws(() => files.check(), /来源ID/);
});
