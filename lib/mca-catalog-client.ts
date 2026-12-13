import type { McaCatalogIndex, McaCatalogManifest } from './mca-catalog-types';
import { MCA_CATALOG_ID_PATTERN } from './mca-catalog-release-source';
import { requireMatchingCatalogSnapshot } from './mca-catalog-release';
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
  const ids = new Set<string>();
  let withDetailCount = 0;
  let csvCount = 0;
  let staleCount = 0;
  for (const record of index.records) {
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
  }
  if (withDetailCount !== manifest.detailCount || csvCount !== manifest.csvRowCount ||
      staleCount !== manifest.csvStaleCount) throw new Error('平台采集索引数量与目录清单不一致。');
  return index as McaCatalogIndex;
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
