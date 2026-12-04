import { sitePath } from './site-path';
import type {
  VerifiedSubjectChunk, VerifiedSubjectCity, VerifiedSubjectIndex, VerifiedSubjectIndexRecord,
  VerifiedSubjectManifest, VerifiedSubjectProvince, VerifiedSubjectRecord, VerifiedSubjectTrust,
} from './verified-subject-types';
import { VERIFIED_SUBJECT_FIELDS, VERIFIED_SUBJECT_INDEX_FIELDS } from './verified-subject-types';

const root = '/data/verified-subjects/';
const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const indexPathPattern = /^p-[0-9a-f]{12}\/c-[0-9a-f]{12}\/index\.v1\.json$/;
const chunkPattern = /^chunk-\d{3,}\.v1\.json$/;
const idPattern = /^vs-[0-9a-f]{12}$/;
const codePattern = /^[0-9A-Z]{18}$/;
const listPath = '/quanguo/gongshang/';
const PAGE_SIZE = 20;

export interface VerifiedSubjectSearchParams {
  q?: string;
  trust?: string;
  page?: string | number;
}

export interface VerifiedSubjectSearchResult {
  q: string;
  trust: VerifiedSubjectTrust | '';
  items: VerifiedSubjectIndexRecord[];
  total: number;
  page: number;
  pageCount: number;
  issues: string[];
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function count(value: unknown): value is number {
  return Number.isSafeInteger(value) && (value as number) >= 0;
}

function safeText(value: unknown, max: number): value is string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= max;
}

function exactKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  const actual = Object.keys(value).sort();
  const expected = [...keys].sort();
  return actual.length === expected.length && actual.every((key, index) => key === expected[index]);
}

function isTrust(value: unknown): value is VerifiedSubjectTrust {
  return value === 'verified' || value === 'code-only';
}

function validSource(raw: unknown): boolean {
  if (!object(raw) || !exactKeys(raw, ['id', 'filename', 'sha256', 'bytes', 'rowCount', 'asOf'])) return false;
  return safeText(raw.id, 80) && safeText(raw.filename, 200) && !/[\\/]/.test(raw.filename as string) &&
    typeof raw.sha256 === 'string' && /^[0-9a-f]{64}$/.test(raw.sha256) &&
    count(raw.bytes) && count(raw.rowCount) &&
    (raw.asOf === null || safeText(raw.asOf, 20));
}

function validCity(raw: unknown): raw is VerifiedSubjectCity {
  if (!object(raw) || !exactKeys(raw, ['slug', 'name', 'count', 'verifiedCount', 'codeOnlyCount', 'indexPath'])) return false;
  if (!safeText(raw.slug, 80) || !slugPattern.test(raw.slug as string) || !safeText(raw.name, 80)) return false;
  if (!count(raw.count) || !count(raw.verifiedCount) || !count(raw.codeOnlyCount)) return false;
  if ((raw.verifiedCount as number) + (raw.codeOnlyCount as number) !== raw.count) return false;
  return safeText(raw.indexPath, 200) && indexPathPattern.test(raw.indexPath as string);
}

