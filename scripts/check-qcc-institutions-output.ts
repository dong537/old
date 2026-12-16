import { createHash } from 'node:crypto';
import path from 'node:path';
import { REFERENCE_SOURCE_FIELD_NAMES } from '../lib/institution-reference-types';

export type InstitutionReferenceLock = {
  schemaVersion: 1;
  filename: string;
  sha256: string;
  bytes: number;
  rowCount: number;
};

const prefix = 'data/qcc-institutions/';
const manifestPath = prefix + 'manifest.v1.json';
const searchPath = prefix + 'search.v1.json';
const indexPattern = /^data\/qcc-institutions\/(p-[a-f0-9]{12})\/(c-[a-f0-9]{12})\/index\.v1\.json$/;
const chunkPattern = /^data\/qcc-institutions\/(p-[a-f0-9]{12})\/(c-[a-f0-9]{12})\/(chunk-\d{3}\.v1\.json)$/;
const indexFields: (keyof Summary)[] = ['id', 'sourceRow', 'name', 'region', 'address', 'beds', 'chunk'];
const detailFields = ['id', 'sourceRow', 'name', 'region', 'address', 'beds', 'creditCode', 'codeStatus', 'sourceFields'];
const detailMetadataFields = ['addressStatus', 'addressOriginal', 'mergedFrom', 'officialVerified', 'addressFrom', 'addressBefore', 'codeFrom'];
const mobile = /(?<!\d)(?:(?:\+|00)86[\s-]*)?1[3-9](?:[\s-]*\d){9}(?!\d)/;
const landline = /(?<!\d)(?:\(0\d{2,3}\)|0\d{2,3})[- ]?\d{7,8}(?!\d)/;
const email = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;
const alphabet = '0123456789ABCDEFGHJKLMNPQRTUWXY';
const weights = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];

function fail(message: string): never { throw new Error('全国机构线索投影' + message); }

function fields(value: unknown, expected: string[], where: string, optional: string[] = []): Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) fail('结构错误：' + where);
  const obj = value as Record<string, unknown>;
  const allowed = new Set([...expected, ...optional]);
  if (expected.some(field => !Object.prototype.hasOwnProperty.call(obj, field)) ||
    Object.keys(obj).some(field => !allowed.has(field))) {
    fail('字段不在白名单：' + where);
  }
  return obj;
}

function publicText(value: unknown, where: string): string {
  const normalized = typeof value === 'string' ? value.normalize('NFKC') : '';
  if (typeof value !== 'string' || !value.trim() || mobile.test(normalized) || landline.test(normalized) || email.test(normalized)) {
    fail('文本无效或含联系信息：' + where);
  }
  return value;
}

function nullableText(value: unknown, where: string): string | null {
  return value === null ? null : publicText(value, where);
}

function safeCount(value: unknown, where: string): number {
  if (!Number.isSafeInteger(value) || Number(value) < 0) fail('计数无效：' + where);
  return value as number;
}

function creditCodeValid(value: string): boolean {
  if (!/^[0-9A-Z]{18}$/.test(value) || /^0{18}$/.test(value)) return false;
  const digits = [...value].map(character => alphabet.indexOf(character));
  if (digits.some(digit => digit < 0)) return false;
  const sum = weights.reduce((total, weight, index) => total + weight * digits[index], 0);
  return (31 - sum % 31) % 31 === digits[17];
}

function slug(prefixPart: string, value: string): string {
  return prefixPart + '-' + createHash('sha256').update(value).digest('hex').slice(0, 12);
}

type Summary = {
  id: string; sourceRow: number; name: string; region: string;
  address: string | null; beds: number; chunk: string;
  addressStatus?: 'fragment' | 'misaligned';
};

function sourceIdentity(obj: Record<string, unknown>, where: string, sourceSha: string, rowCount?: number): number {
  const sourceRow = safeCount(obj.sourceRow, where + ' 来源行号');
  if (sourceRow < 2 || rowCount !== undefined && sourceRow > rowCount + 1 ||
    obj.id !== 'qi-' + sourceSha.slice(0, 12) + '-' + sourceRow) {
    fail('来源行号或ID不一致：' + where);
  }
  return sourceRow;
}

