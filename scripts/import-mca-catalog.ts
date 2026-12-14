/** Import the reviewed national detail CSV from the pinned 2026-11-30 scraper snapshot. */
import { createHash, randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'csv-parse/sync';
import { MCA_CSV_COLUMNS, MCA_CATALOG_METADATA } from '../lib/mca-catalog-types';
import { buildMcaCatalogShardProjection, isValidMcaCatalogDirectoryManifest,
  mcaCatalogSearchTuple, type McaCatalogSearchIndex } from '../lib/mca-catalog-shards';
import { MCA_CATALOG_ID_PATTERN, MCA_CATALOG_RELEASE_SOURCE } from '../lib/mca-catalog-release-source';
import { redactMcaPublicPersonalIdentifiers } from '../lib/mca-public-text';
import type { McaCatalogChargeItem, McaCatalogCsvDetail, McaCatalogCsvFields,
  McaCatalogIndex, McaCatalogIndexRecord, McaCatalogManifest } from '../lib/mca-catalog-types';
import type { McaPreviewResolved } from '../lib/mca-preview-dto';
import type { McaPublicIndex, McaPublicManifest } from '../lib/mca-public-types';

const PROJECT = path.resolve(fileURLToPath(new URL('..', import.meta.url)));
const OBSERVED = path.join(PROJECT, 'public/data/mca-observed');
export const MCA_CATALOG_PUBLIC_DIR = path.join(PROJECT, 'public/data/mca-catalog');
export const MCA_CATALOG_SOURCE_SHA256 = MCA_CATALOG_RELEASE_SOURCE.sourceCsvSha256;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const LOCAL_TIMESTAMP_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/;

export interface McaCatalogProjection {
  manifest: McaCatalogManifest;
  index: McaCatalogIndex;
  shards: ReturnType<typeof buildMcaCatalogShardProjection>;
  /** CSV details only. Existing observed details remain in their own source directory. */
  details: McaCatalogCsvDetail[];
}

function hash(value: Buffer | string): string {
  return createHash('sha256').update(value).digest('hex');
}

function text(raw: string): string | null {
  const value = raw.trim();
  return value === '' ? null : value;
}

function required(raw: string, field: string, row: number): string {
  const value = text(raw);
  if (value === null) throw new Error('CSV row ' + row + ' missing required field ' + field);
  return value;
}

function number(raw: string, field: string, row: number, integer = false): number | null {
  const value = text(raw);
  if (value === null) return null;
  if (value.startsWith('-')) throw new Error('CSV row ' + row + ' negative number ' + field);
  if (!/^\d+(?:\.\d+)?$/.test(value)) throw new Error('CSV row ' + row + ' invalid number ' + field);
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || (integer && !Number.isSafeInteger(parsed))) {
    throw new Error('CSV row ' + row + ' invalid number ' + field);
  }
  if (parsed < 0) throw new Error('CSV row ' + row + ' negative number ' + field);
  return parsed;
}

function list(raw: string): string[] | null {
  const value = text(raw);
  return value === null ? null : value.split(/[,，]/).map(item => item.trim()).filter(Boolean);
}

function date(raw: string, row: number): string | null {
  const value = text(raw);
  if (value === null) return null;
  const parts = /^(\d{4}-\d{2}-\d{2})(?: ([01]\d|2[0-3]):([0-5]\d):([0-5]\d))?$/.exec(value);
  const normalized = parts?.[1];
  if (!normalized || !DATE_PATTERN.test(normalized) || Number.isNaN(Date.parse(normalized + 'T00:00:00Z')) ||
    new Date(normalized + 'T00:00:00Z').toISOString().slice(0, 10) !== normalized) {
    throw new Error('CSV row ' + row + ' invalid found_date');
  }
  return normalized;
}

function localTimestamp(raw: string, row: number): string {
  const value = required(raw, 'updated_at', row);
  if (!LOCAL_TIMESTAMP_PATTERN.test(value) || Number.isNaN(Date.parse(value + 'Z'))) {
    throw new Error('CSV row ' + row + ' invalid updated_at');
  }
  return value;
}

function jsonArray(raw: string, field: string, row: number): unknown[] | null {
  const value = text(raw);
  if (value === null) return null;
  let parsed: unknown;
  try { parsed = JSON.parse(value); }
  catch { throw new Error('CSV row ' + row + ' invalid JSON ' + field); }
  if (!Array.isArray(parsed)) throw new Error('CSV row ' + row + ' invalid JSON array ' + field);
  return parsed;
}

