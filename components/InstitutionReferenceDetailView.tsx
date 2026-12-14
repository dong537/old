'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { SectionTitle } from '@/components/DirectoryUi';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { GuangdongOfficialHistoryFacts } from '@/components/GuangdongOfficialHistoryFacts';
import { PublicInstitutionBottomNav, PublicInstitutionDetailSections, PublicInstitutionHero, PublicInstitutionSummary } from '@/components/PublicInstitutionDetailSections';
import { mapReferenceInstitutionDetail } from '@/lib/institution-detail-dto';
import { mcaPublicNameSearchHref } from '@/lib/mca-public-ui';
import {
  findReferenceCity, findReferenceRecord, loadReferenceChunk, loadReferenceIndex,
  loadReferenceManifest, safeReferenceReturnPath,
} from '@/lib/institution-reference-search';
import type { ReferenceDetailRecord, ReferenceManifest } from '@/lib/institution-reference-types';
import { findProvinceOfficialHistoryAssociations, loadProvinceOfficialHistory } from '@/lib/province-history';
import { sitePath } from '@/lib/site-path';
import { correctionFormHref } from '@/lib/correction-channel';

type DetailState =
  | { status: 'loading' }
  | { status: 'invalid' }
  | { status: 'notfound' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: ReferenceManifest; record: ReferenceDetailRecord; provinceName: string; cityName: string; lookupKey: string };

type HistoryMatch = ReturnType<typeof findProvinceOfficialHistoryAssociations>[number];
type HistoryState =
  | { status: 'loading'; key: string }
  | { status: 'error'; key: string; message: string }
  | { status: 'ready'; key: string; items: HistoryMatch[] };

function codeLabel(record: ReferenceDetailRecord): string {
  if (record.codeStatus === 'valid') return record.creditCode ?? '原表代码未通过校验';
  if (record.codeStatus === 'missing') return '原表未提供';
  if (record.codeStatus === 'placeholder') return '原表为占位代码，不用于匹配';
  return '原表代码未通过校验，不用于匹配';
}

