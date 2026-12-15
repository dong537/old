export type ReferenceCodeStatus = 'valid' | 'missing' | 'placeholder' | 'invalid';

export const REFERENCE_SOURCE_FIELD_NAMES = [
  '统一社会信用代码', '地址', '行政区划代码', '机构名称', '地区', '床位数',
  '省份', '城市', '区县', '经度', '纬度',
] as const;

export interface ReferenceCity {
  slug: string;
  name: string;
  count: number;
  indexPath: string;
}

export interface ReferenceProvince {
  slug: string;
  name: string;
  count: number;
  cities: ReferenceCity[];
}

export interface ReferenceManifest {
  schemaVersion: 1;
  snapshotId: string;
  receivedAt: string;
  rowCount: number;
  source: { title: string; sha256: string; asOf: null };
  provinces: ReferenceProvince[];
}

export interface ReferenceIndexRecord {
  id: string;
  sourceRow: number;
  name: string;
  region: string;
  address: string | null;
  beds: number;
  chunk: string;
  /** Cleanup finding retained beside the original address observation. */
  addressStatus?: 'fragment' | 'misaligned';
  /** Added from a validated detail chunk only when needed to resolve a primary-record tie. */
  creditCode?: string | null;
}

export interface ReferenceNationalSearchRecord extends ReferenceIndexRecord {
  provinceSlug: string;
  citySlug: string;
}

export interface ReferenceNationalSearchIndex {
  schemaVersion: 1;
  snapshotId: string;
  records: ReferenceNationalSearchRecord[];
}

export interface ReferenceIndex {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: ReferenceIndexRecord[];
}

export interface ReferenceDetailRecord extends Omit<ReferenceIndexRecord, 'chunk'> {
  creditCode: string | null;
  codeStatus: ReferenceCodeStatus;
  sourceFields: Record<string, string | number | null>;
  /** Preserved observations from source rows removed by the approved cleanup. */
  mergedFrom?: ReferenceMergedObservation[];
  officialVerified?: { orgId: string; evidence: string; verdict: string; checked: string };
  addressBefore?: string;
  addressFrom?: string;
  addressOriginal?: string;
  codeFrom?: string;
  /** Set on merged display projections only when both coordinates came from one source row. */
  mapPointSourceRow?: number | null;
}

export interface ReferenceMergedObservation {
  id: string;
  sourceRow: number;
  reason: string;
  address?: string | null;
  beds?: number | null;
  creditCode?: string | null;
  detailSource?: string;
  officialOrgId?: string;
}

export interface ReferenceRecordGroup {
  /** The most complete record, used as the display base. */
  primary: ReferenceDetailRecord;
  /** All records with the same normalized name and region, including primary. */
  records: ReferenceDetailRecord[];
  sourceRows: number[];
  bedVariants: { sourceRow: number; value: number }[];
  addressVariants: { sourceRow: number; value: string }[];
}

export interface ReferenceChunk {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: ReferenceDetailRecord[];
}

export interface ReferenceLinksManifest {
  schemaVersion: 1;
  snapshotId: string;
  referenceSnapshotId: string;
  officialSnapshotId: string;
  guangdongSnapshotId: string;
  linkedReferenceCount: number;
  matchCount: number;
  regionCount: number;
}

export interface ReferenceOfficialMatch {
  kind: 'nationalOfficial' | 'guangdongOfficial';
  id: string;
  provinceSlug: string | null;
  citySlug: string | null;
  city: string;
  sourceTitle: string;
}

export interface ReferenceLinksCityFile {
  schemaVersion: 1;
  snapshotId: string;
  referenceSnapshotId: string;
  provinceSlug: string;
  citySlug: string;
  links: { referenceId: string; matches: ReferenceOfficialMatch[] }[];
}
