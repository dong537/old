import { isValidEnterpriseCreditCode } from '../lib/enterprise-article-copy';
import type { ReferenceChunk, ReferenceDetailRecord, ReferenceManifest } from '../lib/institution-reference-types';
import { isProvinceOfficialHistoryCatalog } from '../lib/province-history';
import type { ProvinceHistoryAssociation, ProvinceOfficialHistoryRecord } from '../lib/province-history-types';
import type { ProvinceCatalog } from '../lib/province-types';

const referencePrefix = 'data/qcc-institutions/';

function parse(content: string | undefined, label: string): unknown {
  if (content === undefined) throw new Error('官方历史资料缺少' + label);
  try { return JSON.parse(content); }
  catch { throw new Error('官方历史资料依赖不是有效 JSON，' + label); }
}

function normalizeAddress(value: string | null): string | null {
  if (value === null) return null;
  // Match the offline generator's Python isspace and fullwidth ASCII rules.
  const normalized = value.replace(/[\t\n\v\f\r\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/gu, '')
    .replace(/[\uff01-\uff5e]/gu, character => String.fromCharCode(character.charCodeAt(0) - 0xfee0));
  return normalized || null;
}

function expectedAssociation(record: ProvinceOfficialHistoryRecord, reference: ReferenceDetailRecord): ProvinceHistoryAssociation {
  const address = normalizeAddress(reference.address);
  const officialAddress = normalizeAddress(record.address);
  const addressMatch = address === null ? 'reference-missing' : officialAddress === null ? 'official-missing' : address === officialAddress ? 'match' : 'different';
  const status = addressMatch === 'match' ? 'verified' : addressMatch === 'different' ? 'address-different' : 'address-unavailable';
  return { referenceId: reference.id, status, creditCodeMatch: 'match', addressMatch };
}

/** Validate only reviewed public projections. Private archives are unnecessary in CI. */
export function validateProvinceHistoryOutput(
  historyContent: string | undefined,
  sourceContent: string | undefined,
  referenceFiles: ReadonlyMap<string, string>,
): void {
  const history: unknown = parse(historyContent, '公开历史资料文件');
  const source = parse(sourceContent, '广东来源目录') as ProvinceCatalog | null;
  const manifest = parse(referenceFiles.get(referencePrefix + 'manifest.v1.json'), '全国机构线索 manifest') as ReferenceManifest | null;
  if (!source || source.schemaVersion !== 1 || typeof source.snapshotId !== 'string' || !Array.isArray(source.records) ||
    !manifest || manifest.schemaVersion !== 1 || typeof manifest.snapshotId !== 'string' || !Array.isArray(manifest.provinces)) {
    throw new Error('官方历史资料依赖的公开目录结构无效');
  }
  if (!isProvinceOfficialHistoryCatalog(history, {
    sourceSnapshotId: source.snapshotId,
    referenceSnapshotId: manifest.snapshotId,
  })) throw new Error('官方历史资料字段、版本或来源快照无效');

  const sources = new Map(source.records.map(record => [record.id, record]));
  if (sources.size !== source.records.length || history.records.length !== sources.size) {
    throw new Error('官方历史资料与广东来源目录覆盖范围不一致');
  }
  const province = manifest.provinces.find(item => item.name === '广东省');
  if (!province || !Array.isArray(province.cities)) throw new Error('官方历史资料缺少广东省机构线索目录');
  const cities = new Set(province.cities.map(city => city.slug));
  const references = new Map<string, ReferenceDetailRecord>();
  for (const [file, content] of referenceFiles) {
    if (!file.startsWith(referencePrefix + province.slug + '/') || !/\/chunk-\d{3}\.v1\.json$/.test(file)) continue;
    const chunk = parse(content, file) as ReferenceChunk | null;
    if (!chunk || chunk.schemaVersion !== 1 || chunk.snapshotId !== manifest.snapshotId || chunk.provinceSlug !== province.slug ||
      !cities.has(chunk.citySlug) || !Array.isArray(chunk.records)) throw new Error('官方历史资料关联的广东线索分块版本或地区无效');
    for (const reference of chunk.records) {
      if (!reference || typeof reference.id !== 'string' || references.has(reference.id) ||
        typeof reference.region !== 'string' || (reference.address !== null && typeof reference.address !== 'string') ||
        !reference.sourceFields || typeof reference.sourceFields !== 'object') throw new Error('官方历史资料关联的广东线索身份或地址无效');
      references.set(reference.id, reference);
    }
  }
  if (!references.size) throw new Error('官方历史资料缺少广东省机构线索分块');
  const referencesByCode = new Map<string, ReferenceDetailRecord[]>();
  for (const reference of references.values()) {
    const sourceProvince = reference.sourceFields['省份'];
    if (reference.codeStatus !== 'valid' || !isValidEnterpriseCreditCode(reference.creditCode) ||
      (sourceProvince !== null && sourceProvince !== undefined && sourceProvince !== '广东省') || !reference.region.startsWith('广东省')) continue;
    const matches = referencesByCode.get(reference.creditCode) ?? [];
    matches.push(reference);
    referencesByCode.set(reference.creditCode, matches);
  }
  for (const record of history.records) {
    const original = sources.get(record.recordId);
    if (!original || record.name !== original.name || record.city !== original.city || record.sourceUrl !== original.sourceUrl ||
      record.sourcePublishedAt !== original.sourcePublishedAt) {
      throw new Error('官方历史资料与公开来源身份不一致，' + record.recordId);
    }
    // Original titles and dates are independent of the index's evidence category.
    const expected = (referencesByCode.get(record.creditCode ?? '') ?? []).map(reference => expectedAssociation(record, reference));
    const actual = new Map(record.associations.map(association => [association.referenceId, association]));
    if (actual.size !== expected.length || expected.some(association => {
      const item = actual.get(association.referenceId);
      return !item || item.status !== association.status || item.creditCodeMatch !== association.creditCodeMatch || item.addressMatch !== association.addressMatch;
    })) throw new Error('官方历史资料信用代码或地址关联不一致，' + record.recordId);
  }
}