function sourceText(record: ReferenceDetailRecord, field: string): string | null {
  const value = record.sourceFields[field];
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

export function InstitutionReferenceDetailContent({ manifest, record, historyMatches = [], historyLoading = false, historyError, onHistoryRetry, provinceName, cityName, from, detailPath = sitePath('/quanguo/cankao/') }: {
  manifest: ReferenceManifest;
  record: ReferenceDetailRecord;
  historyMatches?: HistoryMatch[];
  historyLoading?: boolean;
  historyError?: string;
  onHistoryRetry?: () => void;
  provinceName: string;
  cityName: string;
  from: string | null;
  detailPath?: string;
}) {
  const listHref = safeReferenceReturnPath(from);
  const returnsHome = listHref === '/' || listHref.startsWith('/?');
  const dto = mapReferenceInstitutionDetail(record);
  const district = sourceText(record, '区县');
  const rawAdminCode = record.sourceFields['行政区划代码'];
  const adminCode = (typeof rawAdminCode === 'string' || typeof rawAdminCode === 'number') && /^\d{6,12}$/.test(String(rawAdminCode)) ? String(rawAdminCode) : null;
  const coordinates = dto.profile.mapPoint.value;
  const hasHistory = historyMatches.length > 0 || historyLoading || Boolean(historyError);
  const toc = [
    { id: 'overview', label: '概况' },
    { id: 'fields', label: '基本信息' },
    { id: 'services', label: '服务信息' },
    { id: 'care', label: '机构养老' },
    { id: 'reviews', label: '用户评价' },
    ...(hasHistory ? [{ id: 'official-history', label: '官方历史资料' }] : []),
    { id: 'sources', label: '来源' },
    { id: 'checklist', label: '核对建议' },
  ];
  const verification = <div className="rounded-lg border border-brand-line bg-brand-tint p-5 text-[14px]">
    <h2 className="m-0 text-base font-semibold">核对这条机构线索</h2>
    <p className="mb-0 mt-3 text-body">联系或探访前，请向服务场所核对当前运营、照护服务和签约主体。</p>
    <div className="mt-4 flex flex-col gap-2 border-t border-brand-line pt-3 font-semibold">
      <a href={sitePath(mcaPublicNameSearchHref(record.name))}>在民政部平台部分采集快照按名称查找（候选，未核同一机构） →</a>
      <a href="#sources">核对原始来源 →</a>
    </div>
  </div>;
  return <div className="institution-detail-page">
    <nav id="top" tabIndex={-1} aria-label="面包屑" className="flex flex-wrap items-center gap-x-2 bg-brand px-5 py-3 text-[13px] text-white sm:px-8 lg:px-20"><a href={sitePath(listHref)} className="text-white underline-offset-4 hover:text-white hover:underline">{returnsHome ? '首页' : '全国养老机构来源线索'}</a><span aria-hidden="true">›</span><span>{provinceName} · {cityName}</span><span aria-hidden="true">›</span><span>机构线索详情</span></nav>
    <div className="flex min-w-0 flex-col gap-5">
    <PublicInstitutionHero dto={dto} sourceLabel="机构线索 · 资料时点未知" sourceTitle={manifest.source.title} sourceDate={null} returnHref={listHref} returnLabel={returnsHome ? '返回首页' : '返回线索目录' + (listHref !== '/quanguo/cankao/' ? '（保留筛选）' : '')}>
      <p className="mb-0 mt-3 max-w-[850px] text-[13px] leading-6 text-body">这是来源表中的一条线索，不是官方备案或营业状态证明；此场所与登记主体的关系也未核实。</p>
    </PublicInstitutionHero>
    <PublicInstitutionSummary dto={dto} />
    <PublicInstitutionBottomNav name={record.name} items={toc} />
    <PublicInstitutionDetailSections dto={dto} extraBasic={<dl className="m-0 border-t border-hair pt-3 text-[14px]">
      <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">统一社会信用代码</dt><dd className="m-0 break-all font-mono">{codeLabel(record)}</dd></div>
      {district && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表区县（未核实）</dt><dd className="m-0 break-words">{district}</dd></div>}
      {adminCode && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表行政区划代码</dt><dd className="m-0 break-all font-mono">{adminCode}</dd></div>}
      {coordinates && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表坐标（未核实）</dt><dd className="m-0 break-words tabular-nums">经度 {coordinates.longitude}，纬度 {coordinates.latitude}</dd></div>}
    </dl>} />
    {hasHistory && <div id="official-history" tabIndex={-1}>
      {historyLoading && <p className="notice text-[14px]" role="status">正在读取官方历史资料…</p>}
      {historyError && <div className="notice text-[14px]" role="alert"><p className="m-0">官方历史资料暂时不可用，{historyError}</p>{onHistoryRetry && <button type="button" className="btn-outline mt-3" onClick={onHistoryRetry}>重试历史资料</button>}</div>}
      {historyMatches.map(match => <GuangdongOfficialHistoryFacts key={match.record.recordId} sectionId={'official-history-' + match.record.recordId} record={match.record} association={match.association} sourceBedsValue={record.beds} />)}
    </div>}
    <div>{verification}</div>
    <section id="sources" tabIndex={-1} className="section"><SectionTitle title="资料来源" /><InstitutionCitationPanel citation={{ name: record.name, sourceName: manifest.source.title, sourceDate: manifest.source.asOf ?? '原文未说明', detailPath }} /><dl className="m-0 grid gap-4 text-[14px] sm:grid-cols-2"><div><dt className="text-sub">真实资料来源</dt><dd className="m-0">{manifest.source.title}</dd></div><div><dt className="text-sub">资料日期</dt><dd className="m-0">{manifest.source.asOf ?? '原文未说明'}</dd></div></dl><p className="mb-0 mt-4 text-sm text-sub">原始资料没有提供可公开访问的逐条链接；本站不会据此补写或推断来源日期。</p><p className="mb-0 mt-3 text-sm">发现资料有误？<a href={correctionFormHref({ institutionName: record.name, recordId: record.id, pageUrl: detailPath })} className="underlink">填写资料纠错表单 →</a></p><p className="mb-0 mt-3 text-[13px]"><a href={sitePath('/rules/#sources')}>查看本站来源与核验方法 →</a></p></section>
    <section id="checklist" tabIndex={-1} className="section"><SectionTitle title="联系与探访前，建议核对" /><ul className="m-0 list-disc space-y-2 pl-5 text-body"><li>当前是否在营、能否提供所需照护服务，以及是否有合适床位。</li><li>实际服务场所、登记及签约主体是否一致，费用与退费如何书面约定。</li></ul><p className="mb-0 mt-3 text-[14px] text-body">本页的设施、星级、补贴、标签、功能定位、评分、机构介绍、服务内容、收费标准、联系人及用户评价等字段，原始来源表并未提供，页面显示“本来源未提供”是如实标注，不是读取失败。这些字段为空不代表机构不提供相应服务；如需补全，请核对官方登记记录、机构公开资料或实地走访。</p><p className="mb-0 mt-3 text-[13px] text-sub">资料中的地区信息存在不一致时，本站会结合行政区划信息分组，但不会据此推断机构当前状态。线索数量不能当作独立机构数量，未经核实的地址也不能用于导航；含联系方式或明显异常的地址不会直接展示。</p></section>
    </div>
  </div>;
}

export function InstitutionReferenceDetailView() {
  const params = useSearchParams();
  const province = params.get('province') ?? '';
  const city = params.get('city') ?? '';
  const id = params.get('id') ?? '';
  const lookupKey = province + ':' + city + ':' + id;
  const [state, setState] = useState<DetailState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const historyKey = lookupKey + ':' + attempt;
  const [historyState, setHistoryState] = useState<HistoryState>({ status: 'loading', key: '' });
  const [historyAttempt, setHistoryAttempt] = useState(0);
  useEffect(() => {
    if (!/^[a-z0-9-]{1,80}$/.test(id) || !/^[a-z0-9-]{1,80}$/.test(province) || !/^[a-z0-9-]{1,80}$/.test(city)) {
      setState({ status: 'invalid' });
      return;
    }
    const controller = new AbortController();
    setState({ status: 'loading' });
    loadReferenceManifest(controller.signal).then(async manifest => {
      const location = findReferenceCity(manifest, province, city);
      if (!location) {
        if (!controller.signal.aborted) setState({ status: 'invalid' });
        return;
      }
      const index = await loadReferenceIndex(manifest, province, city, controller.signal);
      const indexed = findReferenceRecord(index.records, id);
      if (!indexed) {
        if (!controller.signal.aborted) setState({ status: 'notfound' });
        return;
      }
      const chunk = await loadReferenceChunk(manifest, index, indexed.chunk, controller.signal);
      const record = chunk.records.find(item => item.id === id);
      if (!record) throw new Error('线索详情与城市索引不一致。');
      if (!controller.signal.aborted) setState({ status: 'ready', manifest, record, provinceName: location.province.name, cityName: location.city.name, lookupKey });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : '养老机构线索详情读取失败。' });
    });
    return () => controller.abort();
  }, [lookupKey, attempt]);
  useEffect(() => {
    if (state.status !== 'ready' || state.lookupKey !== lookupKey) return;
    if (state.provinceName !== '广东省' || state.record.codeStatus !== 'valid') {
      setHistoryState({ status: 'ready', key: historyKey, items: [] });
      return;
    }
    const controller = new AbortController();
    setHistoryState({ status: 'loading', key: historyKey });
    loadProvinceOfficialHistory(controller.signal).then(catalog => {
      if (catalog.referenceSnapshotId !== state.manifest.snapshotId) throw new Error('官方历史关联与当前线索快照不一致。');
      const items = findProvinceOfficialHistoryAssociations(catalog, state.record.id);
      if (items.some(item => item.record.creditCode !== state.record.creditCode)) throw new Error('官方历史关联信用代码与当前线索不一致。');
      if (!controller.signal.aborted) setHistoryState({ status: 'ready', key: historyKey, items });
    }).catch(error => {
      if (!controller.signal.aborted) setHistoryState({ status: 'error', key: historyKey, message: error instanceof Error ? error.message : '官方历史资料读取失败。' });
    });
    return () => controller.abort();
  }, [state, lookupKey, historyKey, historyAttempt]);
  if (state.status === 'loading' || (state.status === 'ready' && state.lookupKey !== lookupKey)) return <div className="notice" role="status">正在加载来源线索详情…</div>;
  if (state.status === 'invalid' || state.status === 'notfound') return <div className="card p-8"><h1 className="m-0 text-xl font-semibold">{state.status === 'invalid' ? '地区或记录 ID 无效' : '未找到来源线索'}</h1><p className="mt-2 text-body">请从线索目录重新选择记录。</p><a href={sitePath('/quanguo/cankao/')} className="btn-outline mt-3">返回线索目录</a></div>;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath('/quanguo/cankao/')} className="underlink ml-4">返回线索目录</a></div>;
  const detailPath = sitePath('/quanguo/cankao/detail/?' + new URLSearchParams({ province, city, id }));
  const history = historyState.key === historyKey ? historyState : { status: 'loading' as const };
  return <InstitutionReferenceDetailContent manifest={state.manifest} record={state.record} provinceName={state.provinceName} cityName={state.cityName} from={params.get('from')} detailPath={detailPath} historyMatches={history.status === 'ready' ? history.items : []} historyLoading={history.status === 'loading' && state.provinceName === '广东省' && state.record.codeStatus === 'valid'} historyError={history.status === 'error' ? history.message : undefined} onHistoryRetry={() => setHistoryAttempt(value => value + 1)} />;
}
