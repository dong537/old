import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { Suspense } from 'react';
import { QccCandidateLinks } from '@/components/QccCandidateLinks';
import { GuangdongOfficialHistoryFacts } from '@/components/GuangdongOfficialHistoryFacts';
import { ProvinceCoverageNote } from '@/components/ProvinceCoverageNote';
import { ProvinceReturnToList } from '@/components/ProvinceReturnToList';
import { ProvinceSourceLink } from '@/components/ProvinceSourceLink';
import { SectionTitle } from '@/components/DirectoryUi';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { PublicInstitutionBottomNav, PublicInstitutionDetailSections, PublicInstitutionHero, PublicInstitutionSummary } from '@/components/PublicInstitutionDetailSections';
import { mapProvinceSourceDetail } from '@/lib/institution-detail-dto';
import { provinceCatalog, provinceOfficialHistory } from '@/lib/province-public';
import { sitePath } from '@/lib/site-path';
import { correctionFormHref } from '@/lib/correction-channel';
import { portalMetadata } from '@/lib/portal-seo';

export const dynamicParams = false;
export function generateStaticParams() { return provinceCatalog.records.map(record => ({ id: record.id })); }

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const record = provinceCatalog.records.find(item => item.id === id);
  const history = provinceOfficialHistory.records.find(item => item.recordId === id);
  if (!record) return { title: '未找到来源记录', robots: { index: false, follow: false } };
  return portalMetadata({
    path: '/guangdong/jigou/' + encodeURIComponent(id) + '/',
    title: record.name + ' · 全国官方来源记录',
    description: record.city + (history ? '官方历史资料，展示原文记载的机构信息、资料时点和官方来源。' : '公开来源中的名称条目，展示来源日期和官方链接。') + '请结合资料时点核对当前情况。',
  });
}

