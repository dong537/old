import type { QccNationalProvince, QccNationalSourceFile } from './qcc-national-types';

export interface EnterpriseArticleSection {
  heading: string;
  paragraphs: string[];
}

export interface EnterpriseArticleSource {
  sourceId: string;
  filename: string;
  sha256: string;
  rowNumber: number;
}

export interface EnterpriseArticle {
  id: string;
  name: string;
  creditCode: string;
  province: string;
  city: string;
  district: string | null;
  registrationStatus: string | null;
  title: string;
  summary: string;
  authorLabel: '本站资料整理';
  publishedAt: string;
  updatedAt: string;
  evidenceAsOf: string;
  sections: EnterpriseArticleSection[];
  source: EnterpriseArticleSource;
  sourceSnapshotId: string;
}

export interface EnterpriseArticleManifest {
  schemaVersion: 1;
  snapshotId: string;
  sourceSnapshotId: string;
  exportedAt: string;
  publishedAt: string;
  updatedAt: string;
  sourceRowCount: number;
  total: number;
  excluded: { missing: number; invalid: number };
  chunkSize: 100;
  contentSha256: string;
  sourceFiles: QccNationalSourceFile[];
  provinces: QccNationalProvince[];
}

export interface EnterpriseArticleIndexRecord {
  id: string;
  name: string;
  creditCode: string;
  title: string;
  summary: string;
  sourceId: string;
  rowNumber: number;
  chunk: string;
}

export interface EnterpriseArticleIndex {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: EnterpriseArticleIndexRecord[];
}

export interface EnterpriseArticleChunk {
  schemaVersion: 1;
  snapshotId: string;
  provinceSlug: string;
  citySlug: string;
  records: EnterpriseArticle[];
}