export function validVerifiedSubjectManifest(raw: unknown): raw is VerifiedSubjectManifest {
  if (!object(raw) || !exactKeys(raw, [
    'schemaVersion', 'dataset', 'snapshotId', 'exportedAt', 'registryType', 'evidenceGate',
    'rowCount', 'verifiedCount', 'codeOnlyCount', 'withheldCount', 'source', 'provinces',
  ])) return false;
  if (raw.schemaVersion !== 1 || raw.dataset !== 'verified-subjects') return false;
  if (!safeText(raw.snapshotId, 40) || !/^v1-[0-9a-f]{16}$/.test(raw.snapshotId as string)) return false;
  if (!safeText(raw.exportedAt, 20) || !safeText(raw.registryType, 40) || !safeText(raw.evidenceGate, 40)) return false;
  if (!count(raw.rowCount) || !count(raw.verifiedCount) || !count(raw.codeOnlyCount) || !count(raw.withheldCount)) return false;
  if ((raw.verifiedCount as number) + (raw.codeOnlyCount as number) !== raw.rowCount) return false;
  if (!validSource(raw.source) || !Array.isArray(raw.provinces) || raw.provinces.length === 0) return false;
  const provinces = raw.provinces;
  if (!provinces.every(province => object(province) &&
    exactKeys(province, ['slug', 'name', 'count', 'verifiedCount', 'codeOnlyCount', 'cities']) &&
    safeText(province.slug, 80) && slugPattern.test(province.slug as string) &&
    safeText(province.name, 80) && count(province.count) && count(province.verifiedCount) &&
    count(province.codeOnlyCount) && Array.isArray(province.cities) && province.cities.length > 0 &&
    province.cities.every(validCity) &&
    new Set(province.cities.map(city => (city as VerifiedSubjectCity).slug)).size === province.cities.length &&
    province.cities.reduce((sum, city) => sum + (city as VerifiedSubjectCity).count, 0) === province.count)) return false;
  return new Set(provinces.map(province => province.slug)).size === provinces.length &&
    provinces.reduce((sum, province) => sum + (province as VerifiedSubjectProvince).count, 0) === raw.rowCount &&
    provinces.reduce((sum, province) => sum + (province as VerifiedSubjectProvince).verifiedCount, 0) === raw.verifiedCount;
}

export function isVerifiedSubjectIndexRecord(raw: unknown): raw is VerifiedSubjectIndexRecord {
  if (!object(raw) || !exactKeys(raw, VERIFIED_SUBJECT_INDEX_FIELDS)) return false;
  return typeof raw.id === 'string' && idPattern.test(raw.id) &&
    Number.isSafeInteger(raw.rowNumber) && (raw.rowNumber as number) >= 2 &&
    safeText(raw.name, 160) && (raw.district === null || safeText(raw.district, 80)) &&
    typeof raw.creditCode === 'string' && codePattern.test(raw.creditCode) &&
    isTrust(raw.trust) && typeof raw.chunk === 'string' && chunkPattern.test(raw.chunk);
}

export function isVerifiedSubjectDetailRecord(raw: unknown): raw is VerifiedSubjectRecord {
  if (!object(raw) || !exactKeys(raw, VERIFIED_SUBJECT_FIELDS)) return false;
  if (typeof raw.id !== 'string' || !idPattern.test(raw.id)) return false;
  if (!Number.isSafeInteger(raw.rowNumber) || (raw.rowNumber as number) < 2) return false;
  if (!safeText(raw.name, 160) || !safeText(raw.province, 80) || !safeText(raw.city, 80)) return false;
  if (raw.district !== null && !safeText(raw.district, 80)) return false;
  if (typeof raw.creditCode !== 'string' || !codePattern.test(raw.creditCode)) return false;
  if (!isTrust(raw.trust) || !safeText(raw.matchBasis, 200)) return false;
  const optionalText = ['subjectName', 'subjectType', 'registrationStatus', 'legalRepresentative',
    'establishedAt', 'registeredAddress', 'matchLevel', 'geoConsistency', 'facilityAddress'];
  if (!optionalText.every(key => raw[key] === null || safeText(raw[key], 300))) return false;
  const optionalNumber = ['registeredCapitalWan', 'insuredPersons', 'bedsTotal'];
  if (!optionalNumber.every(key => raw[key] === null ||
    (typeof raw[key] === 'number' && Number.isFinite(raw[key] as number) && (raw[key] as number) >= 0))) return false;
  // A verified record must carry the profile fields that justify the tier; a code-only
  // record must never carry them.
  const profileKeys = ['subjectName', 'subjectType', 'registrationStatus', 'legalRepresentative'];
  return raw.trust === 'verified'
    ? raw.subjectName !== null && raw.subjectType !== null
    : profileKeys.every(key => raw[key] === null);
}

