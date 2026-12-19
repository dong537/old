export const industryChainPath = '/industry-chain/';

export const industryChainKinds = {
  institution: '养老机构',
  service: '养老服务',
  supplier: '机构与供应商',
  product: '养老产品',
  procurement: '采购公告',
  publication: '政策与资料',
} as const;

export type IndustryChainKind = keyof typeof industryChainKinds;

const sourceStatusLabels = {
  'directory-listed': '来源名录列示',
  preliminary: '初评公示',
  'final-rating': '评定结果',
  designated: '正式公布名单',
  'proposed-designation': '拟认定公示',
  demonstration: '示范名单',
  'exhibition-listed': '展会名录列示',
  tender: '采购公告',
  award: '采购结果',
  'policy-notice': '政策通知',
  'statistical-report': '统计资料',
} as const;

export function industryChainStatusLabel(status: string): string | null {
  return Object.hasOwn(sourceStatusLabels, status) ? sourceStatusLabels[status as keyof typeof sourceStatusLabels] : null;
}

export const industryChainIdPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/;

export function industryChainRecordHref(id: string): string {
  if (!industryChainIdPattern.test(id)) throw new Error('养老产业链记录标识无效。');
  return industryChainPath + id + '/';
}

export interface IndustryChainSource {
  sourceId: string;
  name: string;
  url: string;
  observedAt: string;
}

const recordFactLabels = {
  organization: '公告或资料所列单位',
  projectNumber: '项目编号',
  rating: '来源所列等级',
  serviceType: '服务类型',
  endDate: '来源所列截止日期',
  address: '来源所列地址',
  amount: '来源所列金额',
  capacity: '来源所列床位或规模',
  nursingBeds: '来源所列护理型床位',
  serviceHours: '服务开放时间',
  serviceAvailability: '来源所列开放状态',
  booth: '展位号',
  summary: '统计摘要',
} as const;

export type IndustryChainRecord = {
  id: string;
  kind: IndustryChainKind;
  name: string;
  region: string | null;
  status: string;
  publishedAt: string | null;
  sources: IndustryChainSource[];
  itemIds: number[];
} & Partial<Record<keyof typeof recordFactLabels, string>>;

export type IndustryChainSummary = Pick<IndustryChainRecord, 'id' | 'kind' | 'name' | 'region' | 'status' | 'publishedAt'
  | 'organization' | 'projectNumber' | 'serviceType'> & { sourceNames: string[] };

export function industryChainFacts(record: IndustryChainRecord): Array<{ label: string; value: string }> {
  const keys = Object.keys(recordFactLabels) as Array<keyof typeof recordFactLabels>;
  return keys.flatMap(key => {
    const value = record[key];
    return value ? [{ label: recordFactLabels[key], value }] : [];
  });
}

export function summarizeIndustryChainRecord(record: IndustryChainRecord): IndustryChainSummary {
  const { id, kind, name, region, status, publishedAt, organization, projectNumber, serviceType, sources } = record;
  return { id, kind, name, region, status, publishedAt, organization, projectNumber, serviceType,
    sourceNames: [...new Set(sources.map(source => source.name))] };
}

export function filterIndustryChainRecords(records: readonly IndustryChainSummary[], kind: IndustryChainKind | '', query: string) {
  const terms = query.normalize('NFKC').toLocaleLowerCase('zh-CN').trim().split(/\s+/u).filter(Boolean);
  return records.filter(record => {
    if (kind && record.kind !== kind) return false;
    if (!terms.length) return true;
    const searchable = [record.name, record.region, record.organization, record.projectNumber, record.serviceType, ...record.sourceNames]
      .filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase('zh-CN');
    return terms.every(term => searchable.includes(term));
  });
}

export const industryChainFactKeys = Object.keys(recordFactLabels) as Array<keyof typeof recordFactLabels>;
