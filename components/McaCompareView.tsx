'use client';

import React, { useEffect, useState, type CSSProperties } from 'react';
import { InstitutionVisitSheet } from './InstitutionVisitSheet';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { mcaOfficialDetailHref, mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { publicDirectoryReturnHref } from './mca-public-directory-filters';
import { sitePath } from '@/lib/site-path';
import { clearComparePicks, removeComparePick, useComparePicks } from './McaCompareControls';
import { compareRows, loadCompareColumn, type CompareResult, type CompareSnapshots } from './mca-compare-data';
import { unknownValue } from './mca-compare-model';

export function McaCompareView({ snapshots }: { snapshots: CompareSnapshots }) {
  const picks = useComparePicks();
  const back = publicDirectoryReturnHref(useSearchParams()?.get('from') ?? null);
  const [columns, setColumns] = useState<Record<string, CompareResult>>({});
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setColumns({});
    if (picks.length >= 2) for (const pick of picks) {
      loadCompareColumn(pick, snapshots, controller.signal).then(
        result => { if (!controller.signal.aborted) setColumns(old => ({ ...old, [pick.id]: result })); },
        () => { if (!controller.signal.aborted) setColumns(old => ({ ...old, [pick.id]: { state: 'error' } })); },
      );
    }
    return () => controller.abort();
  }, [picks, snapshots, retry]);
  const filtered = back.includes('?');
  const priceBack = back.startsWith('/quanguo/jiage/') ? back : '/quanguo/jiage/';
  const hasError = picks.some(p => columns[p.id]?.state === 'error');
  return <div className="mca-compare-content">
    {picks.length >= 2 && <div className="compare-toolbar">
      <div className="compare-toolbar-links">
        <a className="underlink inline-flex min-h-11 items-center" href={sitePath(back)}>{filtered ? '返回原筛选与页码' : back === '/quanguo/jiage/' ? '返回月费样本' : '返回机构目录'}</a>
        {back !== '/quanguo/pingtai/' && <a className="underlink inline-flex min-h-11 items-center" href={sitePath('/quanguo/pingtai/')}>打开全国机构目录</a>}
      </div>
      {!!picks.length && <button type="button" className="compare-clear" onClick={clearComparePicks}>清空对比</button>}
    </div>}
    {picks.length < 2 ? <section className="compare-empty compare-empty-guide" aria-labelledby="compare-empty-title">
      <div className="price-flow-label"><span aria-hidden="true">比</span><h2 id="compare-empty-title">{picks.length === 0 ? '先挑 2–3 家想比较的机构' : '再选 1 家，就能并排对比'}</h2></div>
      <p role="status">已选 {picks.length} 家。先查月费或打开机构详情，点「加入对比」。</p>
      {picks[0] && <p className="compare-single-pick"><strong>{picks[0].name}</strong><button type="button" className="compare-remove" onClick={() => removeComparePick(picks[0].id)}>移出对比</button></p>}
      <div className="compare-empty-actions"><Link href={priceBack} className="btn-primary">{picks.length === 0 ? '去查月费 →' : '回月费页继续选 →'}</Link><Link href="/quanguo/pingtai/" className="underlink inline-flex min-h-11 items-center">浏览机构目录</Link></div>
    </section> : <>
      <div className="compare-notice" role="status"><strong>已选 {picks.length} 家机构</strong><span>各列来自不同时间的资料快照，不是实时报价或空床。窄屏可横向滑动表格。</span></div>
      {hasError && <p className="m-0 text-sm text-caution" role="alert">部分机构详情未载入。 <button type="button" className="underlink min-h-11" onClick={() => setRetry(v => v + 1)}>重试加载</button></p>}
      <p id="compare-scroll-help" className="compare-scroll-help">横向滑动可查看其余机构，左侧对比项目始终保持可见。</p>
      <div tabIndex={0} role="region" aria-label="养老机构并排对比，可横向滚动" aria-describedby="compare-scroll-help" className="compare-table-wrap overflow-x-auto">
        <table className="compare-table compare-flow-table" style={{ '--compare-columns': picks.length } as CSSProperties}>
          <caption className="sr-only">所选养老机构的费用、服务、床位和资料来源</caption>
          <colgroup><col className="compare-flow-label-column" />{picks.map(pick => <col key={pick.id} />)}</colgroup>
          <thead className="compare-sticky-head">
            <tr><th scope="col" className="sticky left-0 z-10">对比项目</th>
              {picks.map(pick => <th scope="col" key={pick.id}>
                <span className="compare-institution-name">{pick.name}</span>
                <button type="button" className="compare-remove" aria-label={'移除 ' + pick.name} onClick={() => removeComparePick(pick.id)}>移除机构</button>
              </th>)}
            </tr>
          </thead>
          <tbody>
            {compareRows.map(([key,label]) => <tr key={key} className={key === 'total' ? 'compare-fee-highlight' : ''}>
              <th scope="row" className="sticky left-0 z-10">{label}</th>
              {picks.map(pick => {
                const value = columns[pick.id];
                const cell = value?.state === 'ready' ? value.column[key] :
                  key === 'status' ? value?.state === 'error' ? '详情载入失败' : value?.state === 'index' ? '仅有索引，未采集详情' : '正在读取详情' :
                  key === 'date' && pick.observedAt ? pick.observedAt : value ? unknownValue : '读取中…';
                return <td key={pick.id}>{cell}</td>;
              })}
            </tr>)}
            <tr><th scope="row" className="sticky left-0 z-10">来源入口</th>
              {picks.map(pick => <td key={pick.id}>
                <a className="underlink inline-flex min-h-11 items-center" href={mcaOfficialDetailHref(pick.id)} target="_blank" rel="noopener noreferrer">平台原页 ↗</a>
                {pick.detailPath && <><br /><a className="underlink inline-flex min-h-11 items-center" href={sitePath(mcaPublicDetailHref(pick.id) + '?' + new URLSearchParams({ from: back }))}>查看本站档案</a></>}
              </td>)}
            </tr>
          </tbody>
        </table>
      </div>
      <InstitutionVisitSheet picks={picks} columns={columns} />
    </>}
  </div>;
}
