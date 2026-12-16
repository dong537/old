'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import type { VerifiedSubjectDetailDto } from '@/lib/verified-subject-dto';
import { factText, toVerifiedSubjectDetail } from '@/lib/verified-subject-dto';
import {
  findVerifiedCity, findVerifiedRecord, loadVerifiedChunk, loadVerifiedCityIndex,
  loadVerifiedSubjectManifest, safeVerifiedReturnPath,
} from '@/lib/verified-subject-search';
import { sitePath } from '@/lib/site-path';
import { InstitutionCitationPanel } from '@/components/InstitutionCitationPanel';
import { correctionFormHref } from '@/lib/correction-channel';
import { PublicInstitutionBottomNav } from '@/components/PublicInstitutionDetailSections';

const listPath = '/quanguo/gongshang/';

type State =
  | { status: 'loading' }
  | { status: 'invalid'; reason: string }
  | { status: 'error'; message: string }
  | { status: 'ready'; detail: VerifiedSubjectDetailDto; rowNumber: number; exportedAt: string };

function FactList({ id, title, items }: { id: string; title: string; items: VerifiedSubjectDetailDto['profile'] }) {
  return <section id={id} tabIndex={-1} className="detail-section verified-detail-section">
    <h2>{title}</h2>
    <dl className="detail-facts-grid">
      {items.map(item => <div key={item.key} className="detail-fact">
        <dt>{item.label}</dt>
        <dd className={item.state === 'recorded' ? '' : 'text-sub'}>{factText(item)}</dd>
      </div>)}
    </dl>
  </section>;
}

export function VerifiedSubjectDetailView() {
  const params = useSearchParams();
  const province = params.get('province') ?? '';
  const city = params.get('city') ?? '';
  const id = params.get('id') ?? '';
  const backHref = safeVerifiedReturnPath(params.get('from'));
  const [state, setState] = useState<State>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: 'loading' });
    const load = async () => {
      const manifest = await loadVerifiedSubjectManifest(controller.signal);
      const location = findVerifiedCity(manifest, province, city);
      if (!location) {
        if (!controller.signal.aborted) setState({ status: 'invalid', reason: '省市参数无效，请从目录重新选择记录。' });
        return;
      }
      const index = await loadVerifiedCityIndex(manifest, location.province.slug, location.city.slug, controller.signal);
      const head = findVerifiedRecord(index.records, id);
      if (!head) {
        if (!controller.signal.aborted) setState({ status: 'invalid', reason: '该机构不在当前城市的可信工商清单中。' });
        return;
      }
      const chunk = await loadVerifiedChunk(manifest, index, head.chunk, controller.signal);
      const record = chunk.records.find(item => item.id === head.id);
      if (!record) throw new Error('详情分块与索引不一致。');
      if (!controller.signal.aborted) {
        setState({ status: 'ready', detail: toVerifiedSubjectDetail(record), rowNumber: record.rowNumber, exportedAt: manifest.exportedAt });
      }
    };
    void load().catch(error => {
      if (!controller.signal.aborted) {
        setState({ status: 'error', message: error instanceof Error ? error.message : '可信工商主体记录读取失败。' });
      }
    });
    return () => controller.abort();
  }, [province, city, id, attempt]);

  if (state.status === 'loading') return <div className="source-loading" role="status" aria-live="polite"><h1>可信工商档案</h1><p>正在按需读取当前城市索引与详情分块。</p></div>;
  if (state.status === 'invalid') return <div className="notice" role="alert"><h1 className="m-0 text-xl font-semibold">{state.reason}</h1><a href={sitePath(listPath)} className="inline-flex min-h-11 items-center font-semibold">返回可信工商目录 →</a></div>;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath(listPath)} className="underlink ml-4">返回目录</a></div>;

  const { detail } = state;
  const toc = [
    { id: 'verified-profile', label: '工商档案' },
    { id: 'verified-facility', label: '机构侧记录' },
    { id: 'verified-matching', label: '映射依据' },
    { id: 'verified-source', label: '资料来源' },
  ];
  return <div className="institution-detail-page"><div className="detail-shell detail-page-body">
    <nav id="top" tabIndex={-1} aria-label="面包屑" className="detail-breadcrumb">
      <a href={sitePath(listPath)}>可信工商主体</a><span aria-hidden="true">/</span>
      <a href={sitePath(backHref)}>{detail.card.regionPath || '地区'}</a><span aria-hidden="true">/</span><span>工商档案</span>
    </nav>
    <header id="overview" className="detail-overview">
      <div className="detail-overview-inner">
        <p className="detail-kicker">{detail.card.trustLabel}</p>
        <h1 className="detail-title">{detail.card.name}</h1>
        <dl className="detail-key-facts">
          <div><dt>地区</dt><dd>{detail.card.regionPath || '来源未提供'}</dd></div>
          <div><dt>统一社会信用代码</dt><dd className="break-all">{detail.card.creditCode}</dd></div>
          {detail.card.subjectName && <div><dt>对应工商主体</dt><dd>{detail.card.subjectName}</dd></div>}
        </dl>
      </div>
      <div className="detail-overview-actions"><a href={sitePath(backHref)} className="underlink">← 返回列表</a><a href={sitePath('/quanguo/zhuti/')} className="underlink">登记主体候选目录</a></div>
    </header>
    {detail.notes.map(note => <div key={note} className="notice"><p className="m-0">{note}</p></div>)}
    <PublicInstitutionBottomNav name={detail.card.name} items={toc} />
    <FactList id="verified-profile" title="工商档案" items={detail.profile} />
    <FactList id="verified-facility" title="机构侧记录" items={detail.facility} />
    <FactList id="verified-matching" title="映射依据" items={detail.matching} />
    <section id="verified-source" tabIndex={-1} className="detail-section verified-detail-section" aria-labelledby="verified-source-title"><h2 id="verified-source-title">资料来源</h2><InstitutionCitationPanel citation={{ name: detail.card.name, sourceName: '登记信息导出资料', sourceDate: state.exportedAt, detailPath: sitePath('/quanguo/gongshang/detail/?' + new URLSearchParams({ province, city, id })) }} /><p className="m-0 text-sm text-body">资料日期：<time dateTime={state.exportedAt}>{state.exportedAt}</time>。原始资料没有提供可公开访问的逐条链接，登记资料仅说明资料时点的登记状态。</p><p className="mb-0 mt-3 text-sm">发现资料有误？<a href={correctionFormHref({ institutionName: detail.card.name, recordId: detail.card.id, pageUrl: sitePath('/quanguo/gongshang/detail/?' + new URLSearchParams({ province, city, id })) })} className="underlink">填写资料纠错表单 →</a></p></section>
  </div></div>;
}
