/** 本次审阅的唯一采集批次；更新时同时迁移导入、读取和公开产物校验。 */
export const MCA_CATALOG_RELEASE_SOURCE = {
  sourceDatabaseSha256: 'ec0b90091fbc63e2d841c2a6aeb6c4324aafe4ceb2987ea80fc885983bf340a2',
  sourceRawCsvSha256: '12e88057c6eaa391ed6dc41cc35456dfd4d68ed60b0646d6b9388f76de4b6017',
  sourceCsvSha256: '8ed942c1f0f8c4611dd6e17b6cb9c33d734f6e0d1b612ea42a5e7b3cea48e7cc',
  sourceFailedCsvSha256: '9c5744f81e88c6c51ac6479a33a46ca595ab110f88d2cce3783aebddac22661f',
  sourceRowCount: 30814,
  failedRowCount: 25,
  csvExportDate: '2026-11-30',
  csvRowCount: 30789,
  csvStaleCount: 3,
  observedRecordCount: 3726,
  overlapCount: 2933,
  recordCount: 31582,
  detailCount: 30814,
} as const;

/** 精确结束匹配同时排除末尾换行；保留来源 ID 大小写和下划线。 */
export const MCA_CATALOG_ID_PATTERN = /^[A-Za-z0-9_]{4,32}(?![\s\S])/;
