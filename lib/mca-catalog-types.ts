import type { McaPublicIndexRecord } from './mca-public-types';
import type { MCA_CATALOG_RELEASE_SOURCE } from './mca-catalog-release-source';
import type { McaCatalogDirectoryManifest } from './mca-catalog-shards';

/** The locked input layout; images_json stays private until image URLs can be reviewed. */
export const MCA_CSV_COLUMNS = [
  'org_id', 'name', 'org_type', 'area', 'area_code', 'address', 'contact', 'phone',
  'found_date', 'building_area', 'tags', 'services', 'total_beds', 'beds',
  'nursing_beds', 'fee_month_min', 'fee_month_max', 'fee_bed_min', 'fee_bed_max',
  'fee_care_min', 'fee_care_max', 'fee_meal_min', 'fee_meal_max', 'intro',
  'service_detail', 'service_team', 'service_time', 'service_radius',
  'service_radius_explain', 'point', 'risk_level', 'evaluation', 'eval_count',
  'fee_detail_json', 'images_json', 'status', 'updated_at', 'cx_beds',
  'cx_nursing_beds', 'cx_fee_day_min', 'cx_fee_day_max', 'cx_fee_detail_json',
  'rt_beds', 'rt_nursing_beds', 'rt_fee_day_min', 'rt_fee_day_max',
  'rt_fee_detail_json', 'home_fee_time_min', 'home_fee_time_max',
  'home_service_project', 'assess_fee_home', 'assess_fee_site',
] as const;

export type McaCsvColumn = typeof MCA_CSV_COLUMNS[number];
export const MCA_CATALOG_CSV_FIELDS = MCA_CSV_COLUMNS.filter(
  (column): column is Exclude<McaCsvColumn, 'images_json'> => column !== 'images_json',
);

export type McaCatalogFieldType = 'string' | 'number' | 'string[]' | 'object[]';

type PublicCsvField = Exclude<McaCsvColumn, 'images_json'>;

export const MCA_CATALOG_FIELD_LABELS: Record<PublicCsvField, string> = {
  org_id: '记录编号', name: '机构名称', org_type: '机构类型原文', area: '地区原文',
  area_code: '地区代码', address: '地址', contact: '联系人', phone: '联系电话',
  found_date: '平台列示日期（原值）', building_area: '建筑面积（平方米）',
  tags: '平台标签原文（资质未核）', services: '平台列示服务类别',
  total_beds: '总床位', beds: '全托床位', nursing_beds: '护理型床位',
  fee_month_min: '月总费用下限（元/月）', fee_month_max: '月总费用上限（元/月）',
  fee_bed_min: '床位费下限（元/月）', fee_bed_max: '床位费上限（元/月）',
  fee_care_min: '护理费下限（元/月）', fee_care_max: '护理费上限（元/月）',
  fee_meal_min: '膳食费下限（元/月）', fee_meal_max: '膳食费上限（元/月）',
  intro: '机构介绍', service_detail: '服务内容', service_team: '服务团队',
  service_time: '服务时间', service_radius: '服务范围', service_radius_explain: '服务说明',
  point: '平台原始坐标（未定位核验）', risk_level: '平台风险原码（含义未核）',
  evaluation: '平台综合评价原值（量表未核）', eval_count: '平台评价次数',
  fee_detail_json: '分项收费', status: '采集器状态原值（非机构在营状态）',
  updated_at: '采集器本地时间原值（时区未提供）',
  cx_beds: '喘息服务床位', cx_nursing_beds: '喘息服务护理型床位',
  cx_fee_day_min: '喘息服务费用下限（元/天）', cx_fee_day_max: '喘息服务费用上限（元/天）',
  cx_fee_detail_json: '喘息服务分项收费',
  rt_beds: '日托服务床位', rt_nursing_beds: '日托服务护理型床位',
  rt_fee_day_min: '日托服务费用下限（元/天）', rt_fee_day_max: '日托服务费用上限（元/天）',
  rt_fee_detail_json: '日托服务分项收费',
  home_fee_time_min: '上门服务费用下限（元/次）', home_fee_time_max: '上门服务费用上限（元/次）',
  home_service_project: '上门服务项目', assess_fee_home: '上门能力评估费（元）',
  assess_fee_site: '站点能力评估费（元）',
};

export interface McaCatalogFieldDefinition {
  name: PublicCsvField;
  type: McaCatalogFieldType;
  nullable: boolean;
  description: string;
  semantics: string;
}

const requiredCatalogFields = new Set<PublicCsvField>(['org_id', 'name', 'org_type', 'area', 'area_code', 'status', 'updated_at']);

