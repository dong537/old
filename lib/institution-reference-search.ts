import { sitePath } from './site-path';
import type {
  ReferenceChunk, ReferenceCity, ReferenceDetailRecord, ReferenceIndex,
  ReferenceIndexRecord, ReferenceManifest, ReferenceProvince, ReferenceNationalSearchIndex, ReferenceRecordGroup,
} from './institution-reference-types';
import { REFERENCE_SOURCE_FIELD_NAMES } from './institution-reference-types';

const dataRoot = '/data/qcc-institutions/';
const listPath = '/quanguo/cankao/';
const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const chunkPattern = /^chunk-\d{3,}\.v1\.json$/;
const creditPattern = /^[0-9A-HJ-NPQRTUWXY]{18}$/;
const creditChars = '0123456789ABCDEFGHJKLMNPQRTUWXY';
const creditWeights = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];
const identityNumberPattern = /^(?:\d{15}|\d{17}[\dX])$/iu;
const coordinatePairPattern = /^\(?\s*[+-]?\d{1,3}\.\d+\s*[,，]\s*[+-]?\d{1,2}\.\d+\s*\)?$/u;
const standaloneHouseNumberPattern = /^\d{1,6}号$/u;
const standaloneGroupPattern = /^(?:第)?[0-9零〇一二三四五六七八九十百千万两]+组$/u;
const institutionNamePattern = /(?:医院|养老院|敬老院|福利院|护理院|养护院|颐养院|疗养院|养老中心|养老服务中心|老年养护中心|康养中心|养老公寓|老年公寓|托老所)$/u;
const addressComponentPattern = /(?:\d+(?:[-—]\d+)?(?:号|栋|幢|室|楼)|[\p{Script=Han}A-Za-z0-9]+(?:路|街|巷|弄|大道|省|自治区|市|区|县|镇|乡|村|社区|街道))/u;
const defaultFetcher = fetch;
let nationalSearchIndexCache: { snapshotId: string; index: ReferenceNationalSearchIndex } | null = null;

