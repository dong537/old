import type { ProvinceHistoryAssociation, ProvinceOfficialHistoryRecord } from '@/lib/province-history-types';

function associationText(association: ProvinceHistoryAssociation, sourceRow?: number, mergedAlias = false): string {
  if (mergedAlias && sourceRow !== undefined) {
    const addressStatus = association.addressMatch === 'match' ? '该来源行地址与官方资料一致。'
      : association.addressMatch === 'reference-missing' ? '该来源行地址未提供。'
        : association.addressMatch === 'official-missing' ? '官方原文地址未提供。'
          : '该来源行地址与官方资料不同。';
    return `官方资料通过合并前的线索来源行 ${sourceRow} 关联。${addressStatus}此地址比对仅适用于该来源行。`;
  }
  if (association.status === 'verified') return '信用代码与地址均一致。';
  if (association.addressMatch === 'reference-missing') return '统一社会信用代码与官方历史资料一致。本条线索地址未提供，无法完成地址比对。';
  if (association.addressMatch === 'official-missing') return '统一社会信用代码与官方历史资料一致。官方原文地址未提供，无法完成地址比对。';
  return '统一社会信用代码与官方历史资料一致。两份资料的地址不同，请核对资料时点和服务场所。';
}

export function GuangdongOfficialHistoryFacts({ record, association, sourceBedsValue, associationSourceRow, mergedAlias = false, sectionId = 'official-history' }: {
  record: ProvinceOfficialHistoryRecord;
  association?: ProvinceHistoryAssociation;
  sourceBedsValue?: number | null;
  associationSourceRow?: number;
  mergedAlias?: boolean;
  sectionId?: string;
}) {
  const facts: { label: string; value: string | number | null; unit?: string }[] = [
    { label: '官方地址', value: record.address },
    { label: '所在区县', value: record.district },
    { label: '机构性质', value: record.institutionNature },
    { label: '机构星级', value: record.starLevel },
    { label: '统一社会信用代码', value: record.creditCode },
    { label: '备案编号', value: record.filingNumber },
    { label: '官方记录床位', value: record.totalBeds, unit: ' 张' },
    { label: '护理型床位', value: record.nursingBeds, unit: ' 张' },
    { label: '原文入住人数', value: record.residentCount, unit: ' 人' },
    { label: '原文空余床位', value: record.vacantBeds, unit: ' 张' },
    { label: '建筑面积', value: record.buildingAreaSquareMeters, unit: ' ㎡' },
    { label: '医养结合', value: record.medicalCareIntegration },
    { label: '定点医保', value: record.designatedMedicalInsurance },
    { label: '原文状态', value: record.statusAsPublished },
  ];
  return <section id={sectionId} tabIndex={-1} className="border-y border-line bg-white px-5 py-7 sm:px-8 lg:px-20 lg:py-8">
    <h2 className="m-0 text-[19px] font-normal text-ink lg:text-[22px]">官方历史资料</h2>
    <p className="mb-0 mt-3 text-[14px] text-body">资料时点：{record.sourceAsOf ?? '原文未说明'}{record.sourcePublishedAt && <> · 发布日期：<time dateTime={record.sourcePublishedAt.slice(0, 10)}>{record.sourcePublishedAt}</time></>}</p>
    {association && <p className="mb-0 mt-3 text-[14px] leading-7 text-body">{associationText(association, associationSourceRow, mergedAlias)}</p>}
    <dl className="mb-0 mt-4 border-t border-hair text-[14px]">{facts.filter(item => item.value !== null).map(item => <div key={item.label} className="grid min-w-0 gap-2 border-b border-hair py-3 last:border-0 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-7"><dt className="font-medium text-body">{item.label}：</dt><dd className="m-0 min-w-0 break-words text-ink">{item.value}{item.unit}</dd></div>)}</dl>
    {sourceBedsValue !== undefined && sourceBedsValue !== null && <p className="mb-0 mt-3 text-[14px] text-body">本条线索床位：{sourceBedsValue} 张</p>}
    <p className="mb-0 mt-3 text-[13px] leading-6 text-sub">以上为对应资料时点的官方记录，床位、入住和状态请向机构核对当前情况。</p>
    <p className="mb-0 mt-3 text-[14px]">来源：<a href={record.sourceUrl} target="_blank" rel="noopener noreferrer">{record.sourceTitle} ↗</a></p>
  </section>;
}
