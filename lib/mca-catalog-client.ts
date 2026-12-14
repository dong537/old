import type { McaCatalogIndex, McaCatalogIndexRecord, McaCatalogManifest } from './mca-catalog-types';
import { MCA_CATALOG_ID_PATTERN } from './mca-catalog-release-source';
import { requireMatchingCatalogSnapshot } from './mca-catalog-release';
import { isValidMcaCatalogDirectoryManifest, mcaCatalogRegionKey, type McaCatalogPageShard,
  type McaCatalogRegionShard, type McaCatalogSearchIndex, type McaCatalogSearchTuple } from './mca-catalog-shards';
import { sitePath } from './site-path';

function hasValidResolved(value: unknown, kind: 'text' | 'number'): boolean {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const field = value as Record<string, unknown>;
  if (!['observed', 'missing', 'conflict'].includes(String(field.state)) ||
      !Number.isSafeInteger(field.observationCount) || (field.observationCount as number) < 0) return false;
  if (field.state !== 'observed') return field.value === null;
  return (field.observationCount as number) > 0 && (kind === 'text' ?
    typeof field.value === 'string' && field.value.length > 0 :
    typeof field.value === 'number' && Number.isFinite(field.value) && field.value >= 0);
}

function hasValidObservedTimeRange(value: unknown): boolean {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const range = value as Record<string, unknown>;
  if (typeof range.earliest !== 'string' || typeof range.latest !== 'string') return false;
  const utc = /^\d{4}-\d{2}-\d{2}T.+(?:Z|\+00:00)$/;
  return utc.test(range.earliest) && utc.test(range.latest) &&
    Number.isFinite(Date.parse(range.earliest)) && Number.isFinite(Date.parse(range.latest)) &&
    Date.parse(range.earliest) <= Date.parse(range.latest);
}

function parseCatalogRecords(value: unknown, manifest: McaCatalogManifest, requireWholeIndex: boolean): McaCatalogIndexRecord[] {
  if (!Array.isArray(value)) throw new Error('平台采集索引记录格式无效。');
  const ids = new Set<string>();
  let withDetailCount = 0;
  let csvCount = 0;
  let staleCount = 0;
  const records: McaCatalogIndexRecord[] = [];
  for (const raw of value) {
    const record = raw as McaCatalogIndexRecord;
    if (!record || typeof record !== 'object' || typeof record.mcaId !== 'string' ||
        !MCA_CATALOG_ID_PATTERN.test(record.mcaId) || ids.has(record.mcaId) ||
        (record.detailPath !== null && (typeof record.detailPath !== 'string' || !/^details\/[a-f0-9]{64}\.v1\.json$/.test(record.detailPath))) ||
        record.hasDetail !== (record.detailPath !== null) ||
        !Number.isSafeInteger(record.listObservationCount) || record.listObservationCount < 0 ||
        !Number.isSafeInteger(record.detailObservationCount) || record.detailObservationCount < 0 ||
        (record.listObservationCount === 0 && record.detailObservationCount === 0) ||
        !hasValidResolved(record.listedContactPhone, 'text') ||
        !hasValidResolved(record.serviceCategoryLabel, 'text') ||
        !hasValidResolved(record.subsidyCode, 'text') ||
        !hasValidResolved(record.dayCareBeds, 'number') ||
        !hasValidResolved(record.fullCareBeds, 'number') ||
        (record.listObservationCount === 0 ? record.listObservedAtUtc !== null : !hasValidObservedTimeRange(record.listObservedAtUtc)) ||
        !Array.isArray(record.conflictFields)) throw new Error('平台采集索引包含无效机构记录。');
    if (record.sourceKind === 'csv') {
      if (!['ok', 'stale'].includes(record.collectorStatus) || !record.csvUpdatedAtLocal || !record.hasDetail) {
        throw new Error('CSV 机构采集状态或详情标记无效。');
      }
      csvCount++;
      if (record.collectorStatus === 'stale') staleCount++;
    } else if (record.sourceKind !== 'observed' || record.collectorStatus !== null || record.csvUpdatedAtLocal !== null) {
      throw new Error('平台采集索引来源无效。');
    }
    ids.add(record.mcaId);
    if (record.hasDetail) withDetailCount++;
    records.push(record);
  }
  if (requireWholeIndex && (withDetailCount !== manifest.detailCount || csvCount !== manifest.csvRowCount ||
      staleCount !== manifest.csvStaleCount)) throw new Error('平台采集索引数量与目录清单不一致。');
  return records;
}

