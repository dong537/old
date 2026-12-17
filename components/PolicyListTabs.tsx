'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useMemo } from 'react';
import { DirectoryPager } from '@/components/DirectoryUi';
import { DirectoryNavigation } from '@/components/DirectoryNavigation';
import {
  officialPolicyLink,
  queryPolicyDirectory,
  sourceLooksSuspicious,
  type PolicyDirectoryItem,
  type PolicyDirectoryType,
} from '@/lib/policy-directory';
import { sectionLabel } from '@/lib/policy-content-types';
import { sitePath } from '@/lib/site-path';

const tabs: { key: PolicyDirectoryType; label: string }[] = [
  { key: 'zhengce', label: '政策文件' },
  { key: 'fagui', label: '法律法规' },
  { key: 'biaozhun', label: '标准规范' },
  { key: 'zixun', label: '资讯动态' },
  { key: 'all', label: '全部资料' },
];

export function PolicyDirectoryHeading({ readCurrentType = false }: { readCurrentType?: boolean }) {
  return readCurrentType ? <CurrentPolicyDirectoryHeading /> : <PolicyHeading news={false} />;
}

function CurrentPolicyDirectoryHeading() {
  const params = useSearchParams();
  return <PolicyHeading news={params.get('type') === 'zixun'} />;
}

function PolicyHeading({ news }: { news: boolean }) {
  const title = news ? '官方资讯动态' : '政策与规范';
  return <>
    <nav className="policy-breadcrumb" aria-label="面包屑">
      <Link href="/">首页</Link><span aria-hidden="true">/</span><strong aria-current="page">{title}</strong>
    </nav>
    <header className="policy-page-head">
      <div>
        <h1>{title}</h1>
        <span>{news ? '浏览养老服务领域的官方公开消息。' : '查阅养老政策、法律法规和标准规范。'}</span>
      </div>
      <Link href={news ? '/zhengce/' : '/zhengce/?type=zixun'}>{news ? '查看政策与规范' : '查看官方动态'}</Link>
    </header>
  </>;
}
function formatDate(value?: string) {
  return value?.slice(0, 10) ?? '';
}

function directoryHref(type: PolicyDirectoryType, q = '', page = 1) {
  const params = new URLSearchParams();
  if (type !== 'zhengce') params.set('type', type);
  if (q) params.set('q', q);
  if (page > 1) params.set('page', String(page));
  const query = params.toString();
  return `/zhengce/${query ? `?${query}` : ''}`;
}

function detailHref(item: PolicyDirectoryItem, returnHref: string) {
  return `/zhengce/${encodeURIComponent(item.id)}/?from=${encodeURIComponent(returnHref)}`;
}

function SectionMarks({ sections }: { sections: PolicyDirectoryItem['sections'] }) {
  return <span className="policy-section-marks" aria-label={`收录栏目：${sections.map((key) => sectionLabel[key]).join('、')}`}>
    {sections.map((key) => <span key={key}>{sectionLabel[key]}</span>)}
  </span>;
}

function ResultMeta({ item }: { item: PolicyDirectoryItem }) {
  return <dl className="policy-row-meta">
    <div><dt>发布单位</dt><dd>{item.source || '来源未标明'}{sourceLooksSuspicious(item.source) && <em>来源字段疑似异常，请核对原文</em>}</dd></div>
    <div><dt>文号</dt><dd>{item.docNo || '未标明'}</dd></div>
    <div><dt>发布时间</dt><dd>{item.releaseTime ? <time dateTime={formatDate(item.releaseTime)}>{formatDate(item.releaseTime)}</time> : '未标明'}</dd></div>
  </dl>;
}

function PolicyRows({ items, returnHref }: { items: PolicyDirectoryItem[]; returnHref: string }) {
  return <ol className="policy-document-list" aria-label="政策法规与标准资料列表">
    {items.map((item) => {
      const official = officialPolicyLink(item);
      return <li key={`${item.section}-${item.id}`} className="policy-document-row">
        <div className="policy-document-type"><SectionMarks sections={item.sections} /></div>
        <article>
          <h2><Link href={detailHref(item, returnHref)}>{item.title}</Link></h2>
          {item.excerpt && <p>{item.excerpt}</p>}
          <ResultMeta item={item} />
        </article>
        <div className="policy-document-action">
          <a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a>
          <Link href={detailHref(item, returnHref)}>阅读本站存档</Link>
        </div>
      </li>;
    })}
  </ol>;
}