async function readJson(path: string, signal: AbortSignal, fetcher: typeof fetch): Promise<unknown> {
  const response = await fetcher(sitePath(path), { signal });
  if (!response.ok) throw new Error('可信工商主体数据读取失败（HTTP ' + response.status + '）。');
  try {
    return await response.json();
  } catch (cause) {
    throw new Error('可信工商主体数据不是有效 JSON。', { cause });
  }
}

export async function loadVerifiedSubjectManifest(
  signal: AbortSignal, fetcher: typeof fetch = fetch,
): Promise<VerifiedSubjectManifest> {
  const raw = await readJson(root + 'manifest.v1.json', signal, fetcher);
  if (!validVerifiedSubjectManifest(raw)) throw new Error('可信工商主体清单格式无效。');
  return raw;
}

export function findVerifiedCity(
  manifest: VerifiedSubjectManifest, provinceSlug: string, citySlug: string,
): { province: VerifiedSubjectProvince; city: VerifiedSubjectCity } | null {
  if (!slugPattern.test(provinceSlug) || !slugPattern.test(citySlug)) return null;
  const province = manifest.provinces.find(item => item.slug === provinceSlug);
  const city = province?.cities.find(item => item.slug === citySlug);
  return province && city ? { province, city } : null;
}

export async function loadVerifiedCityIndex(
  manifest: VerifiedSubjectManifest, provinceSlug: string, citySlug: string,
  signal: AbortSignal, fetcher: typeof fetch = fetch,
): Promise<VerifiedSubjectIndex> {
  const location = findVerifiedCity(manifest, provinceSlug, citySlug);
  if (!location || !indexPathPattern.test(location.city.indexPath)) throw new Error('省市地区参数无效。');
  const raw = await readJson(root + location.city.indexPath, signal, fetcher);
  if (!object(raw) || raw.schemaVersion !== 1 || !Array.isArray(raw.records)) throw new Error('可信工商主体城市索引格式无效。');
  if (raw.snapshotId !== manifest.snapshotId) throw new Error('城市索引与清单快照不一致。');
  if (raw.provinceSlug !== provinceSlug || raw.citySlug !== citySlug) throw new Error('城市索引地区不一致。');
  if (raw.records.length !== location.city.count || !raw.records.every(isVerifiedSubjectIndexRecord)) {
    throw new Error('可信工商主体城市索引格式无效。');
  }
  const ids = new Set(raw.records.map(record => (record as VerifiedSubjectIndexRecord).id));
  if (ids.size !== raw.records.length) throw new Error('城市索引记录标识重复。');
  return raw as unknown as VerifiedSubjectIndex;
}

export async function loadVerifiedChunk(
  manifest: VerifiedSubjectManifest, index: VerifiedSubjectIndex, filename: string,
  signal: AbortSignal, fetcher: typeof fetch = fetch,
): Promise<VerifiedSubjectChunk> {
  const location = findVerifiedCity(manifest, index.provinceSlug, index.citySlug);
  if (!location || !chunkPattern.test(filename)) throw new Error('详情分块文件名无效。');
  if (index.snapshotId !== manifest.snapshotId) throw new Error('城市索引与清单快照不一致。');
  const path = root + location.city.indexPath.slice(0, -'index.v1.json'.length) + filename;
  const raw = await readJson(path, signal, fetcher);
  if (!object(raw) || raw.schemaVersion !== 1 || !Array.isArray(raw.records)) throw new Error('可信工商主体详情格式无效。');
  if (raw.snapshotId !== manifest.snapshotId) throw new Error('详情分块与清单快照不一致。');
  if (raw.provinceSlug !== index.provinceSlug || raw.citySlug !== index.citySlug) throw new Error('详情分块地区不一致。');
  if (!raw.records.every(isVerifiedSubjectDetailRecord)) throw new Error('可信工商主体详情格式无效。');
  const expected = index.records.filter(record => record.chunk === filename).map(record => record.id).sort();
  const actual = raw.records.map(record => (record as VerifiedSubjectRecord).id).sort();
  if (expected.length !== actual.length || expected.some((id, position) => id !== actual[position])) {
    throw new Error('详情分块与城市索引记录不一致。');
  }
  return raw as unknown as VerifiedSubjectChunk;
}

