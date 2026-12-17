import { compactSearchText, searchTerms } from './search-keywords';
import type { McaPreviewIndexRecord } from './mca-preview-types';

type SearchableRecord = Pick<McaPreviewIndexRecord, 'mcaId' | 'name' | 'address' | 'regionPath' | 'facilityTypeLabel'>;

export interface McaPreviewSelection { province: string; city: string; type: string; q: string }
export interface McaPreviewSearchResult<T extends SearchableRecord> {
  items: T[];
  total: number;
  page: number;
  pageCount: number;
  selected: McaPreviewSelection;
  provinces: string[];
  cities: string[];
  types: string[];
  issues: string[];
}

export const MCA_PREVIEW_PAGE_SIZE = 10;

function regionParts(path: string | null): string[] {
  return path?.split('/').map(part => part.trim()).filter(Boolean) ?? [];
}

function sorted(values: Set<string>): string[] {
  return [...values].sort((a, b) => a.localeCompare(b, 'zh-CN'));
}

interface PrecomputedRow {
  province: string;
  city: string;
  type: string;
  /** name / address 已分别转小写，供关键词匹配直接使用。 */
  searchName: string;
  searchAddress: string;
  searchRegion: string;
}

interface PrecomputedIndex {
  rows: PrecomputedRow[];
  provinces: string[];
  /** 已排序的省份 -> 已排序城市列表。 */
  citiesByProvince: Map<string, string[]>;
  typesByScope: Map<string, string[]>;
}

/** 同一 records 数组的派生数据只算一次，避免每次筛选/翻页都重复拆分和排序。 */
const precomputeCache = new WeakMap<readonly SearchableRecord[], PrecomputedIndex>();

function precompute(records: readonly SearchableRecord[]): PrecomputedIndex {
  const cached = precomputeCache.get(records);
  if (cached) return cached;
  const rows: PrecomputedRow[] = new Array(records.length);
  const provinceValues = new Set<string>();
  const cityValues = new Map<string, Set<string>>();
  const typeValues = new Map<string, Set<string>>();
  const addType = (scope: string, type: string) => {
    let values = typeValues.get(scope);
    if (!values) { values = new Set(); typeValues.set(scope, values); }
    values.add(type);
  };
  // 每条记录只拆分一次地区，同时聚合各范围选项，避免按每个城市重新扫描全表。
  for (let index = 0; index < records.length; index++) {
    const row = records[index];
    const parts = regionParts(row.regionPath);
    const province = parts[0] ?? '';
    const city = parts[1] ?? '';
    const type = row.facilityTypeLabel ?? '';
    rows[index] = {
      province, city, type,
      searchName: compactSearchText(row.name),
      searchAddress: compactSearchText(row.address),
      searchRegion: compactSearchText(parts.join('/')),
    };
    if (province) {
      provinceValues.add(province);
      let cities = cityValues.get(province);
      if (!cities) { cities = new Set(); cityValues.set(province, cities); }
      if (city) cities.add(city);
    }
    if (type.trim()) {
      addType('', type);
      if (province) addType(province, type);
      if (province && city) addType(province + '/' + city, type);
    }
  }
  const provinces = sorted(provinceValues);
  const citiesByProvince = new Map([...cityValues].map(([province, cities]) => [province, sorted(cities)]));
  const typesByScope = new Map([...typeValues].map(([scope, types]) => [scope, sorted(types)]));
  const index: PrecomputedIndex = { rows, provinces, citiesByProvince, typesByScope };
  precomputeCache.set(records, index);
  return index;
}

/** 省份按中文排序后的第一个城市；省份不存在时返回空串。 */
export function defaultCityForProvince<T extends SearchableRecord>(records: readonly T[], province: string): string {
  if (!province) return '';
  return precompute(records).citiesByProvince.get(province)?.[0] ?? '';
}

function one(params: URLSearchParams, key: string, issues: string[]): string {
  const values = params.getAll(key);
  if (values.length > 1) {
    issues.push(key + ' 条件重复，已忽略。');
    return '';
  }
  return values[0]?.trim() ?? '';
}

