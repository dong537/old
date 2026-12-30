import type { McaCatalogCsvFields } from './mca-catalog-types';

export interface HomeServiceRecord {
  id: string;
  name: string;
  province: string;
  city: string;
  area: string;
  address: string | null;
  categories: string[];
  projects: string[];
  evidence: ('服务类别' | '上门服务项目')[];
  updatedAtLocal: string;
  collectorStatus: 'ok' | 'stale';
}

export interface NationalHomeServiceCatalog {
  snapshotId: string;
  exportDate: string;
  provinces: string[];
  records: HomeServiceRecord[];
}

type HomeServiceSource = Pick<McaCatalogCsvFields,
  'org_id' | 'name' | 'area' | 'address' | 'services' | 'home_service_project' | 'updated_at' | 'status'>;

/** 只投影来源明示的类别或项目，不根据名称、标签或零元收费推断服务能力。 */
export function projectHomeService(index: { mcaId: string; regionPath: string | null }, source: HomeServiceSource): HomeServiceRecord | null {
  if (index.mcaId !== source.org_id) throw new Error('上门服务投影的平台 ID 与详情不一致。');
  const categories = (source.services ?? []).filter(value => /上门|居家/.test(value));
  const projects = [...new Set((source.home_service_project ?? '').split(/[,，、;；\n]+/).map(value => value.trim()).filter(Boolean))];
  if (categories.length === 0 && projects.length === 0) return null;
  const region = (index.regionPath ?? '').split('/').map(value => value.trim()).filter(Boolean);
  if (!region[0]) throw new Error('上门服务投影缺少可识别的机构地区：' + source.org_id);
  return {
    id: source.org_id, name: source.name, province: region[0], city: region[1] ?? '',
    area: source.area, address: source.address, categories, projects,
    evidence: [...(categories.length ? ['服务类别' as const] : []), ...(projects.length ? ['上门服务项目' as const] : [])],
    updatedAtLocal: source.updated_at, collectorStatus: source.status,
  };
}

export interface HomeServiceSelection { q: string; province: string; city: string; item: string }

const sortedUnique = (values: string[]) => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN'));

export const HOME_SERVICE_PAGE_SIZE = 10;

export function parseHomeServiceSelection(params: URLSearchParams): HomeServiceSelection {
  return {
    q: (params.get('q') ?? '').trim().slice(0, 80),
    province: (params.get('province') ?? '').trim().slice(0, 64),
    city: (params.get('city') ?? '').trim().slice(0, 64),
    item: (params.get('item') ?? '').trim().slice(0, 64),
  };
}

export function homeServicePage(total: number, rawPage: string | null) {
  const pageCount = Math.max(1, Math.ceil(total / HOME_SERVICE_PAGE_SIZE));
  const page = Math.min(pageCount, rawPage && /^[1-9]\d{0,4}$/.test(rawPage) ? Number(rawPage) : 1);
  return { page, pageCount };
}

export function selectHomeServiceMatches(records: readonly HomeServiceRecord[], selected: HomeServiceSelection, rawPage: string | null) {
  const words = selected.q.toLocaleLowerCase('zh-CN').split(/\s+/).filter(Boolean);
  const matches = records.filter(record =>
    (!selected.province || record.province === selected.province) &&
    (!selected.city || record.city === selected.city) &&
    (!selected.item || record.projects.includes(selected.item)) &&
    words.every(word => [record.name, record.area, record.address ?? '', ...record.categories, ...record.projects].join(' ').toLocaleLowerCase('zh-CN').includes(word)),
  );
  const { page, pageCount } = homeServicePage(matches.length, rawPage);
  return { total: matches.length, page, pageCount, items: matches.slice((page - 1) * HOME_SERVICE_PAGE_SIZE, page * HOME_SERVICE_PAGE_SIZE) };
}

export type HomeServiceMatches = ReturnType<typeof selectHomeServiceMatches>;

export function filterHomeServices(records: readonly HomeServiceRecord[], params: URLSearchParams) {
  const selected = parseHomeServiceSelection(params);
  const provinces = sortedUnique(records.map(record => record.province));
  const regional = records.filter(record => !selected.province || record.province === selected.province);
  const cities = sortedUnique(regional.map(record => record.city));
  const projects = sortedUnique(records.flatMap(record => record.projects));
  return { selected, provinces, cities, projects, ...selectHomeServiceMatches(regional, selected, params.get('page')) };
}

export function homeServiceListHref(selected: HomeServiceSelection, page = 1, recordsView = false): string {
  const params = new URLSearchParams();
  for (const key of ['q', 'province', 'city', 'item'] as const) if (selected[key]) params.set(key, selected[key]);
  if (page > 1) params.set('page', String(page));
  if (recordsView) {
    params.set('view','records');
    if (!selected.province) params.set('province','');
  }
  return '/quanguo/shangmen/' + (params.size ? '?' + params.toString() : '');
}

export function isSuspiciousSourceAddress(address: string | null): boolean {
  if (!address) return false;
  const compact = address.replace(/[\s()+（）-]/g, '');
  return /^1[3-9]\d{9}$/.test(compact) || /^(?:400|800)\d{7}$/.test(compact);
}

export interface HomeServiceDetailFacts {
  serviceTime: string | null;
  serviceRange: string | null;
  serviceRangeNote: string | null;
  feeText: string | null;
}

const nullableText = (value: unknown): string | null => typeof value === 'string' && value.trim() ? value.trim() : null;
const nullableNumber = (value: unknown): number | null => typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null;

/** 浏览器端按平台 ID 推导既有公开详情路径，不把详情路径复制进 9,956 条首屏目录。 */
export async function homeServiceDetailPath(id: string): Promise<string> {
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(id)) throw new Error('上门服务详情标识无效。');
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(id));
  const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
  return `/data/mca-catalog/details/${hex}.v1.json`;
}

/** 只读取上门服务页所需的公开字段；null 始终表示来源未公开，不按 0 处理。 */
export function mapHomeServiceDetail(value: unknown, expectedId: string): HomeServiceDetailFacts {
  if (!value || typeof value !== 'object') throw new Error('上门服务详情结构无效。');
  const detail = value as Record<string, unknown>;
  if (detail.schemaVersion !== 1 || detail.sourceKind !== 'csv' || detail.mcaId !== expectedId ||
    !detail.fields || typeof detail.fields !== 'object' || (detail.fields as Record<string, unknown>).org_id !== expectedId) {
    throw new Error('上门服务详情标识或来源不一致。');
  }
  const fields = detail.fields as Record<string, unknown>;
  const min = nullableNumber(fields.home_fee_time_min);
  const max = nullableNumber(fields.home_fee_time_max);
  const feeText = min === null && max === null ? null : min !== null && max !== null ?
    (min === max ? `${min.toLocaleString('zh-CN')} 元/次` : `${min.toLocaleString('zh-CN')}—${max.toLocaleString('zh-CN')} 元/次`) :
    min !== null ? `${min.toLocaleString('zh-CN')} 元/次起` : `最高 ${max!.toLocaleString('zh-CN')} 元/次`;
  return {
    serviceTime: nullableText(fields.service_time),
    serviceRange: nullableText(fields.service_radius),
    serviceRangeNote: nullableText(fields.service_radius_explain),
    feeText,
  };
}
