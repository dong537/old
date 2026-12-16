import Link from 'next/link';
import { officialPolicyLink, queryPolicyDirectory, type PolicyDirectoryItem, type PolicyDirectoryType } from '@/lib/policy-directory';
import { sectionLabel } from '@/lib/policy-content-types';
import { sitePath } from '@/lib/site-path';

const categories: { type: PolicyDirectoryType; label: string }[] = [
  { type: 'zhengce', label: '政策文件' },
  { type: 'fagui', label: '法律法规' },
  { type: 'biaozhun', label: '标准规范' },
  { type: 'zixun', label: '资讯动态' },
  { type: 'all', label: '全部资料' },
];

function categoryHref(type: PolicyDirectoryType): string {
  return type === 'zhengce' ? '/zhengce/' : `/zhengce/?type=${type}`;
}

export function PolicyDirectoryFallback({
  items,
  counts,
}: {
  items: PolicyDirectoryItem[];
  counts: Partial<Record<PolicyDirectoryType, number>>;
}) {
  const result = queryPolicyDirectory(items, { type: 'zhengce' }, 10);

  return <div className="policy-directory-fallback policy-directory-workspace">
    <div className="policy-directory-tools">
      <nav className="policy-category-nav" aria-label="政策咨询分类">
        {categories.map(({ type, label }) => <Link key={type} href={sitePath(categoryHref(type))}
          aria-current={type === 'zhengce' ? 'page' : undefined}>
          {label}<span>{counts[type] ?? 0}</span>
        </Link>)}
      </nav>
      <section className="policy-search-panel" aria-labelledby="policy-fallback-search-title">
        <div><p>资料检索</p><h2 id="policy-fallback-search-title">按标题、文号或发布单位查找</h2></div>
        <form action={sitePath('/zhengce/')} method="get" role="search">
          <label className="sr-only" htmlFor="policy-fallback-keyword">政策关键词</label>
          <input id="policy-fallback-keyword" name="q" type="search" maxLength={80} placeholder="输入政策名称、文号或发布单位" />
          <button type="submit">查询</button>
        </form>
      </section>
    </div>
    <section className="policy-directory-results" aria-label="政策文件目录">
      <div className="policy-results-head">
        <div><p>文件目录</p><h2>政策文件</h2></div>
        <p>找到 <strong>{result.total}</strong> 条真实资料</p>
      </div>
      <ol className="policy-document-list" aria-label="政策文件目录">
        {result.items.map((item) => {
          const official = officialPolicyLink(item);
          const detail = sitePath(`/zhengce/${encodeURIComponent(item.id)}/`);
          return <li key={item.id} className="policy-document-row">
            <div className="policy-document-type"><span className="policy-section-marks"><span>{sectionLabel[item.section]}</span></span></div>
            <article>
              <h2><Link href={detail}>{item.title}</Link></h2>
              {item.excerpt && <p>{item.excerpt}</p>}
              <dl className="policy-row-meta">
                <div><dt>发布单位</dt><dd>{item.source || '来源未标明'}</dd></div>
                <div><dt>文号</dt><dd>{item.docNo || '未标明'}</dd></div>
                <div><dt>发布时间</dt><dd>{item.releaseTime?.slice(0, 10) || '未标明'}</dd></div>
              </dl>
            </article>
            <div className="policy-document-action">
              <a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a>
              <Link href={detail}>阅读本站存档</Link>
            </div>
          </li>;
        })}
      </ol>
    </section>
  </div>;
}
