'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { SectionTitle } from '@/components/DirectoryUi';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { GuangdongOfficialHistoryFacts } from '@/components/GuangdongOfficialHistoryFacts';
import { InstitutionRegistrySnapshotFacts } from '@/components/InstitutionRegistrySnapshotFacts';
import { ReferenceSourceFields } from '@/components/ReferenceSourceFields';
import { PublicInstitutionBottomNav, PublicInstitutionDetailSections, PublicInstitutionHero, PublicInstitutionSummary } from '@/components/PublicInstitutionDetailSections';
import { mapReferenceInstitutionDetail } from '@/lib/institution-detail-dto';
import { mcaPublicNameSearchHref } from '@/lib/mca-public-ui';
import {
  aggregateReferenceRecords, findReferenceCity, loadReferenceIndex,
  loadReferenceManifest, safeReferenceReturnPath,
} from '@/lib/institution-reference-search';
import type { ReferenceDetailRecord, ReferenceIndex, ReferenceManifest, ReferenceRecordGroup } from '@/lib/institution-reference-types';
import { loadReferenceDetailGroup } from '@/lib/institution-reference-detail';
import { loadReferenceRegistrySnapshots, type ReferenceRegistrySnapshot } from '@/lib/institution-reference-registry';
import { findProvinceOfficialHistoryGroupAssociations, loadProvinceOfficialHistory } from '@/lib/province-history';
import type { ProvinceHistoryGroupMatch } from '@/lib/province-history';
import { sitePath } from '@/lib/site-path';
import { correctionFormHref } from '@/lib/correction-channel';

type DetailState =
  | { status: 'loading' }
  | { status: 'invalid' }
  | { status: 'notfound' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: ReferenceManifest; index: ReferenceIndex; group: ReferenceRecordGroup; provinceName: string; cityName: string; lookupKey: string };

type HistoryMatch = ProvinceHistoryGroupMatch;
type HistoryDisplayMatch = Omit<HistoryMatch, 'referenceId' | 'sourceRow' | 'sourceBedsValue' | 'mergedAlias'> &
  Partial<Pick<HistoryMatch, 'referenceId' | 'sourceRow' | 'sourceBedsValue' | 'mergedAlias'>>;
type HistoryState =
  | { status: 'loading'; key: string }
  | { status: 'error'; key: string; message: string }
  | { status: 'ready'; key: string; items: HistoryMatch[] };

type RegistryState =
  | { status: 'loading'; key: string }
  | { status: 'error'; key: string; message: string }
  | { status: 'ready'; key: string; items: ReferenceRegistrySnapshot[]; errors: string[] };

function codeLabel(record: ReferenceDetailRecord): string {
  if (record.codeStatus === 'valid') return record.creditCode ?? '原表代码未通过校验';
  if (record.codeStatus === 'missing') return '原表未提供';
  if (record.codeStatus === 'placeholder') return '原表为占位代码，不用于匹配';
  return '原表代码未通过校验，不用于匹配';
}

function sourceText(record: ReferenceDetailRecord, field: string): string | null {
  const value = record.sourceFields[field];
  return typeof value === 'string' && value.trim() && !/^(?:\[\]|\{\}|null|undefined)$/i.test(value.trim()) ? value.trim() : null;
}