function chargeText(value: unknown, field: string, row: number): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== 'string') throw new Error('CSV row ' + row + ' invalid JSON charge text ' + field);
  return text(value);
}

function charges(raw: string, field: string, row: number): McaCatalogChargeItem[] | null {
  const items = jsonArray(raw, field, row);
  if (items === null) return null;
  return items.map((item, index) => {
    if (item === null || typeof item !== 'object' || Array.isArray(item) ||
      Object.keys(item).some(key => !['服务类型', '项目', '价格区间'].includes(key))) {
      throw new Error('CSV row ' + row + ' invalid JSON charge item ' + field + '[' + index + ']');
    }
    const value = item as Record<string, unknown>;
    return {
      serviceType: chargeText(value['服务类型'], field, row),
      project: chargeText(value['项目'], field, row),
      priceRangeText: chargeText(value['价格区间'], field, row),
    };
  });
}

function validateUnpublishedImages(raw: string, row: number): void {
  const items = jsonArray(raw, 'images_json', row);
  if (items?.some(item => typeof item !== 'string')) throw new Error('CSV row ' + row + ' invalid JSON images_json');
}

function range(fields: McaCatalogCsvFields, min: keyof McaCatalogCsvFields,
  max: keyof McaCatalogCsvFields, row: number): void {
  const lower = fields[min], upper = fields[max];
  if (typeof lower === 'number' && typeof upper === 'number' && lower > upper) {
    throw new Error('CSV row ' + row + ' reversed range ' + min + '/' + max);
  }
}

function parseFields(rowData: Record<string, string>, row: number): McaCatalogCsvFields {
  const id = required(rowData.org_id, 'org_id', row);
  if (id !== rowData.org_id || !MCA_CATALOG_ID_PATTERN.test(id)) throw new Error('CSV row ' + row + ' malformed ID');
  const status = required(rowData.status, 'status', row);
  if (status !== 'ok' && status !== 'stale') throw new Error('CSV row ' + row + ' invalid collector status');
  const areaCode = required(rowData.area_code, 'area_code', row);
  if (!/^\d{12}$/.test(areaCode)) throw new Error('CSV row ' + row + ' invalid area_code');
  validateUnpublishedImages(rowData.images_json, row);
  const fields: McaCatalogCsvFields = {
    org_id: id,
    name: required(rowData.name, 'name', row),
    org_type: required(rowData.org_type, 'org_type', row),
    area: required(rowData.area, 'area', row),
    area_code: areaCode,
    address: text(rowData.address),
    contact: text(rowData.contact),
    phone: text(rowData.phone),
    found_date: date(rowData.found_date, row),
    building_area: number(rowData.building_area, 'building_area', row),
    tags: list(rowData.tags),
    services: list(rowData.services),
    total_beds: number(rowData.total_beds, 'total_beds', row, true),
    beds: number(rowData.beds, 'beds', row, true),
    nursing_beds: number(rowData.nursing_beds, 'nursing_beds', row, true),
    fee_month_min: number(rowData.fee_month_min, 'fee_month_min', row),
    fee_month_max: number(rowData.fee_month_max, 'fee_month_max', row),
    fee_bed_min: number(rowData.fee_bed_min, 'fee_bed_min', row),
    fee_bed_max: number(rowData.fee_bed_max, 'fee_bed_max', row),
    fee_care_min: number(rowData.fee_care_min, 'fee_care_min', row),
    fee_care_max: number(rowData.fee_care_max, 'fee_care_max', row),
    fee_meal_min: number(rowData.fee_meal_min, 'fee_meal_min', row),
    fee_meal_max: number(rowData.fee_meal_max, 'fee_meal_max', row),
    intro: text(rowData.intro),
    service_detail: text(rowData.service_detail),
    service_team: text(rowData.service_team),
    service_time: text(rowData.service_time),
    service_radius: text(rowData.service_radius),
    service_radius_explain: text(rowData.service_radius_explain),
    point: text(rowData.point),
    risk_level: text(rowData.risk_level),
    evaluation: number(rowData.evaluation, 'evaluation', row),
    eval_count: number(rowData.eval_count, 'eval_count', row, true),
    fee_detail_json: charges(rowData.fee_detail_json, 'fee_detail_json', row),
    status,
    updated_at: localTimestamp(rowData.updated_at, row),
    cx_beds: number(rowData.cx_beds, 'cx_beds', row, true),
    cx_nursing_beds: number(rowData.cx_nursing_beds, 'cx_nursing_beds', row, true),
    cx_fee_day_min: number(rowData.cx_fee_day_min, 'cx_fee_day_min', row),
    cx_fee_day_max: number(rowData.cx_fee_day_max, 'cx_fee_day_max', row),
    cx_fee_detail_json: charges(rowData.cx_fee_detail_json, 'cx_fee_detail_json', row),
    rt_beds: number(rowData.rt_beds, 'rt_beds', row, true),
    rt_nursing_beds: number(rowData.rt_nursing_beds, 'rt_nursing_beds', row, true),
    rt_fee_day_min: number(rowData.rt_fee_day_min, 'rt_fee_day_min', row),
    rt_fee_day_max: number(rowData.rt_fee_day_max, 'rt_fee_day_max', row),
    rt_fee_detail_json: charges(rowData.rt_fee_detail_json, 'rt_fee_detail_json', row),
    home_fee_time_min: number(rowData.home_fee_time_min, 'home_fee_time_min', row),
    home_fee_time_max: number(rowData.home_fee_time_max, 'home_fee_time_max', row),
    home_service_project: text(rowData.home_service_project),
    assess_fee_home: number(rowData.assess_fee_home, 'assess_fee_home', row),
    assess_fee_site: number(rowData.assess_fee_site, 'assess_fee_site', row),
  };
  for (const [min, max] of [
    ['fee_month_min', 'fee_month_max'], ['fee_bed_min', 'fee_bed_max'],
    ['fee_care_min', 'fee_care_max'], ['fee_meal_min', 'fee_meal_max'],
    ['cx_fee_day_min', 'cx_fee_day_max'], ['rt_fee_day_min', 'rt_fee_day_max'],
    ['home_fee_time_min', 'home_fee_time_max'],
  ] as const) range(fields, min, max, row);
  return redactMcaPublicPersonalIdentifiers(fields);
}

