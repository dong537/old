import { sitePath } from './site-path';
import type { ProvinceHistoryAssociation, ProvinceOfficialHistoryCatalog, ProvinceOfficialHistoryRecord } from './province-history-types';

const catalogFields = ['schemaVersion', 'snapshotId', 'sourceSnapshotId', 'referenceSnapshotId', 'records'];
const associationFields = ['referenceId', 'status', 'creditCodeMatch', 'addressMatch'];
const nullableTextFields = ['sourcePublishedAt', 'sourceAsOf', 'address', 'district', 'institutionNature',
  'starLevel', 'statusAsPublished', 'medicalCareIntegration', 'designatedMedicalInsurance', 'creditCode', 'filingNumber'];
const countFields = ['totalBeds', 'nursingBeds', 'residentCount', 'vacantBeds'];
const recordFields = ['recordId', 'name', 'city', 'sourceUrl', 'sourceTitle', 'sourceSha256', 'sourceHashRole',
  'sourceRow', ...nullableTextFields, ...countFields, 'buildingAreaSquareMeters', 'associations'];

export interface ProvinceHistorySnapshots {
  sourceSnapshotId?: string;
  referenceSnapshotId?: string;
}

function hasExactFields(value: Record<string, unknown>, expected: string[]): boolean {
  return Object.keys(value).length === expected.length && expected.every(key => Object.hasOwn(value, key));
}

function isSourceUrl(value: unknown): boolean {
  if (typeof value !== 'string' || value !== value.trim()) return false;
  try {
    const url = new URL(value);
    return (url.protocol === 'https:' || url.protocol === 'http:') && Boolean(url.hostname) && !url.username && !url.password;
  } catch { return false; }
}

function isNullableText(value: unknown): boolean {
  return value === null || (typeof value === 'string' && value.trim().length > 0);
}

function isCount(value: unknown): boolean {
  return value === null || (typeof value === 'number' && Number.isSafeInteger(value) && value >= 0);
}

function isAssociation(value: unknown): value is ProvinceHistoryAssociation {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const item = value as Record<string, unknown>;
  return hasExactFields(item, associationFields) && typeof item.referenceId === 'string' && /^qi-[a-f\d]{12}-\d+$/.test(item.referenceId) &&
    item.creditCodeMatch === 'match' && (
      (item.status === 'verified' && item.addressMatch === 'match') ||
      (item.status === 'address-different' && item.addressMatch === 'different') ||
      (item.status === 'address-unavailable' && (item.addressMatch === 'reference-missing' || item.addressMatch === 'official-missing'))
    );
}

function isHistoryRecord(value: unknown): value is ProvinceOfficialHistoryRecord {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const record = value as Record<string, unknown>;
  return hasExactFields(record, recordFields) && typeof record.recordId === 'string' && /^gd-src-\d{6}$/.test(record.recordId) &&
    ['name', 'city', 'sourceTitle', 'sourceRow'].every(key => typeof record[key] === 'string' && (record[key] as string).trim().length > 0) &&
    isSourceUrl(record.sourceUrl) &&
    typeof record.sourceSha256 === 'string' && /^[a-f\d]{64}$/.test(record.sourceSha256) &&
    (record.sourceHashRole === 'original-document' || record.sourceHashRole === 'frozen-projection') &&
    nullableTextFields.every(key => isNullableText(record[key])) &&
    countFields.every(key => isCount(record[key])) &&
    (record.buildingAreaSquareMeters === null || (typeof record.buildingAreaSquareMeters === 'number' &&
      Number.isFinite(record.buildingAreaSquareMeters) && record.buildingAreaSquareMeters >= 0)) &&
    Array.isArray(record.associations) && record.associations.every(isAssociation) &&
    new Set(record.associations.map(item => item.referenceId)).size === record.associations.length &&
    (!record.associations.length || typeof record.creditCode === 'string');
}