function NewsFeature({ items, returnHref }: { items: PolicyDirectoryItem[]; returnHref: string }) {
  const [lead, ...rest] = items;
  const secondary = rest.slice(0, 2);
  const ordinary = rest.slice(2);
  if (!lead) return null;
  return <div className="news-directory">
    <section className="news-feature" aria-labelledby="news-feature-title">
      <p className="news-feature-kicker">最新动态</p>
      <h2 id="news-feature-title"><Link href={detailHref(lead, returnHref)}>{lead.title}</Link></h2>
      {lead.excerpt && <p>{lead.excerpt}</p>}
      <div><span>{lead.source || '来源未标明'}</span>{lead.releaseTime && <time dateTime={formatDate(lead.releaseTime)}>{formatDate(lead.releaseTime)}</time>}</div>
    </section>
    {secondary.length > 0 && <section className="news-secondary" aria-label="近期资讯">
      {secondary.map((item) => <article key={item.id}>
        <p>{item.releaseTime ? <time dateTime={formatDate(item.releaseTime)}>{formatDate(item.releaseTime)}</time> : '日期未标明'}</p>
        <h2><Link href={detailHref(item, returnHref)}>{item.title}</Link></h2>
        {item.excerpt && <p>{item.excerpt}</p>}
        <span>{item.source || '来源未标明'}</span>
      </article>)}
    </section>}
    {ordinary.length > 0 && <section className="news-ordinary" aria-labelledby="news-list-title">
      <h2 id="news-list-title">更多资讯</h2>
      <ol>{ordinary.map((item) => <li key={item.id}>
        <div><h3><Link href={detailHref(item, returnHref)}>{item.title}</Link></h3><p>{item.source || '来源未标明'}</p></div>
        <time dateTime={formatDate(item.releaseTime)}>{formatDate(item.releaseTime) || '日期未标明'}</time>
      </li>)}</ol>
    </section>}
  </div>;
}

export function PolicyListTabs({
  items,
  counts,
}: {
  items: PolicyDirectoryItem[];
  counts: Partial<Record<PolicyDirectoryType, number>>;
}) {
  const searchParams = useSearchParams();
  const query = useMemo(() => ({
    type: searchParams.get('type') ?? undefined,
    q: searchParams.get('q') ?? undefined,
    page: searchParams.get('page') ?? undefined,
  }), [searchParams]);
  const result = useMemo(() => queryPolicyDirectory(items, query, 10), [items, query]);
  const returnHref = directoryHref(result.type, result.q, result.page);
  const isEditorialNews = result.type === 'zixun' && !result.q && result.page === 1;

  return <DirectoryNavigation committedQuery={searchParams.toString()}><div className="policy-directory-workspace">
    <div className="policy-directory-tools">
      <nav className="policy-category-nav" aria-label="政策咨询分类">
        {tabs.filter(tab => result.type === 'zixun' ? tab.key === 'zixun' : tab.key !== 'zixun' && tab.key !== 'all').map((tab) => <Link
          key={tab.key}
          href={directoryHref(tab.key, result.q)}
          aria-current={result.type === tab.key ? 'page' : undefined}
        >
          {tab.label}<span>{counts[tab.key] ?? 0}</span>
        </Link>)}
      </nav>

      <section className="policy-search-panel" aria-labelledby="policy-search-title">
        <div>
          <p>资料检索</p>
          <h2 id="policy-search-title">按标题、文号或发布单位查找</h2>
        </div>
        <form action={sitePath('/zhengce/')} method="get" role="search" aria-label="搜索当前政策分类" data-search-focus-results>
          {result.type !== 'zhengce' && <input type="hidden" name="type" value={result.type} />}
          <label className="sr-only" htmlFor="policy-keyword">关键词</label>
          <input key={result.type + ":" + result.q} id="policy-keyword" name="q" type="search" defaultValue={result.q} maxLength={80} placeholder="输入政策名称、文号或发布单位" />
          <button type="submit">查询</button>
        </form>
      </section>
    </div>

    <section data-directory-results className="policy-directory-results" aria-label="政策资讯查询结果">
      <div className="policy-results-head">
        <div>
          <p>{result.type === 'zixun' ? '资讯动态' : '文件目录'}</p>
          <h2>{tabs.find((tab) => tab.key === result.type)?.label}</h2>
        </div>
        <p role="status">找到 <strong>{result.total}</strong> 条真实资料</p>
      </div>

      {result.q && <div className="policy-current-filter">
        <span>当前关键词：<strong>{result.q}</strong></span>
        <a href={sitePath(directoryHref(result.type))} data-search-focus-results>清除关键词</a>
      </div>}

      {result.total === 0 ? <div className="policy-empty" role="status">
        <h2>没有找到匹配资料</h2>
        <p>请缩短关键词，或改用标题中的核心词、文号、发布单位再次查询。</p>
        {!result.q && <Link href={directoryHref(result.type)}>重置当前检索</Link>}
      </div> : isEditorialNews
        ? <NewsFeature items={result.items} returnHref={returnHref} />
        : <PolicyRows items={result.items} returnHref={returnHref} />}

      <DirectoryPager
        page={result.page}
        pageCount={result.pageCount}
        hrefFor={(page) => sitePath(directoryHref(result.type, result.q, page))}
        label={`${tabs.find((tab) => tab.key === result.type)?.label}分页`}
        hint={`共 ${result.total} 条`}
      />
    </section>
  </div></DirectoryNavigation>;
}