function parseCsv(source: Buffer): McaCatalogCsvFields[] {
  let parsed: string[][];
  try { parsed = parse(source, { bom: true, skip_empty_lines: true, relax_column_count: true }) as string[][]; }
  catch (error) { throw new Error('Malformed institution CSV: ' + String(error)); }
  const header = parsed.shift();
  if (!header || header.length !== MCA_CSV_COLUMNS.length ||
    header.some((name, index) => name !== MCA_CSV_COLUMNS[index])) throw new Error('CSV header/column layout changed');
  const seen = new Set<string>();
  return parsed.map((cells, index) => {
    const rowNumber = index + 2;
    if (cells.length !== MCA_CSV_COLUMNS.length) throw new Error('CSV row ' + rowNumber + ' column count changed');
    const rowData = Object.fromEntries(MCA_CSV_COLUMNS.map((key, i) => [key, cells[i]])) as Record<string, string>;
    const fields = parseFields(rowData, rowNumber);
    if (seen.has(fields.org_id)) throw new Error('CSV duplicate platform ID ' + fields.org_id);
    seen.add(fields.org_id);
    return fields;
  });
}

function resolved<T>(value: T | null): McaPreviewResolved<T> {
  return value === null ? { state: 'missing', value: null, observationCount: 0 } :
    { state: 'observed', value, observationCount: 1 };
}

function regionPath(area: string): string | null {
  const province = ['内蒙古自治区', '北京市', '天津市', '河北省', '山西省', '辽宁省',
    '吉林省', '黑龙江省', '上海市', '江苏省', '浙江省', '安徽省', '福建省', '江西省',
    '山东省', '河南省', '湖北省', '湖南省', '广东省', '广西壮族自治区', '海南省',
    '重庆市', '四川省', '贵州省', '云南省', '西藏自治区', '陕西省', '甘肃省',
    '青海省', '宁夏回族自治区', '新疆维吾尔自治区', '新疆生产建设兵团']
    .find(name => area.startsWith(name));
  if (!province) return null;
  const remainder = area.slice(province.length);
  if (!remainder) return province;
  if (['北京市', '天津市', '上海市', '重庆市', '新疆生产建设兵团'].includes(province)) {
    return province + '/' + remainder;
  }
  if (remainder.startsWith('雄安新区')) return province + '/雄安新区' +
    (remainder.length > 4 ? '/' + remainder.slice(4) : '');
  const city = remainder.match(/^(.*?(?:市|盟|自治州|地区))(.*)$/);
  return city ? province + '/' + city[1] + (city[2] ? '/' + city[2] : '') : province + '/' + remainder;
}

