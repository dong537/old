export const NATIONAL_OFFICIAL_FACT_REGISTRY = {
  district: { label: '原表区域', type: 'text', unit: null },
  administrativePath: { label: '原表行政区划路径', type: 'text', unit: null },
  subdistrict: { label: '街镇', type: 'text', unit: null },
  institutionNature: { label: '性质（原表）', type: 'text', unit: null },
  facilityType: { label: '机构类型', type: 'text', unit: null },
  starLevel: { label: '原表星级', type: 'text', unit: null },
  grade: { label: '原表等级', type: 'text', unit: null },
  registrationType: { label: '登记类型', type: 'text', unit: null },
  creditCode: { label: '统一社会信用代码', type: 'text', unit: null },
  filingAuthority: { label: '备案机关', type: 'text', unit: null },
  registrationAuthority: { label: '登记机关', type: 'text', unit: null },
  establishedAt: { label: '成立/开办时间', type: 'text', unit: null },
  registeredCapital: { label: '注册资金', type: 'text', unit: '原文未注明单位' },
  buildingArea: { label: '建筑面积', type: 'text', unit: '原文未注明单位' },
  landArea: { label: '占地面积', type: 'text', unit: '原文未注明单位' },
  ordinaryBeds: { label: '普通床位', type: 'count', unit: '张' },
  nursingBeds: { label: '护理床位', type: 'count', unit: '张' },
  fullCareBeds: { label: '全托床位', type: 'count', unit: '张' },
  dayCareBeds: { label: '日托床位', type: 'count', unit: '张' },
  serviceRange: { label: '服务范围', type: 'text', unit: null },
  medicalFacilityType: { label: '内设医疗机构类型', type: 'text', unit: null },
  operationMode: { label: '运营方式', type: 'text', unit: null },
  organizer: { label: '兴办主体', type: 'text', unit: null },
  hardshipSupport: { label: '特困供养', type: 'text', unit: null },
  gradeValidity: { label: '等级有效期', type: 'text', unit: null },
  sourceUpdatedAt: { label: '原表更新时间', type: 'text', unit: null },
  statisticsAt: { label: '统计时间', type: 'text', unit: null },
  administrativeCode: { label: '原表区划代码', type: 'text', unit: null },
  bedComponentNote: { label: '床位分项说明', type: 'text', unit: null },
  sourceSerial: { label: '原表序号', type: 'text', unit: null },
  sourceEntryType: { label: '原表记录标记', type: 'text', unit: null },
} as const;

export type NationalOfficialFactKey = keyof typeof NATIONAL_OFFICIAL_FACT_REGISTRY;
export type NationalOfficialFact = {
  [Key in NationalOfficialFactKey]: {
    key: Key;
    value: (typeof NATIONAL_OFFICIAL_FACT_REGISTRY)[Key]['type'] extends 'count' ? number : string;
  }
}[NationalOfficialFactKey];

const mobile = /(?<!\d)(?:(?:\+|00)86[\s-]*)?1[3-9](?:[\s-]*\d){9}(?!\d)/;
const landline = /(?<!\d)\(?0\d{2,3}\)?[\s-]*\d{7,8}(?!\d)/;
const email = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;

export function validNationalOfficialFacts(value: unknown): value is NationalOfficialFact[] {
  if (!Array.isArray(value) || value.length > Object.keys(NATIONAL_OFFICIAL_FACT_REGISTRY).length) return false;
  const keys = new Set<string>();
  return value.every(fact => {
    if (!fact || typeof fact !== 'object' || Array.isArray(fact) ||
      Object.keys(fact).length !== 2 || !Object.hasOwn(fact, 'key') || !Object.hasOwn(fact, 'value') ||
      typeof fact.key !== 'string' || !Object.hasOwn(NATIONAL_OFFICIAL_FACT_REGISTRY, fact.key) ||
      keys.has(fact.key)) return false;
    keys.add(fact.key);
    const definition = NATIONAL_OFFICIAL_FACT_REGISTRY[fact.key as NationalOfficialFactKey];
    if (definition.type === 'count') {
      return Number.isSafeInteger(fact.value) && fact.value >= 0 && !mobile.test(String(fact.value));
    }
    if (typeof fact.value !== 'string' || !fact.value.trim()) return false;
    if (fact.key === 'creditCode') return /^[A-Z0-9]{18}$/.test(fact.value);
    const normalized = fact.value.normalize('NFKC');
    return !email.test(normalized) && !mobile.test(normalized) && !landline.test(normalized);
  });
}

export function formatNationalOfficialFacts(facts: readonly NationalOfficialFact[]): {
  key: NationalOfficialFactKey; label: string; value: string;
}[] {
  return facts.map(fact => {
    const definition = NATIONAL_OFFICIAL_FACT_REGISTRY[fact.key];
    let value = String(fact.value);
    if (definition.type === 'count') value += ' 张';
    if (definition.unit === '原文未注明单位') {
      const explicitUnit = fact.key === 'registeredCapital'
        ? /元|人民币|美元|港币|欧元/.test(value)
        : /平方米|平方千米|平方公里|公顷|亩|[㎡㏊]|(?:k?m)[²2]/i.test(value);
      if (!explicitUnit && !value.includes('原文未注明单位')) value += '（原文未注明单位）';
    }
    return { key: fact.key, label: definition.label, value };
  });
}