function parseIndex(value: unknown, manifest: McaCatalogManifest): McaCatalogIndex {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error('平台采集索引格式无效。');
  const index = value as Partial<McaCatalogIndex>;
  if (index.schemaVersion !== 1 || typeof index.snapshotId !== 'string' || !index.snapshotId) {
    throw new Error('平台采集索引格式无效。');
  }
  requireMatchingCatalogSnapshot(index.snapshotId, manifest.snapshotId);
  if (!Array.isArray(index.records) || index.records.length !== manifest.recordCount) {
    throw new Error('平台采集索引与快照清单不一致。');
  }
  return { schemaVersion: 1, snapshotId: index.snapshotId,
    records: parseCatalogRecords(index.records, manifest, true) };
}

function parseSearchTuple(raw: unknown): McaCatalogIndexRecord {
  if (!Array.isArray(raw) || raw.length !== 23) throw new Error('平台轻量搜索记录字段数量无效。');
  const [mcaId, detailPath, name, facilityTypeLabel, regionLabel, regionPath, address,
    listedBeds, nursingBeds, listedMonthlyFeeMin, listedMonthlyFeeMax, platformStarCode,
    evaluationCount, overallEvaluation, hasDetail, listObservationCount, detailObservationCount,
    conflictFields, serviceCategoryLabel, listObservedAtUtc, sourceKind, collectorStatus,
    csvUpdatedAtLocal] = raw;
  const nullableString = (value: unknown) => value === null || typeof value === 'string';
  const nullableNumber = (value: unknown) => value === null ||
    (typeof value === 'number' && Number.isFinite(value) && value >= 0);
  if (!nullableString(detailPath) || !nullableString(name) || !nullableString(facilityTypeLabel) ||
      !nullableString(regionLabel) || !nullableString(regionPath) || !nullableString(address) ||
      !nullableNumber(listedBeds) || !nullableNumber(nursingBeds) ||
      !nullableNumber(listedMonthlyFeeMin) || !nullableNumber(listedMonthlyFeeMax) ||
      !nullableString(platformStarCode) || !nullableNumber(evaluationCount) || !nullableNumber(overallEvaluation) ||
      typeof hasDetail !== 'boolean' || !Number.isSafeInteger(listObservationCount) ||
      (listObservationCount as number) < 0 || !Number.isSafeInteger(detailObservationCount) ||
      (detailObservationCount as number) < 0 || !Array.isArray(conflictFields) ||
      !conflictFields.every(field => typeof field === 'string') ||
      !hasValidResolved(serviceCategoryLabel, 'text') ||
      (listObservedAtUtc !== null && !hasValidObservedTimeRange(listObservedAtUtc)) ||
      (sourceKind !== 'observed' && sourceKind !== 'csv') ||
      (collectorStatus !== null && collectorStatus !== 'ok' && collectorStatus !== 'stale') ||
      !nullableString(csvUpdatedAtLocal)) throw new Error('平台轻量搜索记录格式无效。');
  return {
    mcaId, detailPath, name, facilityTypeCode: null, facilityTypeLabel, areaCode: null, regionLabel,
    regionPath, address, listedBeds, nursingBeds, listedMonthlyFeeMin, listedMonthlyFeeMax,
    platformStarCode, evaluationCount, overallEvaluation, functionPositioningLabel: null,
    platformTagsRaw: null, hasDetail, listObservationCount, detailObservationCount, conflictFields,
    listedContactPhone: { state: 'missing', value: null, observationCount: 0 },
    serviceCategoryLabel, subsidyCode: { state: 'missing', value: null, observationCount: 0 },
    dayCareBeds: { state: 'missing', value: null, observationCount: 0 },
    fullCareBeds: { state: 'missing', value: null, observationCount: 0 },
    listObservedAtUtc, sourceKind, collectorStatus, csvUpdatedAtLocal,
  } as McaCatalogIndexRecord;
}