function csvIndex(fields: McaCatalogCsvFields, old: McaCatalogIndexRecord | undefined): McaCatalogIndexRecord {
  return {
    mcaId: fields.org_id,
    detailPath: 'details/' + hash(fields.org_id) + '.v1.json',
    name: fields.name,
    facilityTypeCode: null,
    facilityTypeLabel: fields.org_type,
    areaCode: fields.area_code,
    regionLabel: fields.area,
    regionPath: regionPath(fields.area),
    address: fields.address,
    listedBeds: fields.total_beds,
    nursingBeds: fields.nursing_beds,
    listedMonthlyFeeMin: fields.fee_month_min,
    listedMonthlyFeeMax: fields.fee_month_max,
    platformStarCode: null,
    evaluationCount: fields.eval_count,
    overallEvaluation: fields.evaluation,
    functionPositioningLabel: null,
    platformTagsRaw: fields.tags?.join(',') ?? null,
    hasDetail: true,
    listObservationCount: 0,
    detailObservationCount: 1,
    conflictFields: old?.listedBeds !== null && old?.listedBeds !== undefined &&
      fields.total_beds !== null && old.listedBeds !== fields.total_beds ? ['listedBeds'] : [],
    listedContactPhone: resolved(fields.phone),
    serviceCategoryLabel: resolved(fields.services?.join(',') ?? null),
    subsidyCode: resolved<string>(null),
    dayCareBeds: resolved(fields.rt_beds),
    fullCareBeds: resolved(fields.beds),
    listObservedAtUtc: null,
    sourceKind: 'csv',
    collectorStatus: fields.status,
    csvUpdatedAtLocal: fields.updated_at,
  };
}

export function buildMcaCatalogProjection(source: Buffer, observedManifest: McaPublicManifest,
  observedIndex: McaPublicIndex, generatedAtUtc: string): McaCatalogProjection {
  if (observedManifest.snapshotId !== observedIndex.snapshotId ||
    observedManifest.recordCount !== observedIndex.records.length) throw new Error('Observed manifest/index mismatch');
  if (Number.isNaN(Date.parse(generatedAtUtc)) || !generatedAtUtc.endsWith('Z')) {
    throw new Error('Invalid UTC generation timestamp');
  }
  const fields = parseCsv(source);
  const sourceCsvSha256 = hash(source);
  const snapshotId = 'catalog-' + hash(sourceCsvSha256 + ':' + observedManifest.snapshotId).slice(0, 24);
  const records = new Map<string, McaCatalogIndexRecord>(observedIndex.records.map(record =>
    [record.mcaId, { ...record, sourceKind: 'observed' as const,
      collectorStatus: null, csvUpdatedAtLocal: null }]));
  const details: McaCatalogCsvDetail[] = [];
  let overlapCount = 0;
  for (const row of fields) {
    const old = records.get(row.org_id);
    if (old) overlapCount++;
    records.set(row.org_id, csvIndex(row, old));
    details.push({ schemaVersion: 1, snapshotId, mcaId: row.org_id, sourceKind: 'csv', fields: row });
  }
  const indexRecords = [...records.values()].sort((a, b) => a.mcaId < b.mcaId ? -1 : a.mcaId > b.mcaId ? 1 : 0);
  const index: McaCatalogIndex = { schemaVersion: 1, snapshotId, records: indexRecords };
  const shards = buildMcaCatalogShardProjection(index);
  return {
    manifest: {
      schemaVersion: 1, scope: 'partial_mca_csv_catalog', snapshotId,
      observedSnapshotId: observedManifest.snapshotId, sourceCsvSha256,
      csvExportDate: MCA_CATALOG_RELEASE_SOURCE.csvExportDate, generatedAtUtc, csvRowCount: fields.length,
      csvStaleCount: fields.filter(item => item.status === 'stale').length,
      observedRecordCount: observedIndex.records.length, overlapCount,
      recordCount: indexRecords.length, detailCount: indexRecords.filter(item => item.hasDetail).length,
      directory: shards.directory,
      nationalComplete: false, currentStatusVerified: false,
      metadata: structuredClone(MCA_CATALOG_METADATA),
    },
    index,
    shards,
    details,
  };
}

