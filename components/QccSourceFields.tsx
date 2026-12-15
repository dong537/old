import type { QccDetailRecord } from '@/lib/qcc-types';
import { referenceRecordAddress } from '@/lib/institution-reference-search';

const contactFields = new Set(['有效手机号', '更多电话', '邮箱']);
const nonContactNumericFields = new Set([
  '统一社会信用代码', '纳税人识别号', '注册号', '组织机构代码', '注册资本',
  '参保人数', '参保人数所属年报', '注册地址邮编', '通信地址邮编', '企业规模',
]);
const normalizedFields: Partial<Record<string, keyof QccDetailRecord>> = {
  '企业名称': 'name', '登记状态': 'registrationStatus', '法定代表人': 'legalRepresentative',
  '注册资本': 'registeredCapital', '成立日期': 'establishedAt', '统一社会信用代码': 'creditCode',
  '注册地址': 'address', '所属城市': 'city', '所属区县': 'district',
  '企业(机构)类型': 'subjectType', '纳税人识别号': 'taxId', '注册号': 'registrationNo',
  '组织机构代码': 'organizationCode', '参保人数': 'insuredPersons',
  '参保人数所属年报': 'insuredYear', '营业期限': 'businessTerm',
  '国标行业大类': 'nationalIndustry', '企业规模': 'companySize', '曾用名': 'formerName',
  '英文名': 'englishName', '通信地址': 'mailingAddress', '经营范围': 'businessScope',
};
const phonePattern = /(?<!\d)(?:(?:\+86|0086)[\s-]*)?1[3-9](?:[\s-]*\d){9}(?!\d)|(?<!\d)\(?0\d{2,3}\)?[\s-]*\d{7,8}(?!\d)/u;
const hotlinePattern = /(?<!\d)(?:400|800)[\s-]*\d{3}[\s-]*\d{4}(?!\d)/u;
const emailPattern = /[\w.%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/iu;
const wechatPattern = /(?:微信(?:号|联系)?|wechat)\s*[:：]?\s*[a-z][a-z\d_-]{5,}/iu;
const qqPattern = /(?:腾讯\s*)?qq(?:号)?\s*[:：]?\s*\d{5,12}/iu;
const identityNumberPattern = /^\d{17}[0-9X]$/iu;
const coordinatesPattern = /^\(?\s*-?\d{1,3}\.\d+\s*[,，]\s*-?\d{1,2}\.\d+\s*\)?$/u;
const standaloneHouseNumberPattern = /^\d{1,6}号$/u;

export function containsQccContact(value: string): boolean {
  const normalized = value.normalize('NFKC');
  return phonePattern.test(normalized) || hotlinePattern.test(normalized) || emailPattern.test(normalized) ||
    wechatPattern.test(normalized) || qqPattern.test(normalized);
}

function isClearlyInvalidAddress(value: string): boolean {
  const normalized = value.normalize('NFKC').replace(/\s+/gu, '');
  return identityNumberPattern.test(normalized) || coordinatesPattern.test(normalized) ||
    standaloneHouseNumberPattern.test(normalized) || normalized === '街上组';
}

export function qccTrustedAddress(record: Pick<QccDetailRecord, 'name'>, value: string): string | null {
  if (containsQccContact(value.normalize('NFKC'))) return null;
  const address = referenceRecordAddress({ name: record.name, address: value });
  return address && !isClearlyInvalidAddress(address) ? address : null;
}

export function qccAddressValue(record: Pick<QccDetailRecord, 'name'>, value: string | null): string | null {
  if (value === null || value.trim() === '' || value.trim() === '-' || /已遮蔽|已脱敏|\[redacted\]/iu.test(value)) return null;
  if (containsQccContact(value)) return '地址存疑（源表含联系方式）';
  return qccTrustedAddress(record, value) ?? '地址存疑（源表不完整或错位）';
}

function sourceValue(record: QccDetailRecord, label: string, raw: string | number | null): { label: string; value: string } | null {
  if (raw === null || typeof raw === 'string' && raw.trim() === '') return null;
  const value = String(raw).trim();
  if (value === '-') return { label, value: '-（源表占位值）' };
  if (contactFields.has(label) || (!nonContactNumericFields.has(label) && containsQccContact(value))) {
    const maskedAddress = label === '注册地址' || label === '通信地址';
    return { label: maskedAddress ? label + '（来源已遮蔽）' : label, value: '[已遮蔽]' };
  }
  if (label === '注册地址' || label === '通信地址') {
    if (/已遮蔽|已脱敏|\[redacted\]/iu.test(value)) return { label: label + '（来源已遮蔽）', value: '[已遮蔽]' };
    const address = qccTrustedAddress(record, value);
    return address
      ? { label, value: address }
      : { label: label + '（企查查原始值，未作为地址采信）', value: '地址存疑（源表不完整或错位）' };
  }
  return { label, value };
}

export function QccSourceFields({ record }: { record: QccDetailRecord }) {
  const fields = Object.entries(record.sourceFields).flatMap(([label, raw]) => {
    const source = sourceValue(record, label, raw);
    if (!source) return [];
    if (source.label !== label) return [source];
    const normalizedKey = normalizedFields[label];
    const normalizedValue = normalizedKey ? record[normalizedKey] : null;
    const normalizedText = normalizedKey && normalizedValue !== null && normalizedValue !== '' && normalizedValue !== '-'
      ? String(normalizedValue).trim() : null;
    const isRedacted = /已遮蔽|已脱敏|\[redacted\]/iu.test(source.value);
    if (normalizedText === source.value && !isRedacted && source.label === label) {
      return [{ label: source.label + '（原始字段，与整理字段一致）', value: source.value }];
    }
    const hasConflict = normalizedText !== null && normalizedText !== source.value && !isRedacted;
    return [{ ...source, label: hasConflict ? source.label + '（原始字段）' : source.label }];
  });
  if (fields.length === 0) return null;
  return <div className="mt-4 border-t border-hair pt-4 text-[14px]">
    <h3 className="m-0 font-semibold">企查查原始导出字段（{fields.length} 项）</h3>
    <p className="mb-0 mt-2 text-[13px] text-sub">来源中有值的原始列在此展示；空值不展示。联系方式按公开规则遮蔽。</p>
    <dl className="mb-0 mt-2">
      {fields.map(({ label, value }) => <div key={label} className="grid min-w-0 gap-2 border-b border-hair py-3 last:border-0 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-6">
        <dt className="font-medium text-body">{label}</dt>
        <dd className="m-0 min-w-0 whitespace-pre-wrap break-words leading-7">{value}</dd>
      </div>)}
    </dl>
  </div>;
}
