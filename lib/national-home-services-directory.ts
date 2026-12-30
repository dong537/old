import { HOME_SERVICE_PAGE_SIZE, homeServicePage, selectHomeServiceMatches, type HomeServiceRecord, type HomeServiceSelection, type NationalHomeServiceCatalog } from './national-home-services';
import { sitePath } from './site-path';

const pagesPerShard = 10;
export const HOME_SERVICE_SHARD_SIZE = HOME_SERVICE_PAGE_SIZE * pagesPerShard;

export function summarizeHomeServiceDirectory(catalog: NationalHomeServiceCatalog) {
  const byProvince = new Map<string, { cities: Set<string>; count: number }>();
  const projects = new Set<string>();
  for (const record of catalog.records) {
    let region = byProvince.get(record.province);
    if (!region) {
      region = { cities: new Set<string>(), count: 0 };
      byProvince.set(record.province, region);
    }
    region.count++;
    if (record.city) region.cities.add(record.city);
    for (const project of record.projects) projects.add(project);
  }
  const sortNames = (names: Set<string>) => [...names].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  return {
    snapshotId: catalog.snapshotId,
    exportDate: catalog.exportDate,
    total: catalog.records.length,
    projects: sortNames(projects),
    regions: catalog.provinces.map((name, index) => {
      const region = byProvince.get(name);
      return { name, cities: sortNames(region?.cities ?? new Set<string>()), count: region?.count ?? 0, file: `region-${index + 1}.v1.json` };
    }),
  };
}

export type HomeServiceDirectorySummary = ReturnType<typeof summarizeHomeServiceDirectory>;

interface HomeServiceShard {
  file: string;
  count: number;
  region?: string;
  start?: number;
}

export function homeServicePageFile(block: number): string {
  return `page-${block}.v1.json`;
}

export function homeServiceShard(summary: HomeServiceDirectorySummary, selection: HomeServiceSelection, rawPage: string | null): HomeServiceShard | null {
  if (selection.item && !summary.projects.includes(selection.item)) return null;
  if (selection.province) {
    const region = summary.regions.find(region => region.name === selection.province);
    if (!region || (selection.city && !region.cities.includes(selection.city))) return null;
    return { file: region.file, count: region.count, region: region.name };
  }
  if (selection.q || selection.city || selection.item) return { file: 'national.v1.json', count: summary.total };

  const { page } = homeServicePage(summary.total, rawPage);
  if (page === 1) return null;
  const block = Math.ceil(page / pagesPerShard);
  const start = (block - 1) * HOME_SERVICE_SHARD_SIZE;
  return { file: homeServicePageFile(block), count: Math.min(HOME_SERVICE_SHARD_SIZE, summary.total - start), start };
}

export function homeServiceShardMatches(records: HomeServiceRecord[], shard: HomeServiceShard, total: number, selection: HomeServiceSelection, rawPage: string | null) {
  if (shard.start === undefined) return selectHomeServiceMatches(records, selection, rawPage);
  const { page, pageCount } = homeServicePage(total, rawPage);
  const offset = (page - 1) * HOME_SERVICE_PAGE_SIZE - shard.start;
  return { total, page, pageCount, items: records.slice(offset, offset + HOME_SERVICE_PAGE_SIZE) };
}

/** Use tuples to keep the on-demand search download small. The UI derives collection evidence from its source fields. */
export function homeServiceShardRow(record: HomeServiceRecord) {
  return [record.id, record.name, record.province, record.city, record.area, record.address,
    record.categories, record.projects, record.updatedAtLocal, record.collectorStatus] as const;
}

function parseHomeServiceShardRow(value: unknown): HomeServiceRecord {
  if (!Array.isArray(value) || value.length !== 10) throw new Error('上门服务记录格式无效。');
  const [id, name, province, city, area, address, categories, projects, updatedAtLocal, collectorStatus] = value;
  const textList = (entry: unknown): entry is string[] => Array.isArray(entry) && entry.every(item => typeof item === 'string');
  if (typeof id !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(id) || typeof name !== 'string' ||
    typeof province !== 'string' || typeof city !== 'string' || typeof area !== 'string' ||
    (address !== null && typeof address !== 'string') || !textList(categories) || !textList(projects) ||
    (!categories.length && !projects.length) || typeof updatedAtLocal !== 'string' ||
    (collectorStatus !== 'ok' && collectorStatus !== 'stale')) throw new Error('上门服务记录字段无效。');
  return { id, name, province, city, area, address, categories, projects, updatedAtLocal, collectorStatus,
    evidence: [...(categories.length ? ['服务类别' as const] : []), ...(projects.length ? ['上门服务项目' as const] : [])] };
}

// Only completed, validated shard data is shared. An in-flight request may carry
// a caller-owned AbortSignal, so caching that Promise would let an aborted page
// cancel a later page that needs the same shard.
const shardCache = new Map<string, HomeServiceRecord[]>();

export function loadHomeServiceShard(shard: HomeServiceShard, snapshotId: string, signal?: AbortSignal): Promise<HomeServiceRecord[]> {
  const url = sitePath(`/quanguo/shangmen/records/${shard.file}`) + '?snapshot=' + encodeURIComponent(snapshotId);
  const cached = shardCache.get(url);
  if (cached) return Promise.resolve(cached);
  return fetch(url, { signal }).then(async response => {
    if (!response.ok) throw new Error('上门服务资料读取失败。');
    const data = await response.json();
    if (!data || data.schemaVersion !== 1 || data.snapshotId !== snapshotId || data.file !== shard.file ||
      !Array.isArray(data.records) || data.records.length !== shard.count) throw new Error('上门服务资料与当前快照不一致。');
    const records: HomeServiceRecord[] = data.records.map(parseHomeServiceShardRow);
    if (new Set(records.map(record => record.id)).size !== records.length) throw new Error('上门服务资料含重复记录。');
    if (shard.region && records.some(record => record.province !== shard.region)) throw new Error('上门服务资料地区不一致。');
    shardCache.set(url, records);
    return records;
  });
}
