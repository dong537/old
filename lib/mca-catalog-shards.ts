import type { McaCatalogIndex, McaCatalogIndexRecord } from './mca-catalog-types';
import type { McaPreviewField } from './mca-preview-types';

export const MCA_CATALOG_DIRECTORY_PAGE_SIZE = 100;

export interface McaCatalogPageReference {
  page: number;
  start: number;
  recordCount: number;
  path: string;
}

export interface McaCatalogRegionReference {
  key: string | null;
  defaultCity: string | null;
  cities: string[];
  recordCount: number;
  path: string;
}

export interface McaCatalogSearchIndexReference {
  recordCount: number;
  path: 'search.v1.json';
}

export interface McaCatalogDirectoryManifest {
  pageSize: number;
  searchIndex: McaCatalogSearchIndexReference;
  pages: McaCatalogPageReference[];
  regions: McaCatalogRegionReference[];
}

export type McaCatalogSearchTuple = readonly [
  string, string | null, string | null, string | null, string | null, string | null, string | null,
  number | null, number | null, number | null, number | null, string | null, number | null, number | null,
  boolean, number, number, McaPreviewField[],
  { state: 'observed' | 'missing' | 'conflict'; value: string | null; observationCount: number },
  { earliest: string; latest: string } | null,
  'observed' | 'csv', null | 'ok' | 'stale', string | null,
];

export interface McaCatalogSearchIndex {
  schemaVersion: 1;
  snapshotId: string;
  records: McaCatalogSearchTuple[];
}

export interface McaCatalogPageShard {
  schemaVersion: 1;
  snapshotId: string;
  page: number;
  start: number;
  records: McaCatalogIndexRecord[];
}

export interface McaCatalogRegionShard {
  schemaVersion: 1;
  snapshotId: string;
  key: string | null;
  records: McaCatalogIndexRecord[];
}

export interface McaCatalogShardProjection {
  directory: McaCatalogDirectoryManifest;
  searchIndex: McaCatalogSearchIndex;
  pages: McaCatalogPageShard[];
  regions: McaCatalogRegionShard[];
}

export function mcaCatalogRegionKey(record: Pick<McaCatalogIndexRecord, 'regionPath'>): string | null {
  return record.regionPath?.split('/').map(part => part.trim()).find(Boolean) ?? null;
}

export function mcaCatalogSearchTuple(record: McaCatalogIndexRecord): McaCatalogSearchTuple {
  return [
    record.mcaId, record.detailPath, record.name, record.facilityTypeLabel, record.regionLabel,
    record.regionPath, record.address, record.listedBeds, record.nursingBeds,
    record.listedMonthlyFeeMin, record.listedMonthlyFeeMax, record.platformStarCode,
    record.evaluationCount, record.overallEvaluation, record.hasDetail, record.listObservationCount,
    record.detailObservationCount, record.conflictFields, record.serviceCategoryLabel,
    record.listObservedAtUtc, record.sourceKind, record.collectorStatus, record.csvUpdatedAtLocal,
  ];
}

function compareRegionKeys(left: string | null, right: string | null): number {
  if (left === null) return right === null ? 0 : 1;
  if (right === null) return -1;
  return left.localeCompare(right, 'zh-CN');
}

/** Build deterministic transport copies while retaining the full index as the source of truth. */
export function buildMcaCatalogShardProjection(index: McaCatalogIndex): McaCatalogShardProjection {
  const searchIndex: McaCatalogSearchIndex = {
    schemaVersion: 1,
    snapshotId: index.snapshotId,
    records: index.records.map(mcaCatalogSearchTuple),
  };
  const pages: McaCatalogPageShard[] = [];
  for (let start = 0; start < index.records.length; start += MCA_CATALOG_DIRECTORY_PAGE_SIZE) {
    const page = pages.length + 1;
    pages.push({
      schemaVersion: 1,
      snapshotId: index.snapshotId,
      page,
      start,
      records: index.records.slice(start, start + MCA_CATALOG_DIRECTORY_PAGE_SIZE),
    });
  }

  const recordsByRegion = new Map<string | null, McaCatalogIndexRecord[]>();
  for (const record of index.records) {
    const key = mcaCatalogRegionKey(record);
    const records = recordsByRegion.get(key) ?? [];
    records.push(record);
    recordsByRegion.set(key, records);
  }
  const regions = [...recordsByRegion.entries()]
    .sort(([left], [right]) => compareRegionKeys(left, right))
    .map(([key, records]): McaCatalogRegionShard => ({ schemaVersion: 1, snapshotId: index.snapshotId, key, records }));
  const regionReferences = regions.map((shard, index) => {
    const cities = [...new Set(shard.records.flatMap(record => {
      const city = record.regionPath?.split('/')[1]?.trim();
      return city ? [city] : [];
    }))]
      .sort((left, right) => left.localeCompare(right, 'zh-CN'));
    return {
      key: shard.key,
      defaultCity: cities[0] ?? null,
      cities,
      recordCount: shard.records.length,
      path: 'regions/' + String(index + 1).padStart(4, '0') + '.v1.json',
    };
  });

  return {
    directory: {
      pageSize: MCA_CATALOG_DIRECTORY_PAGE_SIZE,
      searchIndex: { recordCount: searchIndex.records.length, path: 'search.v1.json' },
      pages: pages.map(shard => ({
        page: shard.page,
        start: shard.start,
        recordCount: shard.records.length,
        path: 'pages/' + String(shard.page).padStart(5, '0') + '.v1.json',
      })),
      regions: regionReferences,
    },
    searchIndex,
    pages,
    regions,
  };
}

