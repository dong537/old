import { SectionTitle } from '@/components/DirectoryUi';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { PublicInstitutionBottomNav, PublicInstitutionDetailSections, PublicInstitutionHero, PublicInstitutionSummary } from '@/components/PublicInstitutionDetailSections';
import { mapOfficialInstitutionDetail } from '@/lib/institution-detail-dto';
import { safeOfficialReturnPath } from '@/lib/national-official-search';
import type { NationalOfficialDetailRecord, NationalOfficialManifest } from '@/lib/national-official-types';
import { officialNameCaution } from '@/lib/national-official-presentation';
import { sitePath } from '@/lib/site-path';
import { correctionFormHref } from '@/lib/correction-channel';
import { NationalOfficialFacts } from '@/components/NationalOfficialFacts';
import type { ReactNode } from 'react';

export function NationalOfficialDetailContent({ manifest, record, from, cityName, detailPath = sitePath('/quanguo/laiyuan/'), returnLink }: { manifest: NationalOfficialManifest; record: NationalOfficialDetailRecord; from: string | null; cityName?: string; detailPath?: string; returnLink?: ReactNode }) {
  const source = manifest.sources.find(item => item.id === record.sourceId);
  const listHref = safeOfficialReturnPath(from);
  if (!source) return <div className="notice" role="alert">记录与来源清单不一致。<a href={sitePath(listHref)} className="underlink ml-2">返回来源目录</a></div>;
  const dto = mapOfficialInstitutionDetail(record, source);
  const sourceDate = '资料时点：' + (source.asOf ?? '原文未说明') + '；发布日期：' + (source.publishedAt ?? '原文未说明');
  const toc = [
    { id: 'overview', label: '概况' },
    { id: 'fields', label: '基本信息' },
    { id: 'services', label: '服务信息' },
    { id: 'care', label: '机构养老' },
    { id: 'reviews', label: '用户评价' },
    { id: 'sources', label: '来源' },
    { id: 'checklist', label: '核对建议' },
  ];
  const verification = <div className="rounded-lg border border-brand-line bg-brand-tint p-5 text-[14px]">
    <h2 className="m-0 text-base font-semibold">核对这条官方记录</h2>
    <p className="mb-0 mt-3 text-body">这份资料不能作为当前联络方式或空床依据。了解服务前，请先对照原文的范围与资料日期。</p>
    <div className="mt-4 flex flex-col gap-2 border-t border-brand-line pt-3 font-semibold">
      <a href={source.url} target="_blank" rel="noopener noreferrer">打开官方原文核对 ↗</a>
      <a href="#sources">查看来源与时间 →</a>
    </div>
  </div>;
  return <div className="institution-detail-page">
    <nav id="top" tabIndex={-1} aria-label="面包屑" className="flex flex-wrap items-center gap-x-2 bg-brand px-5 py-3 text-[13px] text-white sm:px-8 lg:px-20"><a href={sitePath('/quanguo/laiyuan/')} className="text-white underline-offset-4 hover:text-white hover:underline">全国官方来源记录</a><span aria-hidden="true">›</span><span>{source.province} · {cityName ?? source.city ?? '全省'}</span><span aria-hidden="true">›</span><span>机构来源详情</span></nav>
    <div className="flex min-w-0 flex-col gap-5">
        <PublicInstitutionHero dto={dto} sourceLabel="官方公开来源 · 历史快照" sourceTitle={source.title + ' · 发布于 ' + (source.publishedAt ?? '原文未说明')} sourceDate={source.asOf} sourceHref={source.url} sourceLinkLabel="打开官方原文核对" returnHref={listHref} returnLink={returnLink} returnLabel={'返回来源目录' + (listHref !== '/quanguo/laiyuan/' ? '（保留筛选）' : '')}>
          {officialNameCaution(record) && <p className="mb-0 mt-3 text-[13px] text-caution">{officialNameCaution(record)}</p>}
          <p className="mb-0 mt-3 max-w-[850px] text-[13px] leading-6 text-body">这是官方公开材料中的一条来源记录，不证明当前在营、实际服务或空床；尚未确认与登记主体的运营关系。</p>
        </PublicInstitutionHero>
        <PublicInstitutionSummary dto={dto} />
        <PublicInstitutionBottomNav name={record.name} items={toc} />
        <PublicInstitutionDetailSections dto={dto} extraBasic={<NationalOfficialFacts facts={record.facts} />} />
        <div>{verification}</div>
        <section id="sources" tabIndex={-1} className="section"><SectionTitle title="资料来源" /><InstitutionCitationPanel citation={{ name: record.name, sourceName: source.title, sourceDate, detailPath }} /><dl className="m-0 grid gap-4 text-[14px] sm:grid-cols-2"><div><dt className="text-sub">真实资料来源</dt><dd className="m-0">{source.title}</dd></div><div><dt className="text-sub">资料时点</dt><dd className="m-0">{source.asOf ?? '原文未说明'}</dd></div><div><dt className="text-sub">发布日期</dt><dd className="m-0">{source.publishedAt ? <time dateTime={source.publishedAt}>{source.publishedAt}</time> : '原文未说明'}</dd></div></dl><p className="mb-0 mt-4"><a href={source.url} target="_blank" rel="noopener noreferrer">打开原始来源 ↗</a></p><p className="mb-0 mt-3 text-sm">发现资料有误？<a href={correctionFormHref({ institutionName: record.name, recordId: record.id, pageUrl: detailPath })} className="underlink">填写资料纠错表单 →</a></p><p className="mb-0 mt-3 text-sm text-sub">资料覆盖范围：{source.scope}。请结合资料日期判断时效性，并以原始来源为准。</p><a href={sitePath('/rules/#sources')} className="mt-3 inline-flex min-h-11 items-center text-sm">查看本站来源与核验方法 →</a></section>
        <section id="checklist" tabIndex={-1} className="section"><SectionTitle title="联系与探访前，建议核对" /><ul className="m-0 list-disc space-y-2 pl-5 text-body"><li>服务场所当前是否在营、是否接收所需照护需求及有无合适床位。</li><li>实际签约主体、服务内容、各项费用与退费条款是否与书面文件一致。</li></ul><p className="mb-0 mt-3 text-[13px] text-sub">各来源覆盖范围、资料时间和设施类型不同，资料中也可能包括敬老院、社区照料设施或医院。记录数量不能当作全国养老机构总数，也不能凭同名认定登记主体。</p></section>
    </div>
  </div>;
}
