'use client';

import Link from 'next/link';
import { useState } from 'react';
import { filterIndustryChainRecords, industryChainKinds, industryChainRecordHref, industryChainStatusLabel, type IndustryChainKind, type IndustryChainSummary } from '@/lib/industry-chain';

const pageSize = 25;

export function IndustryChainDirectory({ records }: { records: readonly IndustryChainSummary[] }) {
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<IndustryChainKind | ''>('');
  const [page, setPage] = useState(1);
  const matches = filterIndustryChainRecords(records, kind, query);
  const kinds = Object.keys(industryChainKinds).filter(key => records.some(record => record.kind === key)) as IndustryChainKind[];
  const pageCount = Math.ceil(matches.length / pageSize);
  const visibleRecords = matches.slice((page - 1) * pageSize, page * pageSize);

  return <section aria-labelledby="industry-chain-results-title">
    <div className="grid gap-3 border-b border-line pb-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
      <label className="grid gap-1.5 text-sm font-medium">
        关键词
        <input type="search" className="input font-normal" maxLength={100} placeholder="名称、地区、项目编号或来源" value={query}
          onChange={event => { setQuery(event.currentTarget.value); setPage(1); }} />
      </label>
      <label className="grid gap-1.5 text-sm font-medium">
        资料类型
        <select className="input font-normal" value={kind}
          onChange={event => { setKind(event.currentTarget.value as IndustryChainKind | ''); setPage(1); }}>
          <option value="">全部类型</option>
          {kinds.map(key => <option key={key} value={key}>{industryChainKinds[key]}</option>)}
        </select>
      </label>
      <button type="button" className="btn-outline min-h-11 justify-self-start"
        onClick={() => { setQuery(''); setKind(''); setPage(1); }}>清除筛选</button>
    </div>
    <div className="flex flex-wrap items-baseline justify-between gap-2 py-4">
      <h2 id="industry-chain-results-title" className="m-0 text-xl font-semibold">资料目录</h2>
      <p className="m-0 text-sm text-sub" role="status">
        {matches.length.toLocaleString('zh-CN')} 条资料{pageCount > 1 && ` · 第 ${page} / ${pageCount} 页`}
      </p>
    </div>
    {visibleRecords.length > 0 ? <ul className="m-0 list-none border-t border-line p-0">
      {visibleRecords.map(record => {
        const status = industryChainStatusLabel(record.status);
        return <li key={record.id} className="border-b border-line py-4">
          <article>
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-sub">
              <span className="font-medium text-brand-dark">{industryChainKinds[record.kind]}</span>
              {status && <span>{status}</span>}
              {record.region && <span>{record.region}</span>}
            </div>
            <h3 className="mb-0 mt-1 break-words text-base font-semibold leading-relaxed">
              <Link className="underlink" href={industryChainRecordHref(record.id)} prefetch={false}>{record.name}</Link>
            </h3>
            <p className="mb-0 mt-1 break-words text-sm text-sub">
              <span>来源 {record.sourceNames.join('、')}</span>
              {record.publishedAt && <> · 发布日期 <time dateTime={record.publishedAt}>{record.publishedAt}</time></>}
            </p>
          </article>
        </li>;
      })}
    </ul> : <p className="m-0 border-y border-line py-6 text-body">没有找到符合条件的资料。可更换关键词或清除筛选。</p>}
    {pageCount > 1 && <nav aria-label="产业链资料分页" className="mt-4 flex flex-wrap gap-2">
      <button type="button" className="btn-outline min-h-11 disabled:cursor-not-allowed disabled:opacity-50"
        disabled={page === 1} onClick={() => setPage(page - 1)}>上一页</button>
      <button type="button" className="btn-outline min-h-11 disabled:cursor-not-allowed disabled:opacity-50"
        disabled={page === pageCount} onClick={() => setPage(page + 1)}>下一页</button>
    </nav>}
  </section>;
}