function parseSearchIndex(value: unknown, manifest: McaCatalogManifest): McaCatalogIndexRecord[] {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) throw new Error('平台轻量搜索索引格式无效。');
  const search = value as Partial<McaCatalogSearchIndex>;
  requireMatchingCatalogSnapshot(String(search.snapshotId ?? ''), manifest.snapshotId);
  if (search.schemaVersion !== 1 || !Array.isArray(search.records) ||
      search.records.length !== manifest.directory.searchIndex.recordCount) {
    throw new Error('平台轻量搜索索引与快照清单不一致。');
  }
  const records = search.records.map(parseSearchTuple);
  return parseCatalogRecords(records, manifest, true);
}

/** One current snapshot per browser session; failed reads are never reused. */
export function createMcaCatalogIndexLoader(fetchIndex: typeof fetch = fetch) {
  let current: { snapshotId: string; promise: Promise<McaCatalogIndex> } | null = null;
  return (manifest: McaCatalogManifest): Promise<McaCatalogIndex> => {
    if (current?.snapshotId === manifest.snapshotId) return current.promise;
    const href = sitePath('/data/mca-catalog/index.v1.json') + '?snapshot=' + encodeURIComponent(manifest.snapshotId);
    // This is a mutable release path: permit conditional HTTP requests, not permanent caching.
    const promise = fetchIndex(href, { cache: 'no-cache' }).then(async response => {
      if (!response.ok) throw new Error('平台采集索引读取失败（HTTP ' + response.status + '）。');
      return parseIndex(await response.json(), manifest);
    }).catch(error => {
      if (current?.promise === promise) current = null;
      throw error;
    });
    current = { snapshotId: manifest.snapshotId, promise };
    return promise;
  };
}

export const loadMcaCatalogIndex = createMcaCatalogIndexLoader();

function assertDirectoryManifest(manifest: McaCatalogManifest): void {
  if (!isValidMcaCatalogDirectoryManifest(manifest.directory, manifest.recordCount)) {
    throw new Error('平台目录分片清单格式无效。');
  }
}

