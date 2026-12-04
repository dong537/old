import type { VerifiedSubjectIndexRecord, VerifiedSubjectRecord, VerifiedSubjectTrust } from './verified-subject-types';
import { MATCH_LEVEL_LABELS, TRUST_LABELS } from './verified-subject-types';

export type VerifiedSubjectFactState = 'recorded' | 'missing';

/** A source that does not state a field is not evidence that the field is empty.
 *  `text` is display-ready; `state` keeps the page from printing 0 or “无” instead. */
export interface VerifiedSubjectFact {
  key: string;
  label: string;
  text: string | null;
  state: VerifiedSubjectFactState;
}

export interface VerifiedSubjectCardDto {
  id: string;
  name: string;
  regionPath: string;
  creditCode: string;
  trust: VerifiedSubjectTrust;
  trustLabel: string;
  hasProfile: boolean;
  subjectName: string | null;
}

export interface VerifiedSubjectDetailDto {
  card: VerifiedSubjectCardDto;
  /** Commercial-registry fields. Empty for the code-only tier by construction. */
  profile: VerifiedSubjectFact[];
  /** Facility-side facts carried by the master table. */
  facility: VerifiedSubjectFact[];
  /** Why the code was adopted, kept verbatim so the gate stays auditable. */
  matching: VerifiedSubjectFact[];
  /** Short, page-ready caveats. */
  notes: string[];
}

const MISSING = '来源未提供';

function fact(key: string, label: string, text: string | null): VerifiedSubjectFact {
  const trimmed = typeof text === 'string' ? text.trim() : '';
  return trimmed
    ? { key, label, text: trimmed, state: 'recorded' }
    : { key, label, text: null, state: 'missing' };
}

function numberText(value: number | null, unit: string, integer: boolean): string | null {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null;
  const printed = integer
    ? Math.round(value).toLocaleString('zh-CN')
    : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
  return printed + ' ' + unit;
}

export function verifiedSubjectRegionPath(record: Pick<VerifiedSubjectRecord, 'province' | 'city' | 'district'>): string {
  const parts = [record.province, record.city, record.district ?? ''].filter(part => part.trim().length > 0);
  return parts.join(' · ');
}

export function verifiedSubjectTrustLabel(trust: VerifiedSubjectTrust): string {
  return TRUST_LABELS[trust];
}

export function verifiedSubjectMatchLabel(level: string | null): string | null {
  if (!level) return null;
  return MATCH_LEVEL_LABELS[level] ?? level;
}

/** Registration status as published; the tag text never invents a state. */
export function verifiedRegistrationText(status: string | null): string {
  const trimmed = typeof status === 'string' ? status.trim() : '';
  return trimmed || '登记状态未提供';
}

/** 注销 / 吊销 / 迁出 are not ordinary states and must be shown before the profile. */
export function isRegistrationCaution(status: string | null): boolean {
  const trimmed = typeof status === 'string' ? status.trim() : '';
  if (!trimmed) return false;
  return !['存续', '在业', '正常'].includes(trimmed);
}

export function toVerifiedSubjectCard(
  record: VerifiedSubjectIndexRecord | VerifiedSubjectRecord,
): VerifiedSubjectCardDto {
  const subjectName = 'subjectName' in record ? record.subjectName : null;
  return {
    id: record.id,
    name: record.name,
    regionPath: verifiedSubjectRegionPath({
      province: 'province' in record ? record.province : '',
      city: 'city' in record ? record.city : '',
      district: record.district,
    }),
    creditCode: record.creditCode,
    trust: record.trust,
    trustLabel: TRUST_LABELS[record.trust],
    hasProfile: record.trust === 'verified',
    subjectName,
  };
}

export function toVerifiedSubjectDetail(record: VerifiedSubjectRecord): VerifiedSubjectDetailDto {
  const card = toVerifiedSubjectCard(record);
  const profile: VerifiedSubjectFact[] = [
    fact('subjectName', '工商登记主体', record.subjectName),
    fact('subjectType', '主体类型', record.subjectType),
    fact('registrationStatus', '登记状态', record.registrationStatus),
    fact('legalRepresentative', '法定代表人', record.legalRepresentative),
    fact('registeredCapitalWan', '注册资本', numberText(record.registeredCapitalWan, '万元', false)),
    fact('establishedAt', '成立日期', record.establishedAt),
    fact('registeredAddress', '注册地址', record.registeredAddress),
    fact('insuredPersons', '参保人数', numberText(record.insuredPersons, '人', true)),
  ];
  const facility: VerifiedSubjectFact[] = [
    fact('regionPath', '所在地', card.regionPath || null),
    fact('bedsTotal', '床位', numberText(record.bedsTotal, '张', true)),
    fact('facilityAddress', '机构地址', record.facilityAddress),
  ];
  const matching: VerifiedSubjectFact[] = [
    fact('creditCode', '统一社会信用代码', record.creditCode),
    fact('matchLevel', '映射等级', verifiedSubjectMatchLabel(record.matchLevel)),
    fact('matchBasis', '判定依据', record.matchBasis),
    fact('geoConsistency', '地理一致性', record.geoConsistency),
  ];
  const notes: string[] = [
    card.hasProfile
      ? '工商档案字段来自登记信息导出，仅说明登记时的状态，不代表机构当前在营或在营质量。'
      : '该机构只核验到统一社会信用代码，未取得工商档案字段；页面不据此推断法定代表人或注册资本。',
    '代码双源印证表示两个独立来源给出同一 18 位代码，不表示该机构当前在营或已通过民政备案。',
  ];
  if (isRegistrationCaution(record.registrationStatus)) {
    notes.unshift('登记状态为“' + (record.registrationStatus ?? '').trim()
      + '”，该主体可能已不再以原名称经营；请以最新登记信息为准。');
  }
  return { card, profile, facility, matching, notes };
}

/** Text for a fact, or the shared placeholder when the source is silent. */
export function factText(item: VerifiedSubjectFact): string {
  return item.state === 'recorded' && item.text ? item.text : MISSING;
}
