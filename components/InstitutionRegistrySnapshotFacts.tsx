import type { ReferenceRegistrySnapshot } from '@/lib/institution-reference-registry';
import { institutionRegistryCandidateHref } from '@/lib/institution-registry-links';
import type { QccDetailRecord } from '@/lib/qcc-types';
import { containsQccContact, QccSourceFields, qccTrustedAddress } from '@/components/QccSourceFields';

const fields = [
  ['name', '企业名称'],
  ['city', '所属城市'],
  ['district', '所属区县'],
  ['creditCode', '统一社会信用代码'],
  ['legalRepresentative', '法定代表人'],
  ['registeredCapital', '注册资本'],
  ['registrationStatus', '登记状态'],
  ['subjectType', '企业(机构)类型'],
  ['establishedAt', '成立日期'],
  ['businessTerm', '营业期限'],
  ['businessScope', '经营范围'],
  ['address', '注册地址'],
  ['mailingAddress', '通信地址'],
  ['organizationCode', '组织机构代码'],
  ['registrationNo', '注册号'],
  ['taxId', '纳税人识别号'],
  ['insuredPersons', '参保人数'],
  ['insuredYear', '参保人数所属年报'],
  ['nationalIndustry', '国标行业'],
  ['companySize', '企业规模'],
  ['formerName', '曾用名'],
  ['englishName', '英文名'],
] as const satisfies readonly (readonly [keyof QccDetailRecord, string])[];

const sourceFieldByDetailKey: Partial<Record<keyof QccDetailRecord, string>> = {
  name: '企业名称', city: '所属城市', district: '所属区县', creditCode: '统一社会信用代码',
  legalRepresentative: '法定代表人', registeredCapital: '注册资本', registrationStatus: '登记状态',
  subjectType: '企业(机构)类型', establishedAt: '成立日期', businessTerm: '营业期限',
  businessScope: '经营范围', address: '注册地址', mailingAddress: '通信地址',
  organizationCode: '组织机构代码', registrationNo: '注册号', taxId: '纳税人识别号',
  insuredPersons: '参保人数', insuredYear: '参保人数所属年报', nationalIndustry: '国标行业大类',
  companySize: '企业规模', formerName: '曾用名', englishName: '英文名',
};

const contactMaskableDetailFields = new Set<keyof QccDetailRecord>([
  'legalRepresentative', 'businessScope', 'formerName', 'englishName',
]);

function displayValue(record: QccDetailRecord, key: keyof QccDetailRecord, label: string, value: unknown): string | null {
  const text = typeof value === 'string' ? value.trim()
    : typeof value === 'number' && Number.isFinite(value) ? String(value) : null;
  if (text === null || text === '' || text === '-' || /已遮蔽|已脱敏|\[redacted\]/iu.test(text)) return null;
  if (label === '注册地址' || label === '通信地址') return qccTrustedAddress(record, text);
  return contactMaskableDetailFields.has(key) && containsQccContact(text) ? '[已遮蔽]' : text;
}

function registryFacts(record: QccDetailRecord) {
  const normalized = fields.flatMap(([key, label]) => {
    const value = displayValue(record, key, label, record[key]);
    if (value === null) return [];
    const sourceField = sourceFieldByDetailKey[key];
    const sourceValue = sourceField ? record.sourceFields[sourceField] : null;
    const sourceText = typeof sourceValue === 'string' || typeof sourceValue === 'number'
      ? String(sourceValue).trim() : null;
    const isMasked = sourceText !== null && /已遮蔽|已脱敏|\[redacted\]/iu.test(sourceText);
    const hasConflict = sourceText !== null && sourceText !== '' && sourceText !== '-' &&
      !isMasked && sourceText !== value;
    return [{ key, label: hasConflict ? label + '（整理字段）' : label, value }];
  });
  return normalized;
}

export function InstitutionRegistrySnapshotFacts({ items }: { items: readonly ReferenceRegistrySnapshot[] }) {
  if (items.length === 0) return null;
  return <section id="registry-snapshots" aria-labelledby="registry-snapshots-title" className="border-t border-line py-7">
    <h2 id="registry-snapshots-title" className="m-0 border-l-[3px] border-brand pl-3 text-[19px] font-semibold text-ink lg:text-[22px]">关联工商登记信息</h2>
    {items.map(item => <div key={item.target.kind + ':' + item.target.id} className="mt-5 min-w-0">
      <h3 className="m-0 text-[16px] font-semibold">{item.record.name}</h3>
      <p className="mb-0 mt-2 break-words text-[13px] leading-6 text-body">来源：工商登记快照，与上方线索为同一统一社会信用代码关联，非官方备案证明。</p>
      <p className="mb-0 mt-1 text-[13px] leading-6 text-sub">对应来源行 {item.sourceRows.join('、')}。登记快照导出日期 {item.exportedAt}。</p>
      <dl className="mb-0 mt-3">
        <div className="grid min-w-0 gap-2 border-b border-hair py-3 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-6">
          <dt className="text-[14px] font-medium text-body">省级地区</dt>
          <dd className="m-0 min-w-0 break-words text-[14px] leading-7 text-ink">{item.target.province}</dd>
        </div>
        {registryFacts(item.record).map(({ key, label, value }) =>
          <div key={key} className="grid min-w-0 gap-2 border-b border-hair py-3 last:border-0 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-6">
            <dt className="text-[14px] font-medium text-body">{label}</dt>
            <dd className="m-0 min-w-0 whitespace-pre-wrap break-words text-[14px] leading-7 text-ink">{value}</dd>
          </div>)}
      </dl>
      <QccSourceFields record={item.record} />
      <details className="mt-4 border-t border-hair pt-4 text-[13px] leading-6 text-sub">
        <summary className="cursor-pointer font-medium text-body">登记快照核验资料</summary>
        <dl className="mb-0 mt-2 space-y-2 break-words">
          <div><dt className="font-medium">快照ID</dt><dd className="m-0">{' '}{item.snapshotId}</dd></div>
          <div><dt className="font-medium">工商记录 ID</dt><dd className="m-0">{item.record.id}</dd></div>
          <div><dt className="font-medium">企查查原始行号</dt><dd className="m-0">{item.record.rowNumber}</dd></div>
          <div><dt className="font-medium">代码校验状态</dt><dd className="m-0">{item.record.codeValidity}</dd></div>
          {item.sourceFile && <div><dt className="font-medium">企查查来源文件</dt><dd className="m-0">{item.sourceFile.filename}（来源文件 ID {item.sourceFile.id}）</dd></div>}
        </dl>
      </details>
      <a href={institutionRegistryCandidateHref(item.target)} className="underlink mt-4 inline-block text-[14px]">查看登记快照详情</a>
    </div>)}
  </section>;
}