/** Cache one in-flight request per immutable snapshot and shard path. */
export function createMcaCatalogShardLoader(fetchShard: typeof fetch = fetch) {
  const cache = new Map<string, Promise<McaCatalogPageShard | McaCatalogRegionShard>>();

  function load<T extends McaCatalogPageShard | McaCatalogRegionShard>(
    manifest: McaCatalogManifest,
    path: string,
    parse: (value: unknown) => T,
  ): Promise<T> {
    assertDirectoryManifest(manifest);
    const key = manifest.snapshotId + ':' + path;
    const cached = cache.get(key);
    if (cached) return cached as Promise<T>;
    const href = sitePath('/data/mca-catalog/' + path) + '?snapshot=' + encodeURIComponent(manifest.snapshotId);
    const promise = fetchShard(href, { cache: 'force-cache' }).then(async response => {
      if (!response.ok) throw new Error('平台目录分片读取失败（HTTP ' + response.status + '）。');
      return parse(await response.json());
    }).catch(error => {
      if (cache.get(key) === promise) cache.delete(key);
      throw error;
    });
    cache.set(key, promise);
    return promise;
  }

  function page(manifest: McaCatalogManifest, pageNumber: number): Promise<McaCatalogPageShard> {
    assertDirectoryManifest(manifest);
    const reference = manifest.directory.pages[pageNumber - 1];
    if (!reference || reference.page !== pageNumber) throw new Error('请求的全国分页超出分片清单。');
    return load(manifest, reference.path, value => {
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('全国分页分片格式无效。');
      const shard = value as Partial<McaCatalogPageShard>;
      requireMatchingCatalogSnapshot(String(shard.snapshotId ?? ''), manifest.snapshotId);
      if (shard.schemaVersion !== 1 || shard.page !== reference.page || shard.start !== reference.start ||
          !Array.isArray(shard.records) || shard.records.length !== reference.recordCount) {
        throw new Error('全国分页分片与目录清单不一致。');
      }
      return { schemaVersion: 1, snapshotId: manifest.snapshotId, page: reference.page,
        start: reference.start, records: parseCatalogRecords(shard.records, manifest, false) };
    });
  }

  function region(manifest: McaCatalogManifest, regionKey: string): Promise<McaCatalogRegionShard> {
    assertDirectoryManifest(manifest);
    const reference = manifest.directory.regions.find(item => item.key === regionKey);
    if (!reference) throw new Error('所选省份不在当前目录分片清单中。');
    return load(manifest, reference.path, value => {
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('地区分片格式无效。');
      const shard = value as Partial<McaCatalogRegionShard>;
      requireMatchingCatalogSnapshot(String(shard.snapshotId ?? ''), manifest.snapshotId);
      if (shard.schemaVersion !== 1 || shard.key !== reference.key || !Array.isArray(shard.records) ||
          shard.records.length !== reference.recordCount) throw new Error('地区分片与目录清单不一致。');
      const records = parseCatalogRecords(shard.records, manifest, false);
      if (records.some(record => mcaCatalogRegionKey(record) !== reference.key)) {
        throw new Error('地区分片包含其他省份的记录。');
      }
      const cities = [...new Set(records.flatMap(record => {
        const city = record.regionPath?.split('/')[1]?.trim();
        return city ? [city] : [];
      }))].sort((left, right) => left.localeCompare(right, 'zh-CN'));
      if ((cities[0] ?? null) !== reference.defaultCity) throw new Error('地区默认城市与分片记录不一致。');
      return { schemaVersion: 1, snapshotId: manifest.snapshotId, key: reference.key, records };
    });
  }

  return { page, region };
}

const catalogShardLoader = createMcaCatalogShardLoader();
export const loadMcaCatalogPageShard = catalogShardLoader.page;
export const loadMcaCatalogRegionShard = catalogShardLoader.region;

/** Load the compact national search projection while keeping requests bound to the manifest snapshot. */
export function createMcaCatalogSearchIndexLoader(fetchSearchIndex: typeof fetch = fetch) {
  const cache = new Map<string, Promise<McaCatalogIndexRecord[]>>();
  return (manifest: McaCatalogManifest): Promise<McaCatalogIndexRecord[]> => {
    assertDirectoryManifest(manifest);
    const cached = cache.get(manifest.snapshotId);
    if (cached) return cached;
    const href = sitePath('/data/mca-catalog/' + manifest.directory.searchIndex.path) +
      '?snapshot=' + encodeURIComponent(manifest.snapshotId);
    const promise = fetchSearchIndex(href, { cache: 'force-cache' }).then(async response => {
      if (!response.ok) throw new Error('平台轻量搜索索引读取失败（HTTP ' + response.status + '）。');
      return parseSearchIndex(await response.json(), manifest);
    }).catch(error => {
      if (cache.get(manifest.snapshotId) === promise) cache.delete(manifest.snapshotId);
      throw error;
    });
    cache.set(manifest.snapshotId, promise);
    return promise;
  };
}

export const loadMcaCatalogSearchIndex = createMcaCatalogSearchIndexLoader();
