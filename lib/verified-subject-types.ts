/** Published contract for the trusted commercial-registry projection.
 *
 * Every record here already passed the adoption gate: the facility's registration
 * channel is 工商 and its 18-character unified social credit code is confirmed by two
 * independent sources. `trust` separates a full registry profile from a confirmed
 * code that never received one, so the page cannot imply a profile that is absent.
 */

export type VerifiedSubjectTrust = 'verified' | 'code-only';

export const VERIFIED_SUBJECT_FIELDS = [
  'id', 'rowNumber', 'name', 'province', 'city', 'district', 'creditCode', 'trust',
  'subjectName', 'subjectType', 'registrationStatus', 'legalRepresentative',
  'registeredCapitalWan', 'establishedAt', 'registeredAddress', 'insuredPersons',
  'matchLevel', 'matchBasis', 'geoConsistency', 'bedsTotal', 'facilityAddress',
] as const;

export const VERIFIED_SUBJECT_INDEX_FIELDS = [
  'id', 'rowNumber', 'name', 'district', 'creditCode', 'trust', 'chunk',
] as const;

export interface VerifiedSubjectSource {
  id: string;
  filename: string;
  sha256: string;
  bytes: number;
  rowCount: number;
  asOf: string | null;
}

export interface VerifiedSubjectCity {
  slug: string;
  name: string;
  count: number;
  verifiedCount: number;
  codeOnlyCount: number;
  indexPath: string;
}

export interface VerifiedSubjectProvince {
  slug: string;
  name: string;
  count: number;
  verifiedCount: number;
  codeOnlyCount: number;
  cities: VerifiedSubjectCity[];
}

export interface VerifiedSubjectManifest {
  schemaVersion: 1;
  dataset: 'verified-subjects';
  snapshotId: string;
  exportedAt: string;
  registryType: string;
  evidenceGate: string;
  rowCount: number;
  verifiedCount: number;
  codeOnlyCount: number;
  withheldCount: number;
  source: VerifiedSubjectSource;
  provinces: VerifiedSubjectProvince[];
}

export interface VerifiedSubjectIndexRecord {
  id: string;
  rowNumber: number;
  name: string;
  district: string | null;
  creditCode: string;
  trust: VerifiedSubjectTrust;
  chunk: string;
}

export interface VerifiedSubjectIndex {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: VerifiedSubjectIndexRecord[];
}

export interface VerifiedSubjectRecord extends Omit<VerifiedSubjectIndexRecord, 'chunk'> {
  province: string;
  city: string;
  subjectName: string | null;
  subjectType: string | null;
  registrationStatus: string | null;
  legalRepresentative: string | null;
  registeredCapitalWan: number | null;
  establishedAt: string | null;
  registeredAddress: string | null;
  insuredPersons: number | null;
  matchLevel: string | null;
  matchBasis: string;
  geoConsistency: string | null;
  bedsTotal: number | null;
  facilityAddress: string | null;
}

export interface VerifiedSubjectChunk {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: VerifiedSubjectRecord[];
}

/** Labels stay here so every surface describes the same tier the same way. */
export const TRUST_LABELS: Record<VerifiedSubjectTrust, string> = {
  verified: '代码双源印证 · 含工商档案',
  'code-only': '代码双源印证 · 未取得工商档案',
};

export const MATCH_LEVEL_LABELS: Record<string, string> = {
  A: '代码直连',
  B: '名称+区县+存续',
  C: '名称到市级',
  K0: '字号等值',
  K1: '字号包含',
};