export interface McaCatalogMetadata {
  description: string;
  fieldDefinitions: McaCatalogFieldDefinition[];
  coverage: {
    included: string;
    excluded: string[];
    nationalComplete: false;
    currentStatusVerified: false;
    notes: string[];
  };
  distributions: {
    path: string;
    mediaType: 'application/json';
    description: string;
  }[];
  license: {
    status: 'not-stated';
    note: string;
  };
  changelog: {
    snapshotId: string;
    csvExportDate: string;
    generatedAtUtc: string;
    csvRowCount: number;
    recordCount: number;
  }[];
}

const fieldType = (name: McaCatalogFieldDefinition['name']): McaCatalogFieldType => {
  if (['tags', 'services'].includes(name)) return 'string[]';
  if (['fee_detail_json', 'cx_fee_detail_json', 'rt_fee_detail_json'].includes(name)) return 'object[]';
  if (['building_area', 'total_beds', 'beds', 'nursing_beds', 'fee_month_min', 'fee_month_max',
    'fee_bed_min', 'fee_bed_max', 'fee_care_min', 'fee_care_max', 'fee_meal_min', 'fee_meal_max',
    'evaluation', 'eval_count', 'cx_beds', 'cx_nursing_beds', 'cx_fee_day_min', 'cx_fee_day_max',
    'rt_beds', 'rt_nursing_beds', 'rt_fee_day_min', 'rt_fee_day_max', 'home_fee_time_min',
    'home_fee_time_max', 'assess_fee_home', 'assess_fee_site'].includes(name)) return 'number';
  return 'string';
};

const fieldSemantics: Partial<Record<McaCatalogFieldDefinition['name'], string>> = {
  updated_at: '采集器本地时间，原值没有时区，不是来源发布时间或资料截至时间。',
  status: '仅表示采集器记录状态 ok 或 stale，不表示机构当前在营状态。',
  found_date: '平台列示日期，未核定为工商成立日期。',
  risk_level: '平台原始代码，语义未经核验，不推断为风险评级。',
  evaluation: '平台原始评价值，量表未经核验。',
  eval_count: '平台列示评价条数，0 不等于零分差评。',
  fee_month_min: '来源列示费用区间下限，不是本站报价，0 不等于免费。',
  fee_month_max: '来源列示费用区间上限，不是本站报价，0 不等于免费。',
  fee_bed_min: '来源列示费用区间下限，不是本站报价，0 不等于免费。',
  fee_bed_max: '来源列示费用区间上限，不是本站报价，0 不等于免费。',
  fee_care_min: '来源列示费用区间下限，不是本站报价，0 不等于免费。',
  fee_care_max: '来源列示费用区间上限，不是本站报价，0 不等于免费。',
  fee_meal_min: '来源列示费用区间下限，不是本站报价，0 不等于免费。',
  fee_meal_max: '来源列示费用区间上限，不是本站报价，0 不等于免费。',
};

export const MCA_CATALOG_FIELD_DEFINITIONS: McaCatalogFieldDefinition[] = MCA_CATALOG_CSV_FIELDS.map((name) => ({
  name,
  type: fieldType(name),
  nullable: !requiredCatalogFields.has(name),
  description: MCA_CATALOG_FIELD_LABELS[name],
  semantics: fieldSemantics[name] ?? '按来源原值保留，具体含义以来源字段上下文为准。',
}));

