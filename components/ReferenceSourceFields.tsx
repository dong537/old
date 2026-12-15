import { referenceRecordAddress } from '@/lib/institution-reference-search';
import { REFERENCE_SOURCE_FIELD_NAMES, type ReferenceDetailRecord } from '@/lib/institution-reference-types';

export function ReferenceSourceFields({ records }: { records: readonly ReferenceDetailRecord[] }) {
  const fields = REFERENCE_SOURCE_FIELD_NAMES.flatMap(label => {
    const observations = new Map<string, number[]>();
    const addObservation = (raw: string | number | null | undefined, sourceRow: number) => {
      if (raw === null || raw === undefined || typeof raw === 'string' &&
        (!raw.trim() || /^(?:\[\]|\{\}|null|undefined)$/i.test(raw.trim()))) return;
      const value = String(raw).trim();
      const rows = observations.get(value) ?? [];
      rows.push(sourceRow);
      observations.set(value, rows);
    };
    for (const record of records) {
      const raw = label === '地址' ? referenceRecordAddress(record)
        : label === '床位数' ? record.sourceFields[label] ?? record.beds
          : label === '统一社会信用代码'
            ? record.sourceFields[label] ?? (record.codeStatus === 'valid' ? record.creditCode : null)
            : record.sourceFields[label];
      addObservation(raw, record.sourceRow);
      for (const merged of record.mergedFrom ?? []) {
        if (label === '地址' && Object.hasOwn(merged, 'address')) {
          addObservation(referenceRecordAddress({ name: record.name, address: merged.address ?? null }), merged.sourceRow);
        } else if (label === '床位数' && Object.hasOwn(merged, 'beds')) {
          addObservation(merged.beds, merged.sourceRow);
        } else if (label === '统一社会信用代码' && Object.hasOwn(merged, 'creditCode')) {
          addObservation(merged.creditCode, merged.sourceRow);
        }
      }
    }
    return observations.size ? [{ label, observations: [...observations] }] : [];
  });
  if (fields.length === 0) return null;
  return <details className="mt-4 border-t border-hair pt-4 text-[14px]">
    <summary className="cursor-pointer font-medium">来源表有值字段与对应行</summary>
    <dl className="mb-0 mt-3">
      {fields.map(({ label, observations }) => <div key={label} className="grid min-w-0 gap-2 border-b border-hair py-3 last:border-0 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-6">
        <dt className="font-medium text-body">{label}</dt>
        <dd className="m-0 min-w-0 break-words leading-7">
          {observations.map(([value, rows]) => <div key={value}>
            <span className="whitespace-pre-wrap">{value}</span>
            <span className="ml-2 text-[13px] text-sub">（来源行 {rows.join('、')}）</span>
          </div>)}
        </dd>
      </div>)}
    </dl>
  </details>;
}