function writeJson(file: string, data: unknown): void {
  writeFileSync(file, JSON.stringify(data) + '\n', 'utf8');
}

/** Stages a complete replacement before switching the public directory. */
export function publishMcaCatalogProjection(projection: McaCatalogProjection, outputDir: string): void {
  const parent = path.dirname(outputDir);
  mkdirSync(parent, { recursive: true });
  const stage = mkdtempSync(path.join(parent, '.mca-catalog-stage-'));
  const backup = path.join(parent, '.mca-catalog-backup-' + randomUUID());
  let movedExisting = false;
  try {
    mkdirSync(path.join(stage, 'details'));
    mkdirSync(path.join(stage, 'pages'));
    mkdirSync(path.join(stage, 'regions'));
    writeJson(path.join(stage, 'manifest.v1.json'), projection.manifest);
    writeJson(path.join(stage, 'index.v1.json'), projection.index);
    writeJson(path.join(stage, projection.manifest.directory.searchIndex.path), projection.shards.searchIndex);
    for (const shard of projection.shards.pages) {
      const reference = projection.manifest.directory.pages[shard.page - 1];
      writeJson(path.join(stage, reference.path), shard);
    }
    for (const [index, shard] of projection.shards.regions.entries()) {
      const reference = projection.manifest.directory.regions[index];
      writeJson(path.join(stage, reference.path), shard);
    }
    for (const detail of projection.details) {
      writeJson(path.join(stage, 'details', hash(detail.mcaId) + '.v1.json'), detail);
    }
    if (existsSync(outputDir)) {
      const entries = readdirSync(outputDir).sort();
      const currentManifest = JSON.parse(readFileSync(path.join(outputDir, 'manifest.v1.json'), 'utf8')) as Record<string, unknown>;
      const hasPageDirectory = entries.includes('pages');
      const hasRegionDirectory = entries.includes('regions');
      const hasSearchIndex = entries.includes('search.v1.json');
      if (hasPageDirectory !== hasRegionDirectory ||
        entries.join(',') !== (hasPageDirectory
          ? hasSearchIndex
          ? 'details,index.v1.json,manifest.v1.json,pages,regions,search.v1.json'
          : 'details,index.v1.json,manifest.v1.json,pages,regions'
          : hasSearchIndex
            ? 'details,index.v1.json,manifest.v1.json,search.v1.json'
            : 'details,index.v1.json,manifest.v1.json')) {
        throw new Error('Refusing to overwrite non-catalog files in ' + outputDir);
      }
      const previous = JSON.parse(readFileSync(path.join(outputDir, 'index.v1.json'), 'utf8')) as McaCatalogIndex;
      const expectedDetails = previous.records.filter(item => item.sourceKind === 'csv')
        .map(item => hash(item.mcaId) + '.v1.json').sort();
      const actualDetails = readdirSync(path.join(outputDir, 'details')).sort();
      if (expectedDetails.length !== actualDetails.length ||
        expectedDetails.some((name, index) => name !== actualDetails[index])) {
        throw new Error('Refusing to overwrite unexpected or unreviewed catalog detail files');
      }
      if (hasPageDirectory) {
        const directory = currentManifest.directory;
        const validCurrentDirectory = hasSearchIndex && isValidMcaCatalogDirectoryManifest(directory, previous.records.length);
        const legacy = directory as { pages?: { path?: unknown }[]; regions?: { path?: unknown }[] } | undefined;
        const validLegacyDirectory = !hasSearchIndex && !!legacy && Array.isArray(legacy.pages) && Array.isArray(legacy.regions) &&
          legacy.pages.length > 0 && legacy.pages.every(item => typeof item.path === 'string' && /^pages\/\d{5}\.v1\.json$/.test(item.path)) &&
          legacy.regions.length > 0 && legacy.regions.every(item => typeof item.path === 'string' && /^regions\/\d{4}\.v1\.json$/.test(item.path));
        if (!validCurrentDirectory && !validLegacyDirectory) {
          throw new Error('Refusing to overwrite catalog shards with an invalid manifest');
        }
        const pageNames = legacy!.pages!.map(item => path.basename(item.path as string)).sort();
        const regionNames = legacy!.regions!.map(item => path.basename(item.path as string)).sort();
        if (readdirSync(path.join(outputDir, 'pages')).sort().join(',') !== pageNames.join(',') ||
          readdirSync(path.join(outputDir, 'regions')).sort().join(',') !== regionNames.join(',')) {
          throw new Error('Refusing to overwrite unexpected or unreviewed catalog shard files');
        }
      }
      if (hasSearchIndex) {
        const currentSearch = JSON.parse(readFileSync(path.join(outputDir, 'search.v1.json'), 'utf8')) as McaCatalogSearchIndex;
        if (currentSearch.schemaVersion !== 1 || currentSearch.snapshotId !== previous.snapshotId ||
            currentSearch.records.length !== previous.records.length ||
            JSON.stringify(currentSearch.records) !== JSON.stringify(previous.records.map(mcaCatalogSearchTuple))) {
          throw new Error('Refusing to overwrite an invalid or mismatched catalog search index');
        }
      }
      renameSync(outputDir, backup);
      movedExisting = true;
    }
    renameSync(stage, outputDir);
    if (movedExisting) rmSync(backup, { recursive: true, force: true });
  } catch (error) {
    if (movedExisting && !existsSync(outputDir)) renameSync(backup, outputDir);
    throw error;
  } finally {
    if (existsSync(stage)) rmSync(stage, { recursive: true, force: true });
  }
}