function addressStatus(obj: Record<string, unknown>, where: string): Summary['addressStatus'] {
  if (!Object.prototype.hasOwnProperty.call(obj, 'addressStatus')) return undefined;
  if (obj.addressStatus !== 'fragment' && obj.addressStatus !== 'misaligned') fail('地址状态无效：' + where);
  return obj.addressStatus;
}

function isoDate(value: unknown, where: string): string {
  const date = publicText(value, where);
  const timestamp = Date.parse(date);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || Number.isNaN(timestamp) || new Date(timestamp).toISOString().slice(0, 10) !== date) {
    fail('日期无效：' + where);
  }
  return date;
}

function summary(value: unknown, where: string, sourceSha: string, rowCount?: number): Summary {
  const obj = fields(value, indexFields, where, ['addressStatus']);
  const sourceRow = sourceIdentity(obj, where, sourceSha, rowCount);
  const name = publicText(obj.name, where + ' 名称');
  const region = publicText(obj.region, where + ' 地区');
  const address = nullableText(obj.address, where + ' 地址');
  const beds = safeCount(obj.beds, where + ' 床位');
  if (typeof obj.chunk !== 'string' || !/^chunk-\d{3}\.v1\.json$/.test(obj.chunk)) {
    fail('分块路径无效：' + where);
  }
  const status = addressStatus(obj, where);
  return { id: obj.id as string, sourceRow, name, region, address, beds, chunk: obj.chunk,
    ...(status === undefined ? {} : { addressStatus: status }) };
}

