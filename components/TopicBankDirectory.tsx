'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';
import { DirectoryPager } from '@/components/DirectoryUi';
import { DirectoryNavigation } from '@/components/DirectoryNavigation';
import {
  isTopicBankShard,
  queryTopicBank,
  topicBankCategory,
  topicBankDataPath,
  type TopicBankManifest,
  type TopicBankRecord,
} from '@/lib/topic-bank';
import type { TopicBankShard } from '@/lib/topic-bank-types';
import { sitePath } from '@/lib/site-path';

type LoadedCategories = Partial<Record<TopicBankManifest['categories'][number]['key'], TopicBankRecord[]>>;

function directoryHref(category: string, query: { q?: string; page?: number }): string {
  const params = new URLSearchParams();
  if (category !== 'general-knowledge') params.set('category', category);
  if (query.q) params.set('q', query.q);
  if (query.page && query.page > 1) params.set('page', String(query.page));
  const search = params.toString();
  return `/xuanti/${search ? `?${search}` : ''}`;
}

function TopicRecord({ record, categoryLabel }: { record: TopicBankRecord; categoryLabel: string }) {
  const region = [record.province, record.city, record.district].filter(Boolean).join(' / ');
  return <li className="topic-result-card">
    <article>
      <p className="topic-result-category">{categoryLabel}</p>
      <h3>{record.title}</h3>
      {record.question && <p className="topic-result-question">{record.question}</p>}
      {(record.topic || region) && <dl className="topic-result-meta">
        {record.topic && <div><dt>专题</dt><dd>{record.topic}</dd></div>}
        {region && <div><dt>地区</dt><dd>{region}</dd></div>}
      </dl>}
    </article>
  </li>;
}

