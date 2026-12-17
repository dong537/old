import type { PolicyDirectoryItem } from '@/lib/policy-directory';
import { querySafetyDirectory, officialSafetyLink } from '@/lib/safety-directory';
import { sitePath } from '@/lib/site-path';

export function SafetyDirectoryFallback({ items }: { items: PolicyDirectoryItem[] }) {
  const result = querySafetyDirectory(items, {}, 10);

  return <div className="safety-directory-fallback">
    <section className="safety-search" aria-labelledby="safety-fallback-search-title">
      <div><p>安全资料检索</p><h2 id="safety-fallback-search-title">按资料标题查找</h2></div>
      <form action={sitePath('/anquan/')} method="get" role="search" aria-label="搜索安全教育资料标题">
        <label className="sr-only" htmlFor="safety-fallback-keyword">安全教育资料关键词</label>
        <input id="safety-fallback-keyword" name="q" type="search" maxLength={80} placeholder="输入标题关键词，如：消防 演练" />
        <button type="submit">查询</button>
      </form>
    </section>
    <div className="safety-results-head">
      <div><p>养老机构安全教育</p><h2>公开资料目录</h2></div>
      <p>找到 <strong>{result.total}</strong> 条资料</p>
    </div>
    <ol className="safety-directory-list" aria-label="安全教育内容列表">
      {result.items.map((item, index) => {
        const official = officialSafetyLink(item);
        return <li key={item.id}>
          <span className="safety-index" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
          <article>
            <p>消防安全宣传资料</p>
            <h2>{item.title}</h2>
            <div><span>{item.releaseTime?.slice(0, 10) || '日期未标明'}</span><span>{official.exact ? '官方视频资料' : '官方栏目资料'}</span></div>
          </article>
          <a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a>
        </li>;
      })}
    </ol>
  </div>;
}
