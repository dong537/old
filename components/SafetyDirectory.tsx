'use client';

import { useSearchParams } from 'next/navigation';
import { useMemo } from 'react';
import { DirectoryPager } from '@/components/DirectoryUi';
import { DirectoryNavigation } from './DirectoryNavigation';
import type { PolicyDirectoryItem } from '@/lib/policy-directory';
import { officialSafetyLink, querySafetyDirectory } from '@/lib/safety-directory';
import { sitePath } from '@/lib/site-path';

function formatDate(value?: string) {
  return value?.slice(0, 10) ?? '';
}

function hrefFor(q: string, page = 1) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (page > 1) params.set('page', String(page));
  const query = params.toString();
  return `/anquan/${query ? `?${query}` : ''}`;
}

export function SafetyDirectory({ items }: { items: PolicyDirectoryItem[] }) {
  const searchParams = useSearchParams();
  const result = useMemo(() => querySafetyDirectory(items, {
    q: searchParams.get('q') ?? undefined,
    page: searchParams.get('page') ?? undefined,
  }, 10), [items, searchParams]);

  return <DirectoryNavigation committedQuery={searchParams.toString()}>
    <section className="safety-search" aria-labelledby="safety-search-title">
      <div><p>安全资料检索</p><h2 id="safety-search-title">按资料标题查找</h2></div>
      <form action={sitePath('/anquan/')} method="get" role="search" aria-label="搜索安全教育资料标题" data-search-focus-results>
        <label className="sr-only" htmlFor="safety-keyword">安全教育资料关键词</label>
        <input key={result.q} id="safety-keyword" name="q" type="search" defaultValue={result.q} maxLength={80} placeholder="输入标题关键词，如：消防 演练" />
        <button type="submit">查询</button>
      </form>
    </section>

    <section data-directory-results className="flex min-w-0 flex-col gap-4" aria-label="安全教育资料查询结果"><div className="safety-results-head">
      <div><p>养老机构安全教育</p><h2>公开资料目录</h2></div>
      <p role="status">找到 <strong>{result.total}</strong> 条资料</p>
    </div>

    {result.q && <div className="policy-current-filter">
      <span>当前关键词：<strong>{result.q}</strong></span>
      <a href={sitePath("/anquan/")} data-search-focus-results>清除关键词</a>
    </div>}

    {result.total === 0 ? <div className="policy-empty" role="status">
      <h2>没有找到匹配资料</h2><p>只检索资料标题，请改用更短的标题关键词。</p>
    </div> : <ol className="safety-directory-list" aria-label="安全教育内容列表" start={(result.page - 1) * 10 + 1}>
      {result.items.map((item, index) => {
        const official = officialSafetyLink(item);
        return <li key={item.id}>
          <span className="safety-index" aria-hidden="true">{String((result.page - 1) * 10 + index + 1).padStart(2, '0')}</span>
          <article>
            <p>消防安全宣传资料</p>
            <h2>{item.title}</h2>
            <div>{item.releaseTime ? <time dateTime={formatDate(item.releaseTime)}>{formatDate(item.releaseTime)}</time> : <span>日期未标明</span>}<span>{official.exact ? '官方视频资料' : '官方栏目资料'}</span></div>
          </article>
          <a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a>
        </li>;
      })}
    </ol>}

    <DirectoryPager
      page={result.page}
      pageCount={result.pageCount}
      hrefFor={(page) => hrefFor(result.q, page)}
      label="安全教育资料分页"
      hint={`共 ${result.total} 条`}
    />
    </section>
  </DirectoryNavigation>;
}