/** Validate the paths and contiguous page coverage before a browser requests a shard. */
export function isValidMcaCatalogDirectoryManifest(value: unknown, recordCount: number): value is McaCatalogDirectoryManifest {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false;
  const directory = value as Partial<McaCatalogDirectoryManifest>;
  if (Object.keys(value).length !== 4 || !['pageSize', 'searchIndex', 'pages', 'regions'].every(key => Object.hasOwn(value, key))) return false;
  if (directory.searchIndex === null || typeof directory.searchIndex !== 'object' ||
    Object.keys(directory.searchIndex).length !== 2 ||
    directory.searchIndex.recordCount !== recordCount || directory.searchIndex.path !== 'search.v1.json') return false;
  if (directory.pageSize !== MCA_CATALOG_DIRECTORY_PAGE_SIZE || !Array.isArray(directory.pages) ||
    !Array.isArray(directory.regions) || directory.pages.length !== Math.ceil(recordCount / MCA_CATALOG_DIRECTORY_PAGE_SIZE) ||
    directory.regions.length === 0) return false;

  let expectedStart = 0;
  for (const [index, raw] of directory.pages.entries()) {
    if (raw === null || typeof raw !== 'object') return false;
    if (Object.keys(raw).length !== 4 || !['page', 'start', 'recordCount', 'path'].every(key => Object.hasOwn(raw, key))) return false;
    const page = raw as McaCatalogPageReference;
    const expectedCount = Math.min(MCA_CATALOG_DIRECTORY_PAGE_SIZE, recordCount - expectedStart);
    if (page.page !== index + 1 || page.start !== expectedStart || page.recordCount !== expectedCount ||
      page.path !== 'pages/' + String(index + 1).padStart(5, '0') + '.v1.json') return false;
    expectedStart += page.recordCount;
  }
  if (expectedStart !== recordCount) return false;

  const keys = new Set<string>();
  let regionRecordCount = 0;
  let previousKey: string | null = null;
  for (const [index, raw] of directory.regions.entries()) {
    if (raw === null || typeof raw !== 'object') return false;
    if (Object.keys(raw).length !== 5 || !['key', 'defaultCity', 'cities', 'recordCount', 'path'].every(key => Object.hasOwn(raw, key))) return false;
    const region = raw as McaCatalogRegionReference;
    if (region.key !== null && (typeof region.key !== 'string' || region.key.trim() !== region.key || !region.key)) return false;
    if (region.defaultCity !== null &&
      (typeof region.defaultCity !== 'string' || region.defaultCity.trim() !== region.defaultCity || !region.defaultCity)) return false;
    if (!Array.isArray(region.cities) || region.cities.some((city, cityIndex) =>
      typeof city !== 'string' || !city || city.trim() !== city ||
      (cityIndex > 0 && region.cities[cityIndex - 1].localeCompare(city, 'zh-CN') >= 0))) return false;
    if ((region.cities[0] ?? null) !== region.defaultCity || (region.key === null && region.cities.length > 0)) return false;
    const identity = region.key === null ? '\u0000' : region.key;
    if (keys.has(identity) || !Number.isSafeInteger(region.recordCount) || region.recordCount <= 0 ||
      region.path !== 'regions/' + String(index + 1).padStart(4, '0') + '.v1.json' ||
      (index > 0 && compareRegionKeys(previousKey, region.key) >= 0)) return false;
    keys.add(identity);
    previousKey = region.key;
    regionRecordCount += region.recordCount;
  }
  return regionRecordCount === recordCount;
}