export const MCA_CATALOG_METADATA: McaCatalogMetadata = {
  description: '全国养老服务信息平台部分机构历史资料的版本化公开投影。',
  fieldDefinitions: MCA_CATALOG_FIELD_DEFINITIONS,
  coverage: {
    included: '一份 CSV 详情导出与既有观察索引按机构 ID 合并后的公开投影。',
    excluded: ['全国全量机构', '当前在营状态', '来源图片资源标识及链接'],
    nationalComplete: false,
    currentStatusVerified: false,
    notes: [
      '缺失值不等于零，零值也不等于免费。',
      '费用为来源列示区间，本站不构成报价。',
      '时间范围表示来源快照与导出日期，不代表每条记录的业务日期。',
    ],
  },
  distributions: [
    { path: 'manifest.v1.json', mediaType: 'application/json', description: '数据集清单、字段定义、口径和版本历史。' },
    { path: 'index.v1.json', mediaType: 'application/json', description: '按机构 ID 编排的公开索引。' },
    { path: 'search.v1.json', mediaType: 'application/json', description: '按机构列表字段生成的轻量全国搜索索引。' },
    { path: 'pages/{page}.v1.json', mediaType: 'application/json', description: '按公开列表页码分块的机构索引。' },
    { path: 'regions/{region}.v1.json', mediaType: 'application/json', description: '按省级地区分块的机构索引，未归属地区单独列出。' },
    { path: 'details/{sha256(mcaId)}.v1.json', mediaType: 'application/json', description: '按机构 ID 分发的公开详情。' },
  ],
  license: { status: 'not-stated', note: '原始来源未说明聚合投影的再分发授权。' },
  changelog: [
    { snapshotId: 'catalog-8082485b1df6cabab947878a', csvExportDate: '2026-11-23', generatedAtUtc: '2026-11-23T05:11:48.673Z', csvRowCount: 3497, recordCount: 6520 },
    { snapshotId: 'catalog-53df6b12f2e8de987de35c0d', csvExportDate: '2026-11-25', generatedAtUtc: '2026-11-25T02:10:18.101Z', csvRowCount: 9436, recordCount: 11771 },
    { snapshotId: 'catalog-b2a1cec3e46a468eb37f188e', csvExportDate: '2026-11-30', generatedAtUtc: '2026-11-30T08:04:02.267Z', csvRowCount: 30789, recordCount: 31582 },
  ],
};

export interface McaCatalogChargeItem {
  serviceType: string | null;
  project: string | null;
  priceRangeText: string | null;
}

/** One typed value for each CSV column except images_json; null never means zero. */
export interface McaCatalogCsvFields {
  org_id: string;
  name: string;
  org_type: string;
  area: string;
  area_code: string;
  address: string | null;
  contact: string | null;
  phone: string | null;
  found_date: string | null;
  building_area: number | null;
  tags: string[] | null;
  services: string[] | null;
  total_beds: number | null;
  beds: number | null;
  nursing_beds: number | null;
  fee_month_min: number | null;
  fee_month_max: number | null;
  fee_bed_min: number | null;
  fee_bed_max: number | null;
  fee_care_min: number | null;
  fee_care_max: number | null;
  fee_meal_min: number | null;
  fee_meal_max: number | null;
  intro: string | null;
  service_detail: string | null;
  service_team: string | null;
  service_time: string | null;
  service_radius: string | null;
  service_radius_explain: string | null;
  point: string | null;
  risk_level: string | null;
  evaluation: number | null;
  eval_count: number | null;
  fee_detail_json: McaCatalogChargeItem[] | null;
  status: 'ok' | 'stale';
  /** Collector-local timestamp without a timezone; not the source's publication date. */
  updated_at: string;
  cx_beds: number | null;
  cx_nursing_beds: number | null;
  cx_fee_day_min: number | null;
  cx_fee_day_max: number | null;
  cx_fee_detail_json: McaCatalogChargeItem[] | null;
  rt_beds: number | null;
  rt_nursing_beds: number | null;
  rt_fee_day_min: number | null;
  rt_fee_day_max: number | null;
  rt_fee_detail_json: McaCatalogChargeItem[] | null;
  home_fee_time_min: number | null;
  home_fee_time_max: number | null;
  home_service_project: string | null;
  assess_fee_home: number | null;
  assess_fee_site: number | null;
}

export interface McaCatalogManifest {
  schemaVersion: 1;
  scope: 'partial_mca_csv_catalog';
  snapshotId: string;
  observedSnapshotId: string;
  sourceCsvSha256: string;
  csvExportDate: typeof MCA_CATALOG_RELEASE_SOURCE.csvExportDate;
  generatedAtUtc: string;
  csvRowCount: number;
  csvStaleCount: number;
  observedRecordCount: number;
  overlapCount: number;
  recordCount: number;
  detailCount: number;
  directory: McaCatalogDirectoryManifest;
  nationalComplete: false;
  currentStatusVerified: false;
  metadata: McaCatalogMetadata;
}

export type McaCatalogIndexRecord = McaPublicIndexRecord & (
  | { sourceKind: 'observed'; collectorStatus: null; csvUpdatedAtLocal: null }
  | { sourceKind: 'csv'; collectorStatus: 'ok' | 'stale'; csvUpdatedAtLocal: string; detailPath: string; hasDetail: true }
);

export interface McaCatalogIndex {
  schemaVersion: 1;
  snapshotId: string;
  records: McaCatalogIndexRecord[];
}

export interface McaCatalogCsvDetail {
  schemaVersion: 1;
  snapshotId: string;
  mcaId: string;
  sourceKind: 'csv';
  fields: McaCatalogCsvFields;
}