export function findVerifiedRecord(
  records: readonly VerifiedSubjectIndexRecord[], id: string,
): VerifiedSubjectIndexRecord | null {
  if (!idPattern.test(id)) return null;
  const record = records.find(item => item.id === id);
  return record && chunkPattern.test(record.chunk) ? record : null;
}

export function searchVerifiedSubjects(
  records: readonly VerifiedSubjectIndexRecord[], params: VerifiedSubjectSearchParams,
): VerifiedSubjectSearchResult {
  const issues: string[] = [];
  let q = (params.q ?? '').trim().replace(/\s+/gu, ' ');
  if ([...q].length > 60) {
    q = [...q].slice(0, 60).join('');
    issues.push('搜索词最多 60 个字符，已截取前 60 个字符。');
  }
  let trust: VerifiedSubjectTrust | '' = '';
  if (params.trust) {
    if (isTrust(params.trust)) trust = params.trust;
    else issues.push('可信层级参数无效，已恢复为全部。');
  }
  const requestedPage = String(params.page ?? '1');
  let page = Number(requestedPage);
  if (!/^[1-9]\d*$/.test(requestedPage) || !Number.isSafeInteger(page)) {
    page = 1;
    issues.push('页码无效，已返回第 1 页。');
  }
  const terms = q.toLocaleLowerCase('zh-CN').split(' ').filter(Boolean);
  const matches = records.filter(record => {
    if (trust && record.trust !== trust) return false;
    if (terms.length === 0) return true;
    const fields = [record.name, record.district ?? '', record.creditCode]
      .map(value => value.replace(/\s+/gu, '').toLocaleLowerCase('zh-CN'));
    return terms.every(term => fields.some(value => value.includes(term)));
  });
  const total = matches.length;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (page > pageCount) {
    page = pageCount;
    issues.push('页码超出结果范围，已显示第 ' + pageCount + ' 页。');
  }
  return {
    q, trust, total, page, pageCount, issues,
    items: matches.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE),
  };
}

export function verifiedSubjectListHref(provinceSlug: string | null, params: VerifiedSubjectSearchParams & { city?: string } = {}): string {
  if (!provinceSlug || !slugPattern.test(provinceSlug)) return listPath;
  const city = params.city && slugPattern.test(params.city) ? params.city : '';
  const query = new URLSearchParams();
  if (city) query.set('city', city);
  for (const key of ['q', 'trust'] as const) if (params[key]) query.set(key, String(params[key]));
  if (Number(params.page) > 1) query.set('page', String(Number(params.page)));
  query.set('province', provinceSlug);
  return listPath + '?' + query;
}

export function safeVerifiedReturnPath(from: string | null): string {
  if (!from || from.length > 512 || !/^\/quanguo\/gongshang\/(?:\?[^#\r\n]*)?$/.test(from)) return listPath;
  const query = from.slice(listPath.length);
  if (!query) return listPath;
  const params = new URLSearchParams(query.slice(1));
  const allowed = new Set(['province', 'city', 'q', 'trust', 'page']);
  const seen = new Set<string>();
  for (const [key, value] of params) {
    if (!allowed.has(key) || seen.has(key)) return listPath;
    if ((key === 'province' || key === 'city') && !slugPattern.test(value)) return listPath;
    if (key === 'page' && (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value)))) return listPath;
    seen.add(key);
  }
  if (seen.has('city') && !seen.has('province')) return listPath;
  return from;
}