export function isProvinceOfficialHistoryCatalog(value: unknown, expected: ProvinceHistorySnapshots = {}): value is ProvinceOfficialHistoryCatalog {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const catalog = value as Record<string, unknown>;
  return hasExactFields(catalog, catalogFields) && catalog.schemaVersion === 1 && typeof catalog.snapshotId === 'string' && /^v1-[a-f\d]{16}-official-history$/.test(catalog.snapshotId) &&
    typeof catalog.sourceSnapshotId === 'string' && /^v1-[a-f\d]{16}$/.test(catalog.sourceSnapshotId) &&
    catalog.snapshotId === catalog.sourceSnapshotId + '-official-history' &&
    (expected.sourceSnapshotId === undefined || catalog.sourceSnapshotId === expected.sourceSnapshotId) &&
    (expected.referenceSnapshotId === undefined || catalog.referenceSnapshotId === expected.referenceSnapshotId) &&
    typeof catalog.referenceSnapshotId === 'string' && /^v1-[a-f\d]{16}$/.test(catalog.referenceSnapshotId) && Array.isArray(catalog.records) &&
    catalog.records.length > 0 && catalog.records.every(isHistoryRecord) &&
    new Set(catalog.records.map(record => (record as ProvinceOfficialHistoryRecord).recordId)).size === catalog.records.length;
}

export async function loadProvinceOfficialHistory(signal: AbortSignal, fetcher: typeof fetch = fetch, expected: ProvinceHistorySnapshots = {}): Promise<ProvinceOfficialHistoryCatalog> {
  const response = await fetcher(sitePath('/data/guangdong-official-history.v1.json'), { signal });
  if (!response.ok) throw new Error('官方历史资料读取失败（HTTP ' + response.status + '）。');
  const value: unknown = await response.json();
  if (!isProvinceOfficialHistoryCatalog(value)) throw new Error('官方历史资料格式无效。');
  if (!isProvinceOfficialHistoryCatalog(value, expected)) throw new Error('官方历史资料与当前来源或线索快照不一致。');
  return value;
}

export function findProvinceOfficialHistoryAssociations(catalog: ProvinceOfficialHistoryCatalog, referenceId: string) {
  return catalog.records.flatMap(record => {
    const association = record.associations.find(item => item.referenceId === referenceId);
    return association ? [{ record, association }] : [];
  });
}

export interface ProvinceHistoryReferenceSource {
  referenceId: string;
  sourceRow: number;
  creditCode: string | null;
  beds: number | null;
  mergedAlias: boolean;
}

export type ProvinceHistoryGroupMatch = ReturnType<typeof findProvinceOfficialHistoryAssociations>[number] & {
  referenceId: string;
  sourceRow: number;
  sourceBedsValue: number | null;
  mergedAlias: boolean;
};

/** Prefer a direct current-row association and use only explicitly retained merge aliases as fallback. */
export function findProvinceOfficialHistoryGroupAssociations(
  catalog: ProvinceOfficialHistoryCatalog,
  sources: readonly ProvinceHistoryReferenceSource[],
): ProvinceHistoryGroupMatch[] {
  const matches = new Map<string, ProvinceHistoryGroupMatch>();
  const orderedSources = [...sources].sort((a, b) => Number(a.mergedAlias) - Number(b.mergedAlias) || a.sourceRow - b.sourceRow);
  for (const source of orderedSources) {
    if (!source.creditCode) continue;
    for (const match of findProvinceOfficialHistoryAssociations(catalog, source.referenceId)) {
      if (match.record.creditCode !== source.creditCode) continue;
      if (matches.has(match.record.recordId)) continue;
      matches.set(match.record.recordId, {
        ...match,
        referenceId: source.referenceId,
        sourceRow: source.sourceRow,
        sourceBedsValue: source.beds,
        mergedAlias: source.mergedAlias,
      });
    }
  }
  return [...matches.values()];
}
