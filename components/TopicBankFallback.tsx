import Link from 'next/link';
import type { TopicBankManifest } from '@/lib/topic-bank-types';
import { sitePath } from '@/lib/site-path';

export function TopicBankFallback({ manifest }: { manifest: TopicBankManifest }) {
  return <div className="topic-bank-directory grid gap-4">
    <nav aria-label="选题分类" className="topic-category-nav flex min-w-0 gap-2 overflow-x-auto border-b border-line">
      {manifest.categories.map((category, index) => <Link key={category.key} href={index === 0 ? '/xuanti/' : `/xuanti/?category=${category.key}`}
        aria-current={index === 0 ? 'page' : undefined}
        className={'flex min-h-11 shrink-0 items-center gap-2 border-b-2 px-3 text-sm no-underline ' + (index === 0 ? 'border-brand font-semibold text-brand-ink' : 'border-transparent text-body')}>
        {category.label}<span className="text-[12px] text-sub">{category.count.toLocaleString('zh-CN')}</span>
      </Link>)}
    </nav>
    <section aria-labelledby="topic-bank-search-title" className="topic-search-band grid gap-2 border-b border-line pb-4">
      <div><h2 id="topic-bank-search-title" className="m-0 text-base">在当前分类中查找</h2><p className="m-0 mt-1 text-sm text-sub">可按标题、问题、专题和地区搜索</p></div>
      <form action={sitePath('/xuanti/')} method="get" role="search" aria-label="按当前分类搜索选题" className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
        <label className="sr-only" htmlFor="topic-query">搜索选题</label><input id="topic-query" name="q" type="search" maxLength={100} className="field" placeholder="输入选题标题、用户问题或地区" />
        <button type="submit" className="btn-primary">搜索</button>
      </form>
    </section>
    <section aria-labelledby="topic-bank-results-title" aria-busy="true">
      <div className="results-heading">
        <div><p className="m-0 text-[13px] text-sub">{manifest.categories[0]?.label}</p><h2 id="topic-bank-results-title" className="m-0 text-lg">选题列表</h2></div>
      </div>
      <p className="py-8 text-center text-sub" role="status">正在读取选题数据……</p>
    </section>
  </div>;
}
