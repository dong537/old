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

const listPath = '/quanguo/gongshang/';

type State =
  | { status: 'loading' }
  | { status: 'invalid'; reason: string }
  | { status: 'error'; message: string }
  | { status: 'ready'; detail: VerifiedSubjectDetailDto; rowNumber: number; exportedAt: string };

function FactList({ title, items }: { title: string; items: VerifiedSubjectDetailDto['profile'] }) {
  return <section className="card p-0">
    <h2 className="m-0 border-b border-hair px-5 py-3 text-[16px] font-semibold">{title}</h2>
    <dl className="m-0 grid grid-cols-1 gap-x-6 gap-y-0 px-5 py-2 sm:grid-cols-2">
      {items.map(item => <div key={item.key} className="flex min-w-0 flex-col gap-1 border-b border-hair py-3 last:border-b-0">
        <dt className="text-[13px] text-sub">{item.label}</dt>
        <dd className={'m-0 break-words text-[15px] ' + (item.state === 'recorded' ? 'text-ink' : 'text-sub')}>{factText(item)}</dd>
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
  return <div className="flex flex-col gap-4">
    <nav id="top" tabIndex={-1} aria-label="面包屑" className="flex flex-wrap items-center gap-x-2 text-[13px] text-sub">
      <a href={sitePath(listPath)}>可信工商主体</a><span aria-hidden="true">/</span>
      <a href={sitePath(backHref)}>{detail.card.regionPath || '地区'}</a><span aria-hidden="true">/</span><span>工商档案</span>
    </nav>
    <header className="card p-5 sm:p-6">
      <p className="m-0 text-[13px] text-sub">{detail.card.trustLabel}</p>
      <h1 className="mt-1 break-words text-[22px] font-semibold leading-snug">{detail.card.name}</h1>
      <p className="m-0 mt-2 text-[15px] text-body">地区：{detail.card.regionPath || '来源未提供'}</p>
      <p className="m-0 mt-1 break-all text-[15px] text-body">统一社会信用代码：<b>{detail.card.creditCode}</b></p>
      {detail.card.subjectName && <p className="m-0 mt-1 break-words text-[15px] text-body">对应工商主体：{detail.card.subjectName}</p>}
      <div className="mt-4 flex flex-wrap gap-3"><a href={sitePath(backHref)} className="btn-outline">← 返回列表</a><a href={sitePath('/quanguo/zhuti/')} className="btn-outline">登记主体候选目录</a></div>
    </header>
    {detail.notes.map(note => <div key={note} className="notice"><p className="m-0">{note}</p></div>)}
    <FactList title="工商档案" items={detail.profile} />
    <FactList title="机构侧记录" items={detail.facility} />
    <FactList title="映射依据" items={detail.matching} />
    <section className="section" aria-labelledby="verified-source-title"><h2 id="verified-source-title" className="m-0 text-xl font-semibold">资料来源</h2><InstitutionCitationPanel citation={{ name: detail.card.name, sourceName: '登记信息导出资料', sourceDate: state.exportedAt, detailPath: sitePath('/quanguo/gongshang/detail/?' + new URLSearchParams({ province, city, id })) }} /><p className="m-0 text-sm text-body">资料日期：<time dateTime={state.exportedAt}>{state.exportedAt}</time>。原始资料没有提供可公开访问的逐条链接，登记资料仅说明资料时点的登记状态。</p><p className="mb-0 mt-3 text-sm">发现资料有误？<a href={correctionFormHref({ institutionName: detail.card.name, recordId: detail.card.id, pageUrl: sitePath('/quanguo/gongshang/detail/?' + new URLSearchParams({ province, city, id })) })} className="underlink">填写资料纠错表单 →</a></p></section>
  </div>;
}