export default async function ProvinceRecordPage({ params }: Props) {
  const { id } = await params;
  const record = provinceCatalog.records.find(item => item.id === id);
  if (!record) notFound();
  const history = provinceOfficialHistory.records.find(item => item.recordId === record.id);
  const dto = mapProvinceSourceDetail(record, history);
  const nameKey = record.name.replace(/\s+/gu, '');
  const sameName = provinceCatalog.records.filter(item => item.city === record.city && item.name.replace(/\s+/gu, '') === nameKey);
  const sourceAsOf = history?.sourceAsOf ?? record.sourceAsOf;
  const sourceDate = sourceAsOf ?? record.sourcePublishedAt ?? '原文未说明';
  const toc = [
    { id: 'overview', label: '概况' },
    { id: 'fields', label: '基本信息' },
    { id: 'services', label: '服务信息' },
    { id: 'care', label: '机构养老' },
    { id: 'reviews', label: '用户评价' },
    ...(history ? [{ id: 'official-history', label: '官方历史资料' }] : []),
    { id: 'record', label: '原文条目' },
    ...(sameName.length > 1 ? [{ id: 'same-name', label: '同名记录' }] : []),
    { id: 'sources', label: '来源' },
    { id: 'checklist', label: '核对建议' },
  ];
  const verification = <div className="detail-verification-content">
    <h2>核对这条官方记录</h2>
    <p>{history ? '这条记录展示官方原文在对应时点记载的资料，请进一步核对当前情况。' : '这条记录只提供原文名称、地区和来源信息，不能作为当前在营、空床或签约主体的证明。'}</p>
    <div><ProvinceSourceLink url={record.sourceUrl} /><a href="#sources">查看来源与时间 →</a></div>
  </div>;

  return <div className="institution-detail-page detail-page-body">
    <nav id="top" tabIndex={-1} aria-label="面包屑" className="detail-shell detail-breadcrumb"><a href={sitePath('/quanguo/laiyuan/')}>全国官方来源记录</a><span aria-hidden="true">›</span><span>广东省 · {record.city}</span><span aria-hidden="true">›</span><span>来源记录详情</span></nav>
    <div className="detail-content-stack">
      <PublicInstitutionHero dto={dto} sourceLabel="官方来源记录 · 历史资料" sourceTitle={record.evidenceType} sourceDate={sourceAsOf} sourceLink={<ProvinceSourceLink url={record.sourceUrl} />} returnHref="/guangdong/jigou/" returnLink={<Suspense fallback={<a href={sitePath('/quanguo/laiyuan/')} className="underlink text-sm">← 返回全国官方来源</a>}><ProvinceReturnToList /></Suspense>}>
        <p className="mb-0 mt-3 max-w-[850px] text-[13px] leading-6 text-body">{history ? '以下信息来自对应时点的官方原文，当前床位和运营情况请向机构核对。' : '官方原文仅提供名称和来源信息，当前服务场所和运营情况请进一步核对。'}</p>
        {record.sourceStatusNote && <p className="mb-0 mt-2 text-[13px] text-caution">原文状态提示：{record.sourceStatusNote}。不能据此推断当前营业或服务状态。</p>}
      </PublicInstitutionHero>
      <PublicInstitutionSummary dto={dto} />
      <PublicInstitutionBottomNav name={record.name} items={toc} />
      <PublicInstitutionDetailSections dto={dto} />
      {history && <GuangdongOfficialHistoryFacts record={history} />}
      <div className="detail-verification">{verification}</div>
      <ProvinceCoverageNote city={record.city} />
      <section id="record" tabIndex={-1} className="detail-section"><SectionTitle title="原文条目" /><dl className="detail-facts-grid">
      <div><dt className="text-sub">原文名称</dt><dd className="m-0 break-words font-semibold">{record.name}</dd></div>
      <div><dt className="text-sub">所属城市</dt><dd className="m-0">{record.city}</dd></div>
      <div><dt className="text-sub">证据类型</dt><dd className="m-0 break-words">{record.evidenceType}</dd></div>
      <div><dt className="text-sub">来源发布日期</dt><dd className="m-0">{record.sourcePublishedAt ?? '原文未说明'}</dd></div>
      <div><dt className="text-sub">资料期</dt><dd className="m-0 break-words">{sourceAsOf ?? '原文未说明'}</dd></div>
      <div className="sm:col-span-2"><dt className="text-sub">原文状态提示</dt><dd className={'m-0 break-words ' + (record.sourceStatusNote ? 'text-caution' : '')}>{record.sourceStatusNote ?? '原文未说明'}。不能据此推断当前营业或服务状态。</dd></div>
        </dl></section>
        <QccCandidateLinks sourceRecordId={record.id} />
        {sameName.length > 1 && <section id="same-name" tabIndex={-1} className="detail-section"><SectionTitle title="同城同名记录" extra={sameName.length + ' 条，尚未合并身份'} /><p className="m-0 text-body">同城同名不证明这些条目属于同一服务点或登记主体，请逐条核对来源。</p><ul className="m-0 list-disc space-y-1 pl-5 text-sm">{sameName.filter(item => item.id !== record.id).map(item => <li key={item.id}><a href={sitePath('/guangdong/jigou/' + item.id + '/')}>{item.id} · {item.evidenceType}</a></li>)}</ul></section>}
        <section id="sources" tabIndex={-1} className="detail-section"><SectionTitle title="资料来源" /><div className="flex flex-col gap-3 text-[14px]"><InstitutionCitationPanel citation={{ name: record.name, sourceName: record.evidenceType, sourceDate, detailPath: sitePath('/guangdong/jigou/' + record.id + '/') }} /><p className="m-0">原始来源：<ProvinceSourceLink url={record.sourceUrl} /></p><p className="m-0">发现资料有误？<a href={correctionFormHref({ institutionName: record.name, recordId: record.id, pageUrl: sitePath('/guangdong/jigou/' + record.id + '/') })} className="underlink">填写资料纠错表单 →</a></p><p className="m-0 text-sub">资料日期用于判断时效性；原文未注明时本站不会用归档日期代替。请到原始来源核对最新情况。</p><a href={sitePath('/rules/#sources')} className="underlink">查看本站来源与核验方法 →</a></div></section>
        <section id="checklist" tabIndex={-1} className="detail-section"><SectionTitle title="联系与探访前，建议核对" /><p className="m-0 text-body">原文条目也可能指长者、社区、居家服务中心或医院，不能统称已登记养老机构。联系或实地探访前，需再核实服务场所、登记身份及当前运营情况。本目录不提供实时空床、价格或预约。</p></section>
    </div>
  </div>;
}