export function TopicBankDirectory({
  manifest,
  initialRecords,
}: {
  manifest: TopicBankManifest;
  initialRecords: TopicBankRecord[];
}) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const category = topicBankCategory(manifest, searchParams.get('category'));
  const [loaded, setLoaded] = useState<LoadedCategories>(() => ({
    [manifest.categories[0].key]: initialRecords,
  }));
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const [error, setError] = useState<{ categoryKey: string; message: string } | null>(null);
  const categoryRecords = loaded[category.key];
  const records = categoryRecords ?? [];
  const categoryError = error?.categoryKey === category.key ? error.message : null;
  const isLoading = (categoryRecords === undefined && categoryError === null) || loadingKey === category.key;
  const result = useMemo(() => queryTopicBank(records, {
    q: searchParams.get('q') ?? undefined,
    page: searchParams.get('page') ?? undefined,
  }), [records, searchParams]);

  useEffect(() => {
    if (loaded[category.key]) return;
    const controller = new AbortController();
    setLoadingKey(category.key);
    setError(null);
    fetch(sitePath(topicBankDataPath(category)), { signal: controller.signal, headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error(`选题数据加载失败（HTTP ${response.status}）。`);
        const data: unknown = await response.json();
        if (!isTopicBankShard(data) || data.category !== category.key || data.recordCount !== category.count || data.records.length !== category.count) {
          throw new Error('选题数据与目录清单不一致，请稍后重试。');
        }
        setLoaded(current => ({ ...current, [category.key]: (data as TopicBankShard).records }));
      })
      .catch(cause => {
        if (cause instanceof DOMException && cause.name === 'AbortError') return;
        setError({
          categoryKey: category.key,
          message: cause instanceof Error ? cause.message : '选题数据加载失败，请稍后重试。',
        });
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingKey(null);
      });
    return () => controller.abort();
  }, [category, loaded]);

  const currentQuery = {
    q: result.q,
  };

  return <DirectoryNavigation committedQuery={searchParams.toString()}><div className="topic-bank-directory grid min-w-0 gap-4">
    <nav aria-label="选题分类" className="topic-category-nav flex min-w-0 gap-2 overflow-x-auto border-b border-line" tabIndex={0}>
      {manifest.categories.map(item => <Link key={item.key}
        href={directoryHref(item.key, currentQuery)}
        aria-current={item.key === category.key ? 'page' : undefined}
        className={'flex min-h-11 shrink-0 items-center gap-2 border-b-2 px-3 text-sm no-underline ' + (item.key === category.key ? 'border-brand font-semibold text-brand-ink' : 'border-transparent text-body hover:border-brand-line')}>
        {item.label}<span className="text-[12px] text-sub">{item.count.toLocaleString('zh-CN')}</span>
      </Link>)}
    </nav>

    <section className="topic-search-band grid gap-2 border-b border-line pb-4" aria-labelledby="topic-bank-search-title">
      <div><h2 id="topic-bank-search-title" className="m-0 text-base">在当前分类中查找</h2><p className="m-0 mt-1 text-sm text-sub">可按标题、问题、专题和地区搜索</p></div>
      <form action={sitePath('/xuanti/')} method="get" role="search" aria-label="按当前分类搜索选题" data-search-focus-results className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
        {category.key !== 'general-knowledge' && <input type="hidden" name="category" value={category.key} />}
        <label className="sr-only" htmlFor="topic-query">搜索选题</label>
        <input key={category.key + ":" + result.q} id="topic-query" name="q" type="search" defaultValue={result.q} maxLength={100} className="field" placeholder="输入标题、用户问题、专题或地区" />
        <button type="submit" className="btn-primary">搜索</button>
      </form>
    </section>

    <section data-directory-results aria-labelledby="topic-bank-results-title" aria-busy={isLoading}>
      <div className="results-heading">
        <div><p className="m-0 text-[13px] text-sub">{category.label}</p><h2 id="topic-bank-results-title" className="m-0 text-lg">选题列表</h2></div>
        <p className="m-0 text-sm text-sub" role="status">{isLoading ? '正在加载' : `${result.total.toLocaleString('zh-CN')} 条`}</p>
      </div>

      {result.q && <p className="mb-3 mt-2 text-sm text-sub">
        正在筛选：<strong className="text-ink break-words">{result.q}</strong>{' · '}
        <a className="underlink" href={sitePath(directoryHref(category.key, {}))} data-search-focus-results>清除关键词</a>
      </p>}
      {isLoading && records.length === 0 && <p className="py-8 text-center text-sub" role="status">正在加载此分类的选题……</p>}
      {categoryError && <div className="notice mt-4" role="alert"><p className="m-0">{categoryError}</p><button type="button" className="btn-outline btn-sm mt-3" onClick={() => {
        setLoaded(current => { const next = { ...current }; delete next[category.key]; return next; });
        setError(null);
        router.refresh();
      }}>重试</button></div>}
      {!categoryError && !isLoading && result.total === 0 && <div className="py-8 text-center" role="status">
        <h3 className="m-0 text-base">没有找到匹配选题</h3><p className="mb-3 mt-2 text-sm text-sub">缩短关键词或清除筛选条件后再查找。</p>
      </div>}
      {records.length > 0 && result.total > 0 && <ol className="topic-result-list mt-2 list-none p-0" start={(result.page - 1) * 20 + 1}>
        {result.items.map((record, index) => <TopicRecord key={`${result.page}-${index}`} record={record} categoryLabel={category.label} />)}
      </ol>}
      <DirectoryPager page={result.page} pageCount={result.pageCount}
        hrefFor={page => sitePath(directoryHref(category.key, { ...currentQuery, page }))}
        label={`${category.label}分页`} hint={`共 ${result.total.toLocaleString('zh-CN')} 条`} />
    </section>

    <details className="border-t border-line pt-3 text-sm text-sub">
      <summary className="min-h-10 w-fit cursor-pointer py-2 font-medium text-ink">关于这份选题库</summary>
      <p className="mb-2 mt-1">{manifest.description}</p>
      <p className="m-0">内容来自养老服务文章选题工作簿，仅供主题和问题方向参考，不代表平台已有对应文章或机构当前状态。</p>
    </details>
  </div></DirectoryNavigation>;
}