function cleanupMetadata(
  detail: Record<string, unknown>, where: string, sourceSha: string, sourceRowCount?: number,
): Record<string, unknown>[] {
  const status = addressStatus(detail, where);
  const hasOriginal = Object.prototype.hasOwnProperty.call(detail, 'addressOriginal');
  if ((status !== undefined) !== hasOriginal) fail('地址状态与原始地址不一致：' + where);
  if (hasOriginal) publicText(detail.addressOriginal, where + ' 原始地址');

  let officialOrgId: string | undefined;
  if (Object.prototype.hasOwnProperty.call(detail, 'officialVerified')) {
    const verified = fields(detail.officialVerified, ['orgId', 'evidence', 'verdict', 'checked'], where + ' officialVerified');
    if (typeof verified.orgId !== 'string' || !/^[a-f0-9]{16}$/.test(verified.orgId)) fail('官方关联ID无效：' + where);
    officialOrgId = verified.orgId;
    publicText(verified.evidence, where + ' 核验证据');
    publicText(verified.verdict, where + ' 核验结论');
    isoDate(verified.checked, where + ' 核验日期');
  }

  const merged: Record<string, unknown>[] = [];
  if (Object.prototype.hasOwnProperty.call(detail, 'mergedFrom')) {
    if (!Array.isArray(detail.mergedFrom) || !detail.mergedFrom.length) fail('合并来源结构无效：' + where);
    for (const raw of detail.mergedFrom) {
      if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) fail('合并来源结构无效：' + where);
      const reason = (raw as Record<string, unknown>).reason;
      let observation: Record<string, unknown>;
      if (reason === 'dedupe_round1_same_name_region_exact') {
        observation = fields(raw, ['id', 'sourceRow', 'reason', 'detailSource'], where + ' mergedFrom');
        const detailSource = publicText(observation.detailSource, where + ' 合并来源文件');
        if (!/^reports\/[^/\\?#]+\.json$/.test(detailSource) || detailSource.includes('..')) fail('合并来源文件无效：' + where);
      } else if (reason === 'official_verified_duplicate') {
        observation = fields(raw, ['id', 'sourceRow', 'reason', 'address', 'beds', 'creditCode', 'officialOrgId'], where + ' mergedFrom');
        nullableText(observation.address, where + ' 合并来源地址');
        if (observation.beds !== null) safeCount(observation.beds, where + ' 合并来源床位');
        if (observation.creditCode !== null && (typeof observation.creditCode !== 'string' || !creditCodeValid(observation.creditCode))) {
          fail('合并来源信用代码校验失败：' + where);
        }
        if (officialOrgId === undefined || observation.officialOrgId !== officialOrgId) fail('合并来源官方关联不一致：' + where);
      } else fail('合并来源原因无效：' + where);
      sourceIdentity(observation, where + ' mergedFrom', sourceSha, sourceRowCount);
      merged.push(observation);
    }
  }

  const hasAddressFrom = Object.prototype.hasOwnProperty.call(detail, 'addressFrom');
  if (hasAddressFrom !== Object.prototype.hasOwnProperty.call(detail, 'addressBefore')) fail('地址补充来源与原值不一致：' + where);
  if (hasAddressFrom) {
    publicText(detail.addressBefore, where + ' 补充前地址');
    if (detail.addressFrom !== 'merged_same_site_longer' || typeof detail.address !== 'string' ||
      !merged.some(observation => observation.address === detail.address)) fail('地址补充来源无效：' + where);
  }
  if (Object.prototype.hasOwnProperty.call(detail, 'codeFrom')) {
    if (typeof detail.codeFrom !== 'string' || !detail.codeFrom.startsWith('merged:') || detail.creditCode === null ||
      !merged.some(observation => 'merged:' + observation.id === detail.codeFrom && observation.creditCode === detail.creditCode)) {
      fail('信用代码补充来源关联无效：' + where);
    }
  }
  return merged;
}

function parseFile(files: ReadonlyMap<string, string>, file: string): unknown {
  const content = files.get(file);
  if (content === undefined) fail('缺失文件：' + file);
  try { return JSON.parse(content); }
  catch { fail('不是有效JSON：' + file); }
}

export function validateInstitutionReferenceFiles(
  files: ReadonlyMap<string, string>, lock?: InstitutionReferenceLock,
): void {
  const manifest = fields(parseFile(files, manifestPath),
    ['schemaVersion', 'snapshotId', 'receivedAt', 'rowCount', 'source', 'provinces'], manifestPath);
  if (manifest.schemaVersion !== 1) fail('manifest版本错误');
  const snapshotId = publicText(manifest.snapshotId, 'snapshotId');
  isoDate(manifest.receivedAt, 'receivedAt');
  const rowCount = safeCount(manifest.rowCount, 'rowCount');
  const source = fields(manifest.source, ['title', 'sha256', 'asOf'], 'source');
  publicText(source.title, 'source title');
  if (typeof source.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(source.sha256) || source.asOf !== null) {
    fail('来源哈希或资料期无效');
  }
  const sourceSha = source.sha256;
  if (lock && (lock.schemaVersion !== 1 || lock.filename !== '养老机构信息.xlsx' ||
    !Number.isSafeInteger(lock.bytes) || lock.bytes <= 0 ||
    !Number.isSafeInteger(lock.rowCount) || lock.rowCount <= 0 || lock.rowCount < rowCount ||
    lock.sha256 !== sourceSha)) fail('与锁定来源清单不一致');
  const sourceRowCount = lock?.rowCount;
  if (!Array.isArray(manifest.provinces) || !manifest.provinces.length) fail('省份清单缺失');
  if (lock && manifest.provinces.length !== 31) fail('大陆31省级地区未完整分组');

  const expectedIndexes = new Map<string, { province: string; city: string; count: number; p: string; c: string }>();
  const seenProvinces = new Set<string>();
  let provinceRows = 0;
  for (const rawProvince of manifest.provinces) {
    const province = fields(rawProvince, ['slug', 'name', 'count', 'cities'], 'province');
    const name = publicText(province.name, 'province name');
    const p = slug('p', name);
    if (province.slug !== p || seenProvinces.has(name)) fail('省份slug无效或重复');
    seenProvinces.add(name);
    const count = safeCount(province.count, 'province count');
    if (!Array.isArray(province.cities) || !province.cities.length) fail('城市列表缺失');
    const seenCities = new Set<string>();
    let cityRows = 0;
    for (const rawCity of province.cities) {
      const city = fields(rawCity, ['slug', 'name', 'count', 'indexPath'], 'city');
      const cityName = publicText(city.name, 'city name');
      const c = slug('c', name + '|' + cityName);
      if (city.slug !== c || seenCities.has(cityName)) fail('城市slug无效或重复');
      seenCities.add(cityName);
      const cityCount = safeCount(city.count, 'city count');
      const indexPath = p + '/' + c + '/index.v1.json';
      if (city.indexPath !== indexPath) fail('城市索引路径未经批准');
      expectedIndexes.set(prefix + indexPath, { province: name, city: cityName, count: cityCount, p, c });
      cityRows += cityCount;
    }
    if (cityRows !== count) fail('省市行数不一致：' + name);
    provinceRows += count;
  }
  if (provinceRows !== rowCount) fail('总行数不一致');

  const expectedChunks = new Map<string, Map<string, Summary>>();
  const expectedSearchRecords = new Map<string, Summary & { provinceSlug: string; citySlug: string }>();
  const seenRows = new Set<number>();
  const seenIds = new Set<string>();
  for (const [indexPath, location] of expectedIndexes) {
    const index = fields(parseFile(files, indexPath),
      ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records'], indexPath);
    if (index.schemaVersion !== 1 || index.snapshotId !== snapshotId ||
      index.provinceSlug !== location.p || index.citySlug !== location.c ||
      !Array.isArray(index.records) || index.records.length !== location.count) fail('地区索引不一致：' + indexPath);
    for (const rawRecord of index.records) {
      const record = summary(rawRecord, indexPath, sourceSha, sourceRowCount);
      if (!(record.region.startsWith(location.province) ||
        location.province === '新疆维吾尔自治区' && record.region.startsWith('新疆生产建设兵团'))) {
        fail('地区与省份不一致：' + record.id);
      }
      if (seenRows.has(record.sourceRow) || seenIds.has(record.id)) fail('重复来源行或ID：' + record.id);
      seenRows.add(record.sourceRow); seenIds.add(record.id);
      expectedSearchRecords.set(record.id, { ...record, provinceSlug: location.p, citySlug: location.c });
      const chunkPath = path.posix.join(path.posix.dirname(indexPath), record.chunk);
      let chunkRecords = expectedChunks.get(chunkPath);
      if (!chunkRecords) { chunkRecords = new Map(); expectedChunks.set(chunkPath, chunkRecords); }
      chunkRecords.set(record.id, record);
    }
  }
  if (seenRows.size !== rowCount) fail('来源行未被完整覆盖');

  const hasSearchIndex = files.has(searchPath);
  if (lock && !hasSearchIndex) fail('全国搜索索引缺失');
  if (hasSearchIndex) {
    const search = fields(parseFile(files, searchPath), ['schemaVersion', 'snapshotId', 'records'], searchPath);
    if (search.schemaVersion !== 1 || search.snapshotId !== snapshotId || !Array.isArray(search.records) || search.records.length !== rowCount) {
      fail('全国搜索索引与清单不一致');
    }
    const searchIds = new Set<string>();
    const searchRows = new Set<number>();
    for (const raw of search.records) {
      const record = fields(raw, [...indexFields, 'provinceSlug', 'citySlug'], searchPath, ['addressStatus']);
      const sourceRow = safeCount(record.sourceRow, searchPath + ' 来源行号');
      const expectedId = 'qi-' + sourceSha.slice(0, 12) + '-' + sourceRow;
      if (record.id !== expectedId || searchIds.has(String(record.id)) || searchRows.has(sourceRow) ||
        typeof record.provinceSlug !== 'string' || typeof record.citySlug !== 'string') {
        fail('全国搜索索引记录重复或来源行无效');
      }
      const expected = expectedSearchRecords.get(String(record.id));
      if (!expected || record.provinceSlug !== expected.provinceSlug || record.citySlug !== expected.citySlug ||
        [...indexFields, 'addressStatus' as const].some(field => record[field] !== expected[field])) fail('全国搜索索引与地区索引不一致');
      searchIds.add(String(record.id));
      searchRows.add(sourceRow);
    }
    if (searchIds.size !== rowCount) fail('全国搜索索引未完整覆盖来源行');
  }

  const expectedFiles = new Set([manifestPath, ...(hasSearchIndex ? [searchPath] : []), ...expectedIndexes.keys(), ...expectedChunks.keys()]);
  if (files.size !== expectedFiles.size || [...files.keys()].some(file => !expectedFiles.has(file))) {
    fail('目录含未经批准文件或分块缺失');
  }
  for (const [chunkPath, records] of expectedChunks) {
    if (!chunkPattern.test(chunkPath)) fail('分块路径无效：' + chunkPath);
    const chunk = fields(parseFile(files, chunkPath),
      ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records'], chunkPath);
    const match = chunkPath.match(chunkPattern)!;
    if (chunk.schemaVersion !== 1 || chunk.snapshotId !== snapshotId ||
      chunk.provinceSlug !== match[1] || chunk.citySlug !== match[2] ||
      !Array.isArray(chunk.records) || chunk.records.length > 100 || chunk.records.length !== records.size) {
      fail('分块结构或快照不一致：' + chunkPath);
    }
    const seenChunkIds = new Set<string>();
    for (const rawDetail of chunk.records) {
      const detail = fields(rawDetail, detailFields, chunkPath, detailMetadataFields);
      const sourceFields = fields(detail.sourceFields, [...REFERENCE_SOURCE_FIELD_NAMES], chunkPath + ' sourceFields');
      for (const [field, value] of Object.entries(sourceFields)) {
        if (value !== null && typeof value !== 'string' && !(typeof value === 'number' && Number.isFinite(value))) {
          fail('原始来源字段类型无效：' + chunkPath + ' ' + field);
        }
      }
      const expected = records.get(String(detail.id));
      if (!expected || seenChunkIds.has(String(detail.id))) fail('分块记录缺失或重复：' + chunkPath);
      seenChunkIds.add(String(detail.id));
      for (const key of ['id', 'sourceRow', 'name', 'region', 'address', 'beds', 'addressStatus'] as const) {
        if (detail[key] !== expected[key]) fail('分块与索引不一致：' + chunkPath + ' ' + key);
      }
      if (!['valid', 'missing', 'placeholder', 'invalid'].includes(String(detail.codeStatus))) {
        fail('代码状态无效：' + chunkPath);
      }
      if (detail.codeStatus === 'valid') {
        if (typeof detail.creditCode !== 'string' || !creditCodeValid(detail.creditCode)) {
          fail('统一社会信用代码校验失败：' + chunkPath);
        }
      } else if (detail.creditCode !== null) fail('无效代码不得用于规范化匹配字段：' + chunkPath);
      for (const observation of cleanupMetadata(detail, chunkPath, sourceSha, sourceRowCount)) {
        const sourceRow = observation.sourceRow as number;
        const id = observation.id as string;
        if (seenRows.has(sourceRow) || seenIds.has(id)) fail('重复合并来源行或ID：' + id);
        seenRows.add(sourceRow);
        seenIds.add(id);
      }
    }
  }
  const expectedSourceRows = sourceRowCount ?? seenRows.size;
  if (seenRows.size !== expectedSourceRows || [...seenRows].some(sourceRow => sourceRow > expectedSourceRows + 1)) {
    fail('原件来源行未被完整覆盖');
  }
  for (const file of files.keys()) {
    if (file !== manifestPath && file !== searchPath && !indexPattern.test(file) && !chunkPattern.test(file)) fail('路径未经批准：' + file);
  }
}
