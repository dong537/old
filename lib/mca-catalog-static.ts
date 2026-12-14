import { createHash } from 'node:crypto';
import { lstatSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { MCA_CATALOG_CSV_FIELDS, MCA_CATALOG_FIELD_DEFINITIONS, type McaCatalogCsvDetail, type McaCatalogIndex, type McaCatalogIndexRecord, type McaCatalogManifest } from './mca-catalog-types';
import { isValidMcaCatalogDirectoryManifest } from './mca-catalog-shards';
import { mcaPublicLoader } from './mca-public-static';
import { MCA_CATALOG_ID_PATTERN, MCA_CATALOG_RELEASE_SOURCE } from './mca-catalog-release-source';

const defaultRoot = path.join(process.cwd(), 'public', 'data', 'mca-catalog');
const shaPattern = /^[a-f0-9]{64}$/;

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function exact(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

function count(value: unknown): value is number {
  return Number.isSafeInteger(value) && (value as number) >= 0;
}

function text(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function validMetadata(value: unknown): boolean {
  if (!object(value) || !exact(value, ['description', 'fieldDefinitions', 'coverage', 'distributions', 'license', 'changelog']) ||
    !text(value.description) || !Array.isArray(value.fieldDefinitions) || value.fieldDefinitions.length !== MCA_CATALOG_FIELD_DEFINITIONS.length ||
    !object(value.coverage) || !object(value.license) || !Array.isArray(value.distributions) || !Array.isArray(value.changelog)) return false;
  for (const [index, raw] of value.fieldDefinitions.entries()) {
    if (!object(raw) || !exact(raw, ['name', 'type', 'nullable', 'description', 'semantics']) ||
      raw.name !== MCA_CATALOG_FIELD_DEFINITIONS[index].name || raw.type !== MCA_CATALOG_FIELD_DEFINITIONS[index].type ||
      raw.nullable !== MCA_CATALOG_FIELD_DEFINITIONS[index].nullable ||
      raw.description !== MCA_CATALOG_FIELD_DEFINITIONS[index].description || !text(raw.semantics) || raw.name === 'images_json') return false;
  }
  if (!exact(value.coverage, ['included', 'excluded', 'nationalComplete', 'currentStatusVerified', 'notes']) ||
    !text(value.coverage.included) || !Array.isArray(value.coverage.excluded) || !value.coverage.excluded.every(text) ||
    !value.coverage.excluded.includes('来源图片资源标识及链接') || value.coverage.nationalComplete !== false ||
    value.coverage.currentStatusVerified !== false || !Array.isArray(value.coverage.notes) || !value.coverage.notes.every(text)) return false;
  const expectedDistributions = ['manifest.v1.json', 'index.v1.json', 'search.v1.json', 'pages/{page}.v1.json',
    'regions/{region}.v1.json', 'details/{sha256(mcaId)}.v1.json'];
  if (value.distributions.length !== expectedDistributions.length || value.distributions.some((raw, index) =>
    !object(raw) || !exact(raw, ['path', 'mediaType', 'description']) || raw.path !== expectedDistributions[index] ||
    raw.mediaType !== 'application/json' || !text(raw.description))) return false;
  if (!exact(value.license, ['status', 'note']) || value.license.status !== 'not-stated' || !text(value.license.note) ||
    value.changelog.length === 0) return false;
  return value.changelog.every(raw => object(raw) && exact(raw, ['snapshotId', 'csvExportDate', 'generatedAtUtc', 'csvRowCount', 'recordCount']) &&
    text(raw.snapshotId) && /^\d{4}-\d{2}-\d{2}$/.test(String(raw.csvExportDate)) &&
    /^\d{4}-\d{2}-\d{2}T.*Z$/.test(String(raw.generatedAtUtc)) && count(raw.csvRowCount) && count(raw.recordCount));
}

function readObject(filename: string): Record<string, unknown> {
  const stat = lstatSync(filename);
  if (!stat.isFile() || stat.isSymbolicLink()) throw new Error('机构目录文件类型不安全：' + filename);
  const parsed: unknown = JSON.parse(readFileSync(filename, 'utf8'));
  if (!object(parsed)) throw new Error('机构目录 JSON 结构无效：' + filename);
  return parsed;
}

function detailPath(id: string): string {
  return 'details/' + createHash('sha256').update(id, 'utf8').digest('hex') + '.v1.json';
}

/** Read a pinned public union without changing the historical observed projection. */
export function createMcaCatalogLoader(root = defaultRoot) {
  let manifestCache: McaCatalogManifest | undefined;
  let indexCache: McaCatalogIndex | undefined;
  let recordMap: Map<string, McaCatalogIndexRecord> | undefined;

  function getManifest(): McaCatalogManifest {
    if (manifestCache) return manifestCache;
    const value = readObject(path.join(root, 'manifest.v1.json'));
    const keys = ['schemaVersion', 'scope', 'snapshotId', 'observedSnapshotId', 'sourceCsvSha256',
      'csvExportDate', 'generatedAtUtc', 'csvRowCount', 'csvStaleCount', 'observedRecordCount',
      'overlapCount', 'recordCount', 'detailCount', 'directory', 'nationalComplete', 'currentStatusVerified', 'metadata'];
    if (!exact(value, keys) || value.schemaVersion !== 1 || value.scope !== 'partial_mca_csv_catalog' ||
      typeof value.snapshotId !== 'string' || !/^catalog-[a-f0-9]{24}$/.test(value.snapshotId) ||
      typeof value.observedSnapshotId !== 'string' || !/^observed-[a-f0-9]{24}$/.test(value.observedSnapshotId) ||
      typeof value.sourceCsvSha256 !== 'string' || !shaPattern.test(value.sourceCsvSha256) ||
      value.csvExportDate !== MCA_CATALOG_RELEASE_SOURCE.csvExportDate || typeof value.generatedAtUtc !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}T.*Z$/.test(value.generatedAtUtc) ||
      !count(value.csvRowCount) || value.csvRowCount === 0 || !count(value.csvStaleCount) ||
      !count(value.observedRecordCount) || !count(value.overlapCount) || !count(value.recordCount) ||
      !count(value.detailCount) || (value.overlapCount as number) > (value.csvRowCount as number) ||
      value.recordCount !== (value.observedRecordCount as number) + (value.csvRowCount as number) - (value.overlapCount as number) ||
      !isValidMcaCatalogDirectoryManifest(value.directory, value.recordCount as number) ||
      value.nationalComplete !== false || value.currentStatusVerified !== false || !validMetadata(value.metadata)) {
      throw new Error('机构目录清单结构或覆盖声明无效。');
    }
    const observed = mcaPublicLoader.getManifest();
    if (value.observedSnapshotId !== observed.snapshotId || value.observedRecordCount !== observed.recordCount) {
      throw new Error('机构目录与原有观察快照不匹配，需重新导入。');
    }
    manifestCache = value as unknown as McaCatalogManifest;
    return manifestCache;
  }

  function getIndex(): McaCatalogIndex {
    if (indexCache) return indexCache;
    const manifest = getManifest();
    const value = readObject(path.join(root, 'index.v1.json'));
    if (!exact(value, ['schemaVersion', 'snapshotId', 'records']) || value.schemaVersion !== 1 ||
      value.snapshotId !== manifest.snapshotId || !Array.isArray(value.records) ||
      value.records.length !== manifest.recordCount) throw new Error('机构目录索引结构或数量无效。');
    const records = value.records as unknown[];
    const map = new Map<string, McaCatalogIndexRecord>();
    let csv = 0;
    let stale = 0;
    let details = 0;
    for (const item of records) {
      if (!object(item) || typeof item.mcaId !== 'string' || !MCA_CATALOG_ID_PATTERN.test(item.mcaId) || map.has(item.mcaId) ||
        !('hasDetail' in item) || item.hasDetail !== (item.detailPath !== null) ||
        (item.detailPath !== null && item.detailPath !== detailPath(item.mcaId))) {
        throw new Error('机构目录索引 ID 或详情路径无效。');
      }
      if (item.sourceKind === 'csv') {
        if (item.hasDetail !== true || !['ok', 'stale'].includes(String(item.collectorStatus)) ||
          typeof item.csvUpdatedAtLocal !== 'string') throw new Error('CSV 索引来源状态无效。');
        csv++;
        if (item.collectorStatus === 'stale') stale++;
      } else if (item.sourceKind === 'observed') {
        if (item.collectorStatus !== null || item.csvUpdatedAtLocal !== null) throw new Error('观察索引来源状态无效。');
      } else throw new Error('机构目录索引来源无效。');
      if (item.hasDetail) details++;
      map.set(item.mcaId, item as unknown as McaCatalogIndexRecord);
    }
    if (csv !== manifest.csvRowCount || stale !== manifest.csvStaleCount ||
      details !== manifest.detailCount) throw new Error('机构目录索引计数不符。');
    for (const old of mcaPublicLoader.getIndex().records) {
      if (!map.has(old.mcaId)) throw new Error('机构目录遗漏原有平台 ID：' + old.mcaId);
    }
    recordMap = map;
    indexCache = value as unknown as McaCatalogIndex;
    return indexCache;
  }

  function getRecord(id: string): McaCatalogIndexRecord | null {
    if (!MCA_CATALOG_ID_PATTERN.test(id)) return null;
    getIndex();
    return recordMap?.get(id) ?? null;
  }

  function getDetailIds(): string[] {
    return getIndex().records.filter(record => record.detailPath !== null).map(record => record.mcaId);
  }

  function getCsvDetail(id: string): McaCatalogCsvDetail | null {
    const record = getRecord(id);
    if (!record || record.sourceKind !== 'csv') return null;
    const value = readObject(path.join(root, detailPath(id)));
    if (!exact(value, ['schemaVersion', 'snapshotId', 'mcaId', 'sourceKind', 'fields']) ||
      value.schemaVersion !== 1 || value.snapshotId !== getManifest().snapshotId ||
      value.mcaId !== id || value.sourceKind !== 'csv' || !object(value.fields) ||
      !exact(value.fields, MCA_CATALOG_CSV_FIELDS) || value.fields.org_id !== id ||
      value.fields.status !== record.collectorStatus || value.fields.updated_at !== record.csvUpdatedAtLocal) {
      throw new Error('CSV 机构详情结构或来源不匹配：' + id);
    }
    return value as unknown as McaCatalogCsvDetail;
  }

  return { getManifest, getIndex, getRecord, getDetailIds, getCsvDetail };
}

export const mcaCatalogLoader = createMcaCatalogLoader();