function cli(): void {
  const args = process.argv.slice(2);
  if (args.length === 1 && args[0] === '--rebuild-current-output') {
    const oldManifest = JSON.parse(readFileSync(path.join(MCA_CATALOG_PUBLIC_DIR, 'manifest.v1.json'), 'utf8')) as Omit<McaCatalogManifest, 'directory'> & { directory?: McaCatalogManifest['directory'] };
    const index = JSON.parse(readFileSync(path.join(MCA_CATALOG_PUBLIC_DIR, 'index.v1.json'), 'utf8')) as McaCatalogIndex;
    if (index.snapshotId !== oldManifest.snapshotId || index.records.length !== oldManifest.recordCount) {
      throw new Error('Current catalog manifest/index mismatch');
    }
    const shards = buildMcaCatalogShardProjection(index);
    const manifest: McaCatalogManifest = {
      ...oldManifest,
      directory: shards.directory,
      metadata: { ...oldManifest.metadata, distributions: structuredClone(MCA_CATALOG_METADATA.distributions) },
    };
    const details = index.records.filter(record => record.sourceKind === 'csv').map(record =>
      JSON.parse(readFileSync(path.join(MCA_CATALOG_PUBLIC_DIR, record.detailPath), 'utf8')) as McaCatalogCsvDetail);
    publishMcaCatalogProjection({ manifest, index, shards, details }, MCA_CATALOG_PUBLIC_DIR);
    console.log('MCA catalog shards rebuilt: ' + index.records.length + ' index records, ' +
      shards.pages.length + ' page shards, ' + shards.regions.length + ' region shards.');
    return;
  }
  if (args.length !== 2 || args[0] !== '--input') {
    throw new Error('Usage: tsx scripts/import-mca-catalog.ts --input <CSV path> | --rebuild-current-output');
  }
  const source = readFileSync(args[1]);
  const actualSha256 = hash(source);
  if (actualSha256 !== MCA_CATALOG_SOURCE_SHA256) throw new Error('CSV SHA-256 differs from reviewed source');
  const observedManifest = JSON.parse(readFileSync(path.join(OBSERVED, 'manifest.v1.json'), 'utf8')) as McaPublicManifest;
  const observedIndex = JSON.parse(readFileSync(path.join(OBSERVED, 'index.v1.json'), 'utf8')) as McaPublicIndex;
  const projection = buildMcaCatalogProjection(source, observedManifest, observedIndex, new Date().toISOString());
  const expected = MCA_CATALOG_RELEASE_SOURCE;
  if (projection.manifest.csvRowCount !== expected.csvRowCount || projection.manifest.csvStaleCount !== expected.csvStaleCount ||
    projection.manifest.observedRecordCount !== expected.observedRecordCount || projection.manifest.overlapCount !== expected.overlapCount ||
    projection.manifest.recordCount !== expected.recordCount || projection.manifest.detailCount !== expected.detailCount) {
    throw new Error('Catalog release counts differ from reviewed source');
  }
  publishMcaCatalogProjection(projection, MCA_CATALOG_PUBLIC_DIR);
  console.log('MCA catalog: ' + projection.manifest.recordCount + ' index, ' +
    projection.manifest.detailCount + ' details (' + projection.manifest.csvRowCount + ' CSV rows), SHA-256 ' + actualSha256);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) cli();