export interface ReferenceSearchParams { province?: string; city?: string; q?: string; page?: string | number }
export interface ReferenceSearchItem extends ReferenceIndexRecord { provinceSlug: string; citySlug: string; detailId: string }
export interface ReferenceSearchResult {
  items: ReferenceSearchItem[];
  total: number;
  page: number;
  pageCount: number;
  province: string;
  city: string;
  q: string;
  issues: string[];
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function exactKeys(value: Record<string, unknown>, keys: string[]): boolean {
  const actual = Object.keys(value);
  return actual.length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

function count(value: unknown): value is number {
  return Number.isSafeInteger(value) && (value as number) >= 0;
}

function validCreditCode(value: unknown): value is string {
  if (typeof value !== 'string' || !creditPattern.test(value) || value === '000000000000000000') return false;
  const sum = creditWeights.reduce((total, weight, at) => total + creditChars.indexOf(value[at]) * weight, 0);
  return value[17] === creditChars[(31 - sum % 31) % 31];
}

function validManifest(value: unknown): value is ReferenceManifest {
  if (!object(value) || !exactKeys(value, ['schemaVersion', 'snapshotId', 'receivedAt', 'rowCount', 'source', 'provinces']) ||
    value.schemaVersion !== 1 || typeof value.snapshotId !== 'string' || !/^v1-[a-z0-9-]+$/.test(value.snapshotId) ||
    typeof value.receivedAt !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value.receivedAt) ||
    !count(value.rowCount) || !object(value.source) || !exactKeys(value.source, ['title', 'sha256', 'asOf']) ||
    typeof value.source.title !== 'string' || !value.source.title ||
    typeof value.source.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(value.source.sha256) || value.source.asOf !== null ||
    !Array.isArray(value.provinces) || value.provinces.length === 0) return false;
  const provinces = value.provinces;
  if (!provinces.every(province => object(province) && exactKeys(province, ['slug', 'name', 'count', 'cities']) &&
    typeof province.slug === 'string' && slugPattern.test(province.slug) &&
    typeof province.name === 'string' && Boolean(province.name) && count(province.count) &&
    Array.isArray(province.cities) && province.cities.length > 0 &&
    province.cities.every(city => object(city) && exactKeys(city, ['slug', 'name', 'count', 'indexPath']) &&
      typeof city.slug === 'string' && slugPattern.test(city.slug) &&
      typeof city.name === 'string' && Boolean(city.name) && count(city.count) &&
      city.indexPath === province.slug + '/' + city.slug + '/index.v1.json') &&
    new Set(province.cities.map(city => city.slug)).size === province.cities.length &&
    province.cities.reduce((sum, city) => sum + city.count, 0) === province.count)) return false;
  return new Set(provinces.map(province => province.slug)).size === provinces.length &&
    provinces.reduce((sum, province) => sum + province.count, 0) === value.rowCount;
}

function validIndexRecord(value: unknown): value is ReferenceIndexRecord {
  const required = ['id', 'sourceRow', 'name', 'region', 'address', 'beds', 'chunk'];
  // Source row numbers remain stable after deduplication, so they may exceed the current rowCount.
  return object(value) && required.every(key => Object.hasOwn(value, key)) &&
    Object.keys(value).every(key => required.includes(key) || key === 'addressStatus') &&
    (!Object.hasOwn(value, 'addressStatus') || value.addressStatus === 'fragment' || value.addressStatus === 'misaligned') &&
    typeof value.id === 'string' && slugPattern.test(value.id) &&
    Number.isSafeInteger(value.sourceRow) && (value.sourceRow as number) >= 2 &&
    typeof value.name === 'string' && Boolean(value.name) &&
    typeof value.region === 'string' && Boolean(value.region) &&
    (value.address === null || (typeof value.address === 'string' && Boolean(value.address))) &&
    count(value.beds) && typeof value.chunk === 'string' && chunkPattern.test(value.chunk);
}

function validNationalSearchRecord(value: unknown): value is ReferenceNationalSearchIndex['records'][number] {
  if (!object(value)) return false;
  const { provinceSlug, citySlug, ...indexRecord } = value;
  return validIndexRecord(indexRecord) &&
    typeof provinceSlug === 'string' && slugPattern.test(provinceSlug) &&
    typeof citySlug === 'string' && slugPattern.test(citySlug);
}

function validDetailRecord(value: unknown): value is ReferenceDetailRecord {
  const required = ['id', 'sourceRow', 'name', 'region', 'address', 'beds', 'creditCode', 'codeStatus', 'sourceFields'];
  const metadata = ['mergedFrom', 'officialVerified', 'addressBefore', 'addressFrom', 'addressOriginal', 'addressStatus', 'codeFrom'];
  if (!object(value) || !required.every(key => Object.hasOwn(value, key)) ||
    Object.keys(value).some(key => !required.includes(key) && !metadata.includes(key)) ||
    !validCleanupMetadata(value) ||
    !validIndexRecord({
      id: value.id, sourceRow: value.sourceRow, name: value.name, region: value.region,
      address: value.address, beds: value.beds, chunk: 'chunk-001.v1.json',
    }) || !object(value.sourceFields) ||
    !exactKeys(value.sourceFields, [...REFERENCE_SOURCE_FIELD_NAMES]) ||
    !Object.values(value.sourceFields).every(field => field === null || typeof field === 'string' ||
      typeof field === 'number' && Number.isFinite(field))) return false;
  return value.codeStatus === 'valid' ? validCreditCode(value.creditCode) :
    (value.codeStatus === 'missing' || value.codeStatus === 'placeholder' || value.codeStatus === 'invalid') && value.creditCode === null;
}

function validCleanupMetadata(value: Record<string, unknown>): boolean {
  for (const key of ['addressBefore', 'addressFrom', 'addressOriginal', 'codeFrom']) {
    if (Object.hasOwn(value, key) && typeof value[key] !== 'string') return false;
  }
  if (Object.hasOwn(value, 'addressStatus') && value.addressStatus !== 'fragment' && value.addressStatus !== 'misaligned') return false;
  if (Object.hasOwn(value, 'officialVerified')) {
    const verified = value.officialVerified;
    if (!object(verified) || !exactKeys(verified, ['orgId', 'evidence', 'verdict', 'checked']) ||
      !Object.values(verified).every(field => typeof field === 'string') ||
      !/^\d{4}-\d{2}-\d{2}$/.test(verified.checked as string)) return false;
  }
  if (!Object.hasOwn(value, 'mergedFrom')) return true;
  if (!Array.isArray(value.mergedFrom)) return false;
  const allowed = ['id', 'sourceRow', 'reason', 'address', 'beds', 'creditCode', 'detailSource', 'officialOrgId'];
  return value.mergedFrom.every(item => object(item) &&
    Object.keys(item).every(key => allowed.includes(key)) &&
    typeof item.id === 'string' && slugPattern.test(item.id) &&
    Number.isSafeInteger(item.sourceRow) && (item.sourceRow as number) >= 2 &&
    typeof item.reason === 'string' &&
    (!Object.hasOwn(item, 'beds') || item.beds === null || count(item.beds)) &&
    ['address', 'creditCode'].every(key => !Object.hasOwn(item, key) || item[key] === null || typeof item[key] === 'string') &&
    ['detailSource', 'officialOrgId'].every(key => !Object.hasOwn(item, key) || typeof item[key] === 'string'));
}

async function readJson(path: string, signal: AbortSignal, fetcher: typeof fetch, cache?: RequestCache): Promise<unknown> {
  const response = await fetcher(sitePath(path), { signal, ...(cache ? { cache } : {}) });
  if (!response.ok) throw new Error('养老机构线索读取失败（HTTP ' + response.status + '）。');
  return response.json();
}

export async function loadReferenceManifest(signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceManifest> {
  const raw = await readJson(dataRoot + 'manifest.v1.json', signal, fetcher);
  if (!validManifest(raw)) throw new Error('线索清单格式无效。');
  return raw;
}

export function findReferenceCity(manifest: ReferenceManifest, provinceSlug: string, citySlug: string): { province: ReferenceProvince; city: ReferenceCity } | null {
  if (!slugPattern.test(provinceSlug) || !slugPattern.test(citySlug)) return null;
  const province = manifest.provinces.find(item => item.slug === provinceSlug);
  const city = province?.cities.find(item => item.slug === citySlug);
  return province && city ? { province, city } : null;
}

export async function loadReferenceIndex(manifest: ReferenceManifest, provinceSlug: string, citySlug: string, signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceIndex> {
  const location = findReferenceCity(manifest, provinceSlug, citySlug);
  if (!location || location.city.indexPath !== provinceSlug + '/' + citySlug + '/index.v1.json') throw new Error('省市地区参数无效。');
  const raw = await readJson(dataRoot + location.city.indexPath, signal, fetcher);
  if (!object(raw) || !exactKeys(raw, ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records']) ||
    raw.schemaVersion !== 1 || !Array.isArray(raw.records)) throw new Error('线索城市索引格式无效。');
  if (raw.snapshotId !== manifest.snapshotId) throw new Error('城市索引与清单快照不一致。');
  if (raw.provinceSlug !== provinceSlug || raw.citySlug !== citySlug) throw new Error('城市索引地区不一致。');
  if (raw.records.length !== location.city.count ||
    !raw.records.every(validIndexRecord) ||
    new Set(raw.records.map(record => record.id)).size !== raw.records.length ||
    new Set(raw.records.map(record => record.sourceRow)).size !== raw.records.length) throw new Error('线索城市索引格式无效。');
  return hydrateReferenceIndexCreditCodes(manifest, raw as unknown as ReferenceIndex, signal, fetcher);
}

export async function loadReferenceProvinceIndexes(manifest: ReferenceManifest, provinceSlug: string, signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceIndex[]> {
  const province = manifest.provinces.find(item => item.slug === provinceSlug);
  if (!slugPattern.test(provinceSlug) || !province) throw new Error('省份参数无效。');
  return Promise.all(province.cities.map(city =>
    loadReferenceIndex(manifest, provinceSlug, city.slug, signal, fetcher)));
}

export async function loadReferenceNationalSearchIndex(manifest: ReferenceManifest, signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceNationalSearchIndex> {
  const cacheResult = fetcher === defaultFetcher;
  if (cacheResult && nationalSearchIndexCache?.snapshotId === manifest.snapshotId) return nationalSearchIndexCache.index;
  const path = dataRoot + 'search.v1.json?snapshot=' + encodeURIComponent(manifest.snapshotId);
  const raw = await readJson(path, signal, fetcher, 'force-cache');
  if (!object(raw) || !exactKeys(raw, ['schemaVersion', 'snapshotId', 'records']) ||
    raw.schemaVersion !== 1 || raw.snapshotId !== manifest.snapshotId || !Array.isArray(raw.records) ||
    raw.records.length !== manifest.rowCount) throw new Error('全国线索搜索索引与清单快照不一致。');
  const citiesByProvince = new Map(manifest.provinces.map(province => [
    province.slug, new Set(province.cities.map(city => city.slug)),
  ]));
  const ids = new Set<string>();
  const rows = new Set<number>();
  for (const record of raw.records) {
    if (!validNationalSearchRecord(record) ||
      !citiesByProvince.get(record.provinceSlug)?.has(record.citySlug) ||
      ids.has(record.id) || rows.has(record.sourceRow)) throw new Error('全国线索搜索索引记录无效。');
    ids.add(record.id);
    rows.add(record.sourceRow);
  }
  const index = raw as unknown as ReferenceNationalSearchIndex;
  const recordsByCity = new Map<string, typeof index.records>();
  for (const record of index.records) {
    const key = JSON.stringify([record.provinceSlug, record.citySlug]);
    const records = recordsByCity.get(key) ?? [];
    records.push(record);
    recordsByCity.set(key, records);
  }
  const creditCodes = new Map<string, string | null>();
  await Promise.all([...recordsByCity.values()].map(async records => {
    if (!referencePrimaryCreditCodeCandidates(records).length) return;
    const cityIndex: ReferenceIndex = {
      schemaVersion: 1, snapshotId: index.snapshotId,
      provinceSlug: records[0].provinceSlug, citySlug: records[0].citySlug, records,
    };
    const hydrated = await hydrateReferenceIndexCreditCodes(manifest, cityIndex, signal, fetcher);
    for (const record of hydrated.records) {
      if (record.creditCode !== undefined) creditCodes.set(record.id, record.creditCode);
    }
  }));
  index.records = index.records.map(record => creditCodes.has(record.id)
    ? { ...record, creditCode: creditCodes.get(record.id)! } : record);
  if (cacheResult) nationalSearchIndexCache = { snapshotId: manifest.snapshotId, index };
  return index;
}

export function findReferenceRecord(records: readonly ReferenceIndexRecord[], id: string): ReferenceIndexRecord | null {
  if (!slugPattern.test(id)) return null;
  return records.find(record => record.id === id && chunkPattern.test(record.chunk)) ?? null;
}

export function referenceRecordGroupKey(record: Pick<ReferenceIndexRecord, 'name' | 'region'>): string {
  return JSON.stringify([record.name.replace(/\s+/gu, ''), record.region]);
}

/** Only the projected address is eligible. Raw source fields may contain redacted contact values. */
export function referenceRecordAddress(record: Pick<ReferenceIndexRecord, 'name' | 'address' | 'addressStatus'>): string | null {
  if (record.addressStatus === 'fragment' || record.addressStatus === 'misaligned') return null;
  if (!record.address?.trim()) return null;
  const address = record.address.normalize('NFKC').trim();
  const normalized = address.replace(/\s+/gu, '').toLocaleLowerCase();
  const comparable = (text: string) => text.normalize('NFKC').replace(/\s+/gu, '').toLocaleLowerCase();
  const phone = /(?<!\d)(?:(?:\+86|0086)[\s-]*)?1[3-9](?:[\s-]*\d){9}(?!\d)|(?<!\d)0\d{2,3}[-\s]?\d{7,8}(?!\d)/u;
  const email = /[\w.%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/iu;
  if (normalized === comparable(record.name) || /已遮蔽|已脱敏|\[redacted\]/iu.test(address) ||
    phone.test(address) || email.test(address) || identityNumberPattern.test(normalized) ||
    coordinatePairPattern.test(address) || standaloneHouseNumberPattern.test(normalized) ||
    standaloneGroupPattern.test(normalized) || normalized === '街上组' ||
    institutionNamePattern.test(normalized) && !addressComponentPattern.test(normalized)) return null;
  return record.address.trim();
}

type ReferenceCompletenessRecord = Pick<ReferenceIndexRecord, 'name' | 'address' | 'beds' | 'sourceRow' | 'addressStatus'> & { creditCode?: string | null };

function compareReferenceAddressAndBeds(a: ReferenceCompletenessRecord, b: ReferenceCompletenessRecord): number {
  return Number(referenceRecordAddress(b) !== null) - Number(referenceRecordAddress(a) !== null) ||
    Number(b.beds > 0) - Number(a.beds > 0);
}

function compareReferenceCompleteness(a: ReferenceCompletenessRecord, b: ReferenceCompletenessRecord): number {
  return compareReferenceAddressAndBeds(a, b) ||
    Number(Boolean(b.creditCode)) - Number(Boolean(a.creditCode)) ||
    a.sourceRow - b.sourceRow;
}

export function selectPrimaryReferenceRecord<T extends ReferenceCompletenessRecord>(records: readonly T[]): T | null {
  return [...records].sort(compareReferenceCompleteness)[0] ?? null;
}

/** Only the best address/bed ties can have their primary changed by a credit code. */
export function referencePrimaryCreditCodeCandidates<T extends ReferenceIndexRecord>(records: readonly T[]): T[] {
  const candidatesByGroup = new Map<string, T[]>();
  for (const record of records) {
    const key = referenceRecordGroupKey(record);
    const candidates = candidatesByGroup.get(key);
    const comparison = candidates ? compareReferenceAddressAndBeds(record, candidates[0]) : -1;
    if (comparison < 0) candidatesByGroup.set(key, [record]);
    else if (comparison === 0) candidates!.push(record);
  }
  return [...candidatesByGroup.values()].flatMap(candidates => candidates.length > 1 ? candidates : []);
}

async function hydrateReferenceIndexCreditCodes(
  manifest: ReferenceManifest, index: ReferenceIndex, signal: AbortSignal, fetcher: typeof fetch,
): Promise<ReferenceIndex> {
  const candidates = referencePrimaryCreditCodeCandidates(index.records);
  if (!candidates.length) return index;
  const chunks = await Promise.all([...new Set(candidates.map(record => record.chunk))].map(filename =>
    loadReferenceChunk(manifest, index, filename, signal, fetcher)));
  const details = new Map(chunks.flatMap(chunk => chunk.records.map(record => [record.id, record] as const)));
  const creditCodes = new Map(candidates.map(record => [record.id, details.get(record.id)!.creditCode]));
  return { ...index, records: index.records.map(record => creditCodes.has(record.id)
    ? { ...record, creditCode: creditCodes.get(record.id)! } : record) };
}

/** Derive link targets from a complete city index while preserving every observation. */
export function referenceRecordsWithDetailIds<T extends ReferenceIndexRecord>(records: readonly T[]): (T & { detailId: string })[] {
  const primaryByGroup = new Map<string, T>();
  // A detail URL loads one city index, so its primary must remain in the same city.
  const keyFor = (record: T) => JSON.stringify([
    'provinceSlug' in record ? record.provinceSlug : '',
    'citySlug' in record ? record.citySlug : '',
    referenceRecordGroupKey(record),
  ]);
  for (const record of records) {
    const key = keyFor(record);
    const current = primaryByGroup.get(key);
    if (!current || compareReferenceCompleteness(record, current) < 0) primaryByGroup.set(key, record);
  }
  return records.map(record => ({ ...record, detailId: primaryByGroup.get(keyFor(record))!.id }));
}

function emptyReferenceValue(value: string | number | null | undefined): boolean {
  return value === null || value === undefined || typeof value === 'string' && value.trim() === '';
}

export function aggregateReferenceRecords(records: readonly ReferenceDetailRecord[]): ReferenceRecordGroup {
  const base = selectPrimaryReferenceRecord(records);
  if (!base) throw new Error('没有可合并的机构线索记录。');
  const key = referenceRecordGroupKey(base);
  if (records.some(record => referenceRecordGroupKey(record) !== key)) throw new Error('合并记录的名称和地区不一致。');
  const sorted = [...records].sort((a, b) => a.sourceRow - b.sourceRow);
  const primary: ReferenceDetailRecord = {
    ...base, address: referenceRecordAddress(base), sourceFields: { ...base.sourceFields },
  };
  const trustedCoordinateSourceRow = (record: ReferenceDetailRecord): number | null =>
    record.addressStatus === undefined && referenceRecordAddress(record) !== null ? record.sourceRow : null;
  let longitudeSourceRow = emptyReferenceValue(primary.sourceFields['经度']) ? null : trustedCoordinateSourceRow(base);
  let latitudeSourceRow = emptyReferenceValue(primary.sourceFields['纬度']) ? null : trustedCoordinateSourceRow(base);
  // Keep original observations in records. The display projection must not restore a masked address.
  primary.sourceFields['地址'] = primary.address;
  for (const record of [...records].sort(compareReferenceCompleteness)) {
    if (primary.address === null) {
      const address = referenceRecordAddress(record);
      if (address !== null) {
        primary.address = address;
        delete primary.addressStatus;
        primary.sourceFields['地址'] = address;
        // Coordinates remain paired with the row that supplied the selected safe address.
        primary.sourceFields['经度'] = record.sourceFields['经度'] ?? null;
        primary.sourceFields['纬度'] = record.sourceFields['纬度'] ?? null;
        longitudeSourceRow = emptyReferenceValue(primary.sourceFields['经度']) ? null : trustedCoordinateSourceRow(record);
        latitudeSourceRow = emptyReferenceValue(primary.sourceFields['纬度']) ? null : trustedCoordinateSourceRow(record);
      }
    }
    if (!primary.creditCode && record.creditCode) {
      primary.creditCode = record.creditCode;
      primary.codeStatus = record.codeStatus;
    }
    for (const field of REFERENCE_SOURCE_FIELD_NAMES) {
      if (field === '地址') continue;
      const candidate = record.sourceFields[field];
      if (emptyReferenceValue(primary.sourceFields[field]) && !emptyReferenceValue(candidate)) {
        primary.sourceFields[field] = candidate;
        if (field === '经度' && trustedCoordinateSourceRow(record) !== null) longitudeSourceRow = record.sourceRow;
        if (field === '纬度' && trustedCoordinateSourceRow(record) !== null) latitudeSourceRow = record.sourceRow;
      }
    }
  }
  for (const record of [...records].sort(compareReferenceCompleteness)) {
    for (const observation of record.mergedFrom ?? []) {
      if (primary.address === null && Object.hasOwn(observation, 'address')) {
        const address = referenceRecordAddress({ name: record.name, address: observation.address ?? null });
        if (address !== null) {
          primary.address = address;
          delete primary.addressStatus;
          primary.sourceFields['地址'] = address;
          primary.sourceFields['经度'] = null;
          primary.sourceFields['纬度'] = null;
          longitudeSourceRow = null;
          latitudeSourceRow = null;
        }
      }
      if (!primary.creditCode && observation.creditCode && validCreditCode(observation.creditCode)) {
        primary.creditCode = observation.creditCode;
        primary.codeStatus = 'valid';
        if (emptyReferenceValue(primary.sourceFields['统一社会信用代码'])) {
          primary.sourceFields['统一社会信用代码'] = observation.creditCode;
        }
      }
    }
  }
  primary.mapPointSourceRow = longitudeSourceRow !== null && longitudeSourceRow === latitudeSourceRow
    ? longitudeSourceRow : null;
  const bedVariants = new Map<number, { sourceRow: number; value: number }>();
  const addressVariants = new Map<number, { sourceRow: number; value: string }>();
  const sourceRows = new Set<number>();
  for (const record of sorted) {
    sourceRows.add(record.sourceRow);
    bedVariants.set(record.sourceRow, { sourceRow: record.sourceRow, value: record.beds });
    const address = referenceRecordAddress(record);
    if (address !== null) addressVariants.set(record.sourceRow, { sourceRow: record.sourceRow, value: address });
    for (const observation of record.mergedFrom ?? []) {
      sourceRows.add(observation.sourceRow);
      if (typeof observation.beds === 'number') bedVariants.set(observation.sourceRow, { sourceRow: observation.sourceRow, value: observation.beds });
      const mergedAddress = referenceRecordAddress({ name: record.name, address: observation.address ?? null });
      if (mergedAddress !== null) addressVariants.set(observation.sourceRow, { sourceRow: observation.sourceRow, value: mergedAddress });
    }
  }
  return {
    primary, records: sorted, sourceRows: [...sourceRows].sort((a, b) => a - b),
    bedVariants: [...bedVariants.values()].sort((a, b) => a.sourceRow - b.sourceRow),
    addressVariants: [...addressVariants.values()].sort((a, b) => a.sourceRow - b.sourceRow),
  };
}

export async function loadReferenceRecordGroup(manifest: ReferenceManifest, index: ReferenceIndex, id: string, signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceRecordGroup | null> {
  const selected = findReferenceRecord(index.records, id);
  if (!selected) return null;
  const key = referenceRecordGroupKey(selected);
  const matching = index.records.filter(record => referenceRecordGroupKey(record) === key);
  const ids = new Set(matching.map(record => record.id));
  const chunks = await Promise.all([...new Set(matching.map(record => record.chunk))].map(filename =>
    loadReferenceChunk(manifest, index, filename, signal, fetcher)));
  return aggregateReferenceRecords(chunks.flatMap(chunk => chunk.records.filter(record => ids.has(record.id))));
}

export function validateReferenceChunk(manifest: ReferenceManifest, index: ReferenceIndex, filename: string, raw: unknown): ReferenceChunk {
  const location = findReferenceCity(manifest, index.provinceSlug, index.citySlug);
  if (!location) throw new Error('省市地区参数无效。');
  if (!chunkPattern.test(filename)) throw new Error('详情分块文件名无效。');
  if (index.snapshotId !== manifest.snapshotId) throw new Error('城市索引与清单快照不一致。');
  const expected = index.records.filter(record => record.chunk === filename);
  if (!expected.length) throw new Error('详情分块未在城市索引中列出。');
  if (!object(raw) || !exactKeys(raw, ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records']) ||
    raw.schemaVersion !== 1 || !Array.isArray(raw.records)) throw new Error('线索详情格式无效。');
  if (raw.snapshotId !== manifest.snapshotId) throw new Error('详情分块与清单快照不一致。');
  if (raw.provinceSlug !== index.provinceSlug || raw.citySlug !== index.citySlug) throw new Error('详情分块地区不一致。');
  if (raw.records.length !== expected.length || !raw.records.every(validDetailRecord) ||
    raw.records.some((record, at) => {
      const item = expected[at];
      return !item || record.id !== item.id || record.sourceRow !== item.sourceRow || record.name !== item.name ||
        record.region !== item.region || record.address !== item.address || record.beds !== item.beds || record.addressStatus !== item.addressStatus ||
        item.creditCode !== undefined && record.creditCode !== item.creditCode;
    })) throw new Error('线索详情与城市索引不一致。');
  return raw as unknown as ReferenceChunk;
}

export async function loadReferenceChunk(manifest: ReferenceManifest, index: ReferenceIndex, filename: string, signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<ReferenceChunk> {
  const location = findReferenceCity(manifest, index.provinceSlug, index.citySlug);
  if (!location) throw new Error('省市地区参数无效。');
  if (!chunkPattern.test(filename)) throw new Error('详情分块文件名无效。');
  if (index.snapshotId !== manifest.snapshotId) throw new Error('城市索引与清单快照不一致。');
  if (!index.records.some(record => record.chunk === filename)) throw new Error('详情分块未在城市索引中列出。');
  const path = dataRoot + location.city.indexPath.slice(0, -'index.v1.json'.length) + filename;
  const raw = await readJson(path, signal, fetcher);
  return validateReferenceChunk(manifest, index, filename, raw);
}

function searchReferenceItems(records: readonly ReferenceSearchItem[], params: ReferenceSearchParams, province: string, city: string): ReferenceSearchResult {
  const issues: string[] = [];
  let q = (params.q ?? '').trim().replace(/\s+/gu, ' ');
  if ([...q].length > 80) {
    q = [...q].slice(0, 80).join('');
    issues.push('搜索词最多80个字符，已截取前80个字符。');
  }
  const requestedPage = String(params.page ?? '1');
  let page = Number(requestedPage);
  if (!/^[1-9]\d*$/.test(requestedPage) || !Number.isSafeInteger(page)) {
    page = 1;
    issues.push('页码无效，已返回第1页。');
  }
  const words = q.split(' ').filter(Boolean);
  const matches = records.filter(record => words.every(word => [record.name, record.address, record.region].some(value => value?.replace(/\s+/gu, '').includes(word))));
  const total = matches.length;
  const pageCount = Math.max(1, Math.ceil(total / 10));
  if (page > pageCount) {
    page = pageCount;
    issues.push('页码超出结果范围，已显示第' + pageCount + '页。');
  }
  return { items: matches.slice((page - 1) * 10, page * 10), total, page, pageCount, province, city, q, issues };
}

export function searchReferenceRecords(index: ReferenceIndex, params: ReferenceSearchParams): ReferenceSearchResult {
  if (index.provinceSlug !== params.province || index.citySlug !== params.city) throw new Error('检索地区与城市索引不一致。');
  return searchReferenceItems(referenceRecordsWithDetailIds(index.records).map(record => ({ ...record, provinceSlug: index.provinceSlug, citySlug: index.citySlug })), params, index.provinceSlug, index.citySlug);
}

export function searchReferenceProvinceRecords(manifest: ReferenceManifest, indexes: ReferenceIndex[], params: ReferenceSearchParams): ReferenceSearchResult {
  const province = manifest.provinces.find(item => item.slug === params.province);
  if (!province || params.city || indexes.length !== province.cities.length) throw new Error('检索省份与城市索引不一致。');
  const byCity = new Map(indexes.map(index => [index.citySlug, index]));
  if (byCity.size !== province.cities.length || province.cities.some(city => {
    const index = byCity.get(city.slug);
    return !index || index.snapshotId !== manifest.snapshotId || index.provinceSlug !== province.slug || index.records.length !== city.count;
  })) throw new Error('检索省份与城市索引不一致。');
  const records = province.cities.flatMap(city => referenceRecordsWithDetailIds(byCity.get(city.slug)!.records).map(record => ({ ...record, provinceSlug: province.slug, citySlug: city.slug })));
  if (records.length !== province.count || new Set(records.map(record => record.sourceRow)).size !== records.length ||
    new Set(records.map(record => record.id)).size !== records.length) throw new Error('省级线索索引存在重复或缺失。');
  records.sort((a, b) => a.sourceRow - b.sourceRow);
  return searchReferenceItems(records, params, province.slug, '');
}

export function searchReferenceNationalRecords(index: ReferenceNationalSearchIndex, params: ReferenceSearchParams): ReferenceSearchResult {
  return searchReferenceItems(referenceRecordsWithDetailIds(index.records), params, '', '');
}

export function referenceListHref(params: ReferenceSearchParams): string {
  const query = new URLSearchParams();
  if (params.province && slugPattern.test(params.province)) query.set('province', params.province);
  if (params.city && params.province && slugPattern.test(params.province) && slugPattern.test(params.city)) query.set('city', params.city);
  if (params.q) query.set('q', params.q);
  if (Number(params.page) > 1) query.set('page', String(params.page));
  return listPath + (query.size ? '?' + query : '');
}

export function safeReferenceReturnPath(from: string | null): string {
  if (from === '/') return '/';
  const card = from && from.length <= 1536
    ? /^(\/quanguo\/cankao\/[^#\r\n]*)#(ref-card-[a-z0-9-]{1,120})$/.exec(from)
    : null;
  if (card) {
    const validated = safeReferenceReturnPath(card[1]);
    return validated !== listPath ? validated + '#' + card[2] : listPath;
  }
  if (!from || from.length > 1536) return listPath;
  if (from.startsWith('/?') && !/[#\r\n]/.test(from)) {
    const params = new URLSearchParams(from.slice(2));
    const allowed = new Set(['province', 'city', 'page']);
    const seen = new Set<string>();
    for (const [key, value] of params) {
      if (!allowed.has(key) || seen.has(key)) return listPath;
      if ((key === 'province' || key === 'city') && (value.length > 80 || !slugPattern.test(value))) return listPath;
      if (key === 'page' && (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value)))) return listPath;
      seen.add(key);
    }
    return seen.has('province') && seen.has('city') ? listPath + '?' + params.toString() : listPath;
  }
  const provincePage = /^\/quanguo\/cankao\/sheng\/([a-z0-9]+(?:-[a-z0-9]+)*)(?:\/page\/([1-9]\d*))?\/$/.exec(from);
  if (provincePage) return !provincePage[2] || Number.isSafeInteger(Number(provincePage[2])) ? from : listPath;
  if (!/^\/quanguo\/cankao\/(?:\?[^#\r\n]*)?$/.test(from)) return listPath;
  const query = from.slice(listPath.length);
  if (!query) return listPath;
  const params = new URLSearchParams(query.slice(1));
  const allowed = new Set(['province', 'city', 'q', 'page']);
  const seen = new Set<string>();
  for (const [key, value] of params) {
    if (!allowed.has(key) || seen.has(key)) return listPath;
    if ((key === 'province' || key === 'city') && (value.length > 80 || !slugPattern.test(value))) return listPath;
    if (key === 'q' && ([...value].length > 80 || /[\u0000-\u001f\u007f]/u.test(value))) return listPath;
    if (key === 'page' && (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value)))) return listPath;
    seen.add(key);
  }
  if (seen.has('city') && !seen.has('province')) return listPath;
  return from;
}
