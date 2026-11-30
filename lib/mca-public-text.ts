import type { McaCatalogCsvFields } from './mca-catalog-types';

const identityMask = '[证件号码已隐藏]';
const checksumWeights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2] as const;
const checksumDigits = '10X98765432';
const identityPattern = /(?<![A-Za-z0-9_])([1-8]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[0-9Xx])(?![A-Za-z0-9_])/g;
const labelledIdentityPattern = /(公民身份(?:证)?号码|居民身份证(?:号码|号)?|身份证(?:号码|号)?)([\s:：=＝]*)(\d{17}[\dXx]|\d{15})(?![A-Za-z0-9_])/g;

function validIdentity(value: string): boolean {
  const year = Number(value.slice(6, 10));
  const month = Number(value.slice(10, 12));
  const day = Number(value.slice(12, 14));
  const date = new Date(Date.UTC(year, month - 1, day));
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return false;
  const checksum = checksumWeights.reduce((sum, weight, index) => sum + Number(value[index]) * weight, 0);
  return checksumDigits[checksum % 11] === value[17].toUpperCase();
}

/** 仅隐藏可识别的个人证件值；保留公开来源的其余文字和普通联系电话。 */
export function redactMcaPublicText(value: string): string {
  return value.replace(labelledIdentityPattern, (_match, label: string, separator: string) =>
    label + separator + identityMask).replace(identityPattern, candidate =>
    validIdentity(candidate) ? identityMask : candidate);
}

function nullableText(value: string | null): string | null {
  return value === null ? null : redactMcaPublicText(value);
}

/** 在已解析的公开 DTO 上处理文本；原始 CSV、平台 ID、地区代码与数值均不改写。 */
export function redactMcaPublicPersonalIdentifiers(fields: McaCatalogCsvFields): McaCatalogCsvFields {
  const result = { ...fields };
  for (const key of ['name', 'org_type', 'area'] as const) result[key] = redactMcaPublicText(fields[key]);
  for (const key of ['address', 'contact', 'phone', 'intro', 'service_detail', 'service_team',
    'service_time', 'service_radius', 'service_radius_explain', 'point', 'risk_level', 'home_service_project'] as const) {
    result[key] = nullableText(fields[key]);
  }
  for (const key of ['tags', 'services'] as const) {
    result[key] = fields[key]?.map(redactMcaPublicText) ?? null;
  }
  for (const key of ['fee_detail_json', 'cx_fee_detail_json', 'rt_fee_detail_json'] as const) {
    result[key] = fields[key]?.map(item => ({ serviceType: nullableText(item.serviceType),
      project: nullableText(item.project), priceRangeText: nullableText(item.priceRangeText) })) ?? null;
  }
  return result;
}