/** These filters use only observed, human-labelled preview fields. */
export function filterMcaPreviewRecords<T extends SearchableRecord>(
  records: readonly T[], params: URLSearchParams, acceptRecord?: (record: T) => boolean,
): McaPreviewSearchResult<T> {
  const issues: string[] = [];
  const precomputed = precompute(records);
  const provinces = precomputed.provinces;
  const requestedProvince = one(params, 'province', issues);
  const province = provinces.includes(requestedProvince) ? requestedProvince : '';
  if (requestedProvince && !province) issues.push('省份不在当前观察快照中，已忽略。');
  const cities = province ? precomputed.citiesByProvince.get(province) ?? [] : [];
  const requestedCity = one(params, 'city', issues);
  const city = province && cities.includes(requestedCity) ? requestedCity : '';
  if (requestedCity && !city) issues.push('城市不在所选省份的观察记录中，已忽略。');
  const scopeKey = city ? province + '/' + city : province;
  const types = precomputed.typesByScope.get(scopeKey) ?? [];
  const requestedType = one(params, 'type', issues);
  const type = types.includes(requestedType) ? requestedType : '';
  if (requestedType && !type) issues.push('设施类型在当前范围无可核对原标签，已忽略。');
  let q = one(params, 'q', issues).replace(/\s+/gu, ' ');
  if ([...q].length > 80) {
    q = [...q].slice(0, 80).join('');
    issues.push('关键词超过 80 字，已截取。');
  }
  const words = searchTerms(q);
  const matched: T[] = [];
  for (let index = 0; index < records.length; index++) {
    const row = precomputed.rows[index];
    if (province && row.province !== province) continue;
    if (city && row.city !== city) continue;
    if (type && row.type !== type) continue;
    if (words.length > 0 && !words.every(word => row.searchName.includes(word) || row.searchAddress.includes(word) || row.searchRegion.includes(word))) continue;
    if (acceptRecord && !acceptRecord(records[index])) continue;
    matched.push(records[index]);
  }
  const total = matched.length;
  const pageCount = Math.max(1, Math.ceil(total / MCA_PREVIEW_PAGE_SIZE));
  const rawPage = one(params, 'page', issues);
  let page = 1;
  if (rawPage) {
    const numeric = Number(rawPage);
    if (!/^[1-9]\d*$/.test(rawPage) || !Number.isSafeInteger(numeric)) issues.push('页码无效，已返回第 1 页。');
    else if (numeric > pageCount) { page = pageCount; issues.push('页码超出范围，已显示第 ' + pageCount + ' 页。'); }
    else page = numeric;
  }
  return {
    items: matched.slice((page - 1) * MCA_PREVIEW_PAGE_SIZE, page * MCA_PREVIEW_PAGE_SIZE), total, page, pageCount,
    selected: { province, city, type, q }, provinces, cities, types, issues,
  };
}

export function mcaPreviewDetailHref(mcaId: string): string {
  return '/quanguo/mca-preview/' + encodeURIComponent(mcaId) + '/';
}

export function mcaOfficialDetailHref(mcaId: string): string {
  return 'https://yanglao.mca.gov.cn/?#/index/orgServicesDetail?axbe0001=' + encodeURIComponent(mcaId) + '&parentRoute=institutionList&tagValue=3';
}

/** Accept only this preview's list route and reconstruct a small, known query. */
export function safeMcaPreviewReturnPath(from: string | null): string {
  const root = '/quanguo/mca-preview/';
  if (!from || !from.startsWith(root)) return root;
  try {
    const origin = 'https://preview.invalid';
    const parsed = new URL(from, origin);
    if (parsed.origin !== origin || parsed.pathname !== root || parsed.hash) return root;
    const clean = new URLSearchParams();
    for (const key of ['province', 'city', 'type', 'q', 'page']) {
      const values = parsed.searchParams.getAll(key);
      if (values.length !== 1 || !values[0] || [...values[0]].length > 80) continue;
      if (key === 'page' && !/^[1-9]\d*$/.test(values[0])) continue;
      clean.set(key, values[0]);
    }
    return root + (clean.size ? '?' + clean.toString() : '');
  } catch {
    return root;
  }
}