export function InstitutionReferenceDetailContent({ manifest, record: inputRecord, group: inputGroup, registrySnapshots = [], registryLoading = false, registryError, onRegistryRetry, historyMatches = [], historyLoading = false, historyError, onHistoryRetry, provinceName, cityName, from, detailPath = sitePath('/quanguo/cankao/') }: {
  manifest: ReferenceManifest;
  record: ReferenceDetailRecord;
  group?: ReferenceRecordGroup;
  registrySnapshots?: ReferenceRegistrySnapshot[];
  registryLoading?: boolean;
  registryError?: string;
  onRegistryRetry?: () => void;
  historyMatches?: HistoryDisplayMatch[];
  historyLoading?: boolean;
  historyError?: string;
  onHistoryRetry?: () => void;
  provinceName: string;
  cityName: string;
  from: string | null;
  detailPath?: string;
}) {
  const group = inputGroup ?? aggregateReferenceRecords([inputRecord]);
  const record = group.primary;
  const listHref = safeReferenceReturnPath(from);
  const returnsHome = listHref === '/' || listHref.startsWith('/?');
  const dto = mapReferenceInstitutionDetail(record);
  const district = sourceText(record, '区县');
  const rawAdminCode = record.sourceFields['行政区划代码'];
  const adminCode = (typeof rawAdminCode === 'string' || typeof rawAdminCode === 'number') && /^\d{6,12}$/.test(String(rawAdminCode)) ? String(rawAdminCode) : null;
  const coordinates = dto.profile.mapPoint.value;
  const hasHistory = historyMatches.length > 0 || historyLoading || Boolean(historyError);
  const hasRegistry = registrySnapshots.length > 0 || registryLoading || Boolean(registryError);
  const questionableAddressRows = group.records.filter(item => item.addressStatus === 'fragment' || item.addressStatus === 'misaligned');
  const addressConflict = new Set(group.addressVariants.map(item => item.value)).size > 1;
  const addressComesFromMergedRow = group.addressVariants.length > 0 &&
    !group.addressVariants.some(item => item.sourceRow === record.sourceRow);
  const addressNode = addressConflict || questionableAddressRows.length > 0 || addressComesFromMergedRow
    ? <span>{[
      ...group.addressVariants.map(item => ({ key: 'address-' + item.sourceRow, text: `${item.value}（来源行 ${item.sourceRow}）` })),
      ...questionableAddressRows.map(item => ({
        key: 'address-status-' + item.sourceRow,
        text: `地址存疑（${item.addressStatus === 'fragment' ? '源表不完整' : '源表错位'}）（来源行 ${item.sourceRow}）`,
      })),
    ].map((item, at) => <span key={item.key}>{at > 0 && ' / '}{item.text}</span>)}</span> : undefined;
  const bedRowsByValue = new Map<number, number[]>();
  for (const item of group.bedVariants) {
    if (!Number.isFinite(item.value) || item.value < 0) continue;
    const rows = bedRowsByValue.get(item.value) ?? [];
    rows.push(item.sourceRow);
    bedRowsByValue.set(item.value, rows);
  }
  const bedsComeFromAnotherRow = bedRowsByValue.size === 1 && !bedRowsByValue.has(record.beds);
  const bedsNode = bedRowsByValue.size > 1 || bedsComeFromAnotherRow
    ? <span>{[...bedRowsByValue].sort(([a], [b]) => a - b).map(([value, sourceRows], at) =>
      <span key={value}>{at > 0 && ' / '}来源记录 {value} 床（来源行 {sourceRows.sort((a, b) => a - b).join('、')}）</span>)}</span> : undefined;
  const codeObservations = group.records.flatMap(item => [
    { id: item.id, sourceRow: item.sourceRow, value: codeLabel(item) },
    ...(item.mergedFrom ?? []).flatMap(observation => typeof observation.creditCode === 'string' && observation.creditCode.trim()
      ? [{ id: observation.id, sourceRow: observation.sourceRow, value: observation.creditCode.trim() }]
      : []),
  ]);
  const codesDiffer = new Set(codeObservations.map(item => item.value)).size > 1;
  const codeNode = codesDiffer
    ? codeObservations.map(item => <div key={item.id}>{item.value}（来源行 {item.sourceRow}）</div>)
    : codeLabel(record);
  const toc = [
    { id: 'overview', label: '概况' },
    { id: 'fields', label: '基本信息' },
    { id: 'care', label: '机构养老' },
    ...(hasRegistry ? [{ id: 'registry-snapshots', label: '工商登记' }] : []),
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
    <PublicInstitutionHero dto={dto} addressNode={addressNode} sourceLabel="机构线索 · 资料时点未知" sourceTitle={manifest.source.title} sourceDate={null} returnHref={listHref} returnLabel={returnsHome ? '返回首页' : '返回线索目录' + (listHref !== '/quanguo/cankao/' ? '（保留筛选）' : '')}>
      {group.sourceRows.length > 1 && <p className="mb-0 mt-4 break-words text-[14px] font-semibold">该主体在来源表中有 {group.sourceRows.length} 条记录，本页合并展示。来源行 {group.sourceRows.join('、')}。按名称与地区归组，冲突值保留各行记录。</p>}
      <p className="mb-0 mt-3 max-w-[850px] text-[13px] leading-6 text-body">来源表线索供核对参考，机构当前运营与备案情况请向主管部门及机构确认。</p>
    </PublicInstitutionHero>
    <PublicInstitutionSummary dto={dto} bedsNode={bedsNode} />
    <PublicInstitutionBottomNav name={record.name} items={toc} />
    <PublicInstitutionDetailSections dto={dto} addressNode={addressNode} bedsNode={bedsNode} extraBasic={<dl className="m-0 border-t border-hair pt-3 text-[14px]">
      <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">统一社会信用代码</dt><dd className="m-0 break-all font-mono">{codeNode}</dd></div>
      {district && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表区县（未核实）</dt><dd className="m-0 break-words">{district}</dd></div>}
      {adminCode && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表行政区划代码</dt><dd className="m-0 break-all font-mono">{adminCode}</dd></div>}
      {coordinates && <div className="grid gap-1 py-2 sm:grid-cols-[145px_minmax(0,1fr)] sm:gap-5"><dt className="text-sub">原表坐标（未核实）</dt><dd className="m-0 break-words tabular-nums">经度 {coordinates.longitude}，纬度 {coordinates.latitude}</dd></div>}
    </dl>} />
    {hasRegistry && <div className="px-5 sm:px-8 lg:px-20">
      {registryLoading && <p id="registry-snapshots" className="notice text-[14px]" role="status">正在读取关联工商登记信息…</p>}
      {registryError && <div id={registrySnapshots.length === 0 ? 'registry-snapshots' : undefined} className="notice text-[14px]" role="alert"><p className="m-0">工商登记信息读取出现问题。{registryError}</p>{onRegistryRetry && <button type="button" className="btn-outline mt-3" onClick={onRegistryRetry}>重试工商登记信息</button>}</div>}
      <InstitutionRegistrySnapshotFacts items={registrySnapshots} />
    </div>}
    {hasHistory && <div id="official-history" tabIndex={-1}>
      {historyLoading && <p className="notice text-[14px]" role="status">正在读取官方历史资料…</p>}
      {historyError && <div className="notice text-[14px]" role="alert"><p className="m-0">官方历史资料暂时不可用，{historyError}</p>{onHistoryRetry && <button type="button" className="btn-outline mt-3" onClick={onHistoryRetry}>重试历史资料</button>}</div>}
      {historyMatches.map(match => <GuangdongOfficialHistoryFacts key={match.record.recordId} sectionId={'official-history-' + match.record.recordId} record={match.record} association={match.association}
        sourceBedsValue={match.mergedAlias ? match.sourceBedsValue : match.sourceBedsValue ?? record.beds}
        associationSourceRow={match.sourceRow} mergedAlias={match.mergedAlias} />)}
    </div>}
    <div>{verification}</div>
    <section id="sources" tabIndex={-1} className="section"><SectionTitle title="资料来源" /><InstitutionCitationPanel citation={{ name: record.name, sourceName: manifest.source.title, sourceDate: manifest.source.asOf ?? '原文未说明', detailPath }} /><dl className="m-0 grid gap-4 text-[14px] sm:grid-cols-2"><div><dt className="text-sub">真实资料来源</dt><dd className="m-0">{manifest.source.title}</dd></div><div><dt className="text-sub">资料日期</dt><dd className="m-0">{manifest.source.asOf ?? '原文未说明'}</dd></div></dl><ReferenceSourceFields records={group.records} /><p className="mb-0 mt-4 text-sm text-sub">原始资料未说明逐条公开链接及资料日期。</p><p className="mb-0 mt-3 text-sm">发现资料有误？<a href={correctionFormHref({ institutionName: record.name, recordId: record.id, pageUrl: detailPath })} className="underlink">填写资料纠错表单 →</a></p><p className="mb-0 mt-3 text-[13px]"><a href={sitePath('/rules/#sources')}>查看本站来源与核验方法 →</a></p></section>
    <section id="checklist" tabIndex={-1} className="section"><SectionTitle title="联系与探访前，建议核对" /><ul className="m-0 list-disc space-y-2 pl-5 text-body"><li>当前是否在营、能否提供所需照护服务，以及是否有合适床位。</li><li>实际服务场所、登记及签约主体是否一致，费用与退费如何书面约定。</li></ul></section>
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
  const [registryState, setRegistryState] = useState<RegistryState>({ status: 'loading', key: '' });
  const [registryAttempt, setRegistryAttempt] = useState(0);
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
      const group = await loadReferenceDetailGroup(manifest, index, id, controller.signal);
      if (!group) {
        if (!controller.signal.aborted) setState({ status: 'notfound' });
        return;
      }
      if (!controller.signal.aborted) setState({ status: 'ready', manifest, index, group, provinceName: location.province.name, cityName: location.city.name, lookupKey });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : '养老机构线索详情读取失败。' });
    });
    return () => controller.abort();
  }, [lookupKey, attempt]);
  useEffect(() => {
    if (state.status !== 'ready' || state.lookupKey !== lookupKey) return;
    const hasCodeEvidence = state.group.records.some(record => record.codeStatus === 'valid' && Boolean(record.creditCode)) ||
      state.group.records.some(record => record.mergedFrom?.some(item => Boolean(item.creditCode)));
    if (state.provinceName !== '广东省' || !hasCodeEvidence) {
      setHistoryState({ status: 'ready', key: historyKey, items: [] });
      return;
    }
    const controller = new AbortController();
    setHistoryState({ status: 'loading', key: historyKey });
    loadProvinceOfficialHistory(controller.signal).then(catalog => {
      if (catalog.referenceSnapshotId !== state.manifest.snapshotId) throw new Error('官方历史关联与当前线索快照不一致。');
      const sources = state.group.records.flatMap(reference => [
        {
          referenceId: reference.id,
          sourceRow: reference.sourceRow,
          creditCode: reference.codeStatus === 'valid' ? reference.creditCode : null,
          beds: reference.beds,
          mergedAlias: false,
        },
        ...(reference.mergedFrom ?? []).map(item => ({
          referenceId: item.id,
          sourceRow: item.sourceRow,
          creditCode: item.creditCode ?? (reference.codeStatus === 'valid' ? reference.creditCode : null),
          beds: item.beds ?? null,
          mergedAlias: true,
        })),
      ]);
      const items = findProvinceOfficialHistoryGroupAssociations(catalog, sources);
      if (!controller.signal.aborted) setHistoryState({ status: 'ready', key: historyKey, items });
    }).catch(error => {
      if (!controller.signal.aborted) setHistoryState({ status: 'error', key: historyKey, message: error instanceof Error ? error.message : '官方历史资料读取失败。' });
    });
    return () => controller.abort();
  }, [state, lookupKey, historyKey, historyAttempt]);
  useEffect(() => {
    if (state.status !== 'ready' || state.lookupKey !== lookupKey) return;
    const controller = new AbortController();
    setRegistryState({ status: 'loading', key: historyKey });
    const errors: string[] = [];
    loadReferenceRegistrySnapshots(state.manifest, state.index, state.group.records, controller.signal, fetch, (target, error) => {
      errors.push(target.name + '（' + error.message + '）');
    }).then(items => {
      if (!controller.signal.aborted) setRegistryState({ status: 'ready', key: historyKey, items, errors });
    }).catch(error => {
      if (!controller.signal.aborted) setRegistryState({ status: 'error', key: historyKey, message: error instanceof Error ? error.message : '工商登记快照读取失败。' });
    });
    return () => controller.abort();
  }, [state, lookupKey, historyKey, registryAttempt]);
  if (state.status === 'loading' || (state.status === 'ready' && state.lookupKey !== lookupKey)) return <div className="notice" role="status">正在加载来源线索详情…</div>;
  if (state.status === 'invalid' || state.status === 'notfound') return <div className="card p-8"><h1 className="m-0 text-xl font-semibold">{state.status === 'invalid' ? '地区或记录 ID 无效' : '未找到来源线索'}</h1><p className="mt-2 text-body">请从线索目录重新选择记录。</p><a href={sitePath('/quanguo/cankao/')} className="btn-outline mt-3">返回线索目录</a></div>;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath('/quanguo/cankao/')} className="underlink ml-4">返回线索目录</a></div>;
  const detailPath = sitePath('/quanguo/cankao/detail/?' + new URLSearchParams({ province, city, id: state.group.primary.id }));
  const history = historyState.key === historyKey ? historyState : { status: 'loading' as const };
  const registry = registryState.key === historyKey ? registryState : { status: 'loading' as const };
  return <InstitutionReferenceDetailContent manifest={state.manifest} record={state.group.primary} group={state.group} provinceName={state.provinceName} cityName={state.cityName} from={params.get('from')} detailPath={detailPath}
    historyMatches={history.status === 'ready' ? history.items : []}
    historyLoading={history.status === 'loading' && state.provinceName === '广东省' &&
      (state.group.records.some(record => record.codeStatus === 'valid' && Boolean(record.creditCode)) ||
        state.group.records.some(record => record.mergedFrom?.some(item => Boolean(item.creditCode))))}
    historyError={history.status === 'error' ? history.message : undefined} onHistoryRetry={() => setHistoryAttempt(value => value + 1)}
    registrySnapshots={registry.status === 'ready' ? registry.items : []}
    registryLoading={registry.status === 'loading'}
    registryError={registry.status === 'error' ? registry.message : registry.status === 'ready' && registry.errors.length > 0 ? registry.errors.join('；') : undefined}
    onRegistryRetry={() => setRegistryAttempt(value => value + 1)} />;
}
