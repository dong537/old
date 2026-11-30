'use client';

import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import type { EnterpriseArticleIndex, EnterpriseArticleManifest } from '@/lib/enterprise-article-types';
import {
  enterpriseArticleHref, enterpriseArticleListHref, findEnterpriseArticleCity,
  loadEnterpriseArticleIndex, loadEnterpriseArticleManifest, searchEnterpriseArticles,
  type EnterpriseArticleSearchParams,
} from '@/lib/enterprise-article-search';
import { sitePath } from '@/lib/site-path';
import { DirectoryPager, ListSkeleton } from './DirectoryUi';

type DirectoryState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: EnterpriseArticleManifest; index: EnterpriseArticleIndex | null; locationKey: string };

export function EnterpriseArticleDirectoryContent({ manifest, index, query }: {
  manifest: EnterpriseArticleManifest; index: EnterpriseArticleIndex | null; query: EnterpriseArticleSearchParams;
}) {
  const selectedProvince = manifest.provinces.find(item => item.slug === query.province);
  const selectedCity = selectedProvince?.cities.find(item => item.slug === query.city);
  const [draftProvince, setDraftProvince] = useState(selectedProvince?.slug ?? '');
  const draftCities = manifest.provinces.find(item => item.slug === draftProvince)?.cities ?? [];
  const invalidLocation = Boolean((query.province && !selectedProvince) || (query.city && !selectedCity));
  const result = selectedCity && index && !invalidLocation ? searchEnterpriseArticles(index, query) : null;
  const filterRef = useRef<HTMLDetailsElement>(null);
  const hasResult = Boolean(result);
  useEffect(() => {
    const filter = filterRef.current;
    if (!filter) return;
    const mobile = window.matchMedia('(max-width: 1023px)');
    const sync = () => { filter.open = !hasResult || !mobile.matches; };
    sync();
    mobile.addEventListener('change', sync);
    return () => mobile.removeEventListener('change', sync);
  }, [hasResult]);
  const cityHref = enterpriseArticleListHref({ province: query.province, city: query.city });
  const returnTo = enterpriseArticleListHref({ province: query.province, city: query.city, q: result?.q, page: result?.page });
  return <div className="directory-workspace">
    <aside className="directory-sidebar" aria-label="文章查找条件">
      <details ref={filterRef} open className="filter-panel">
        <summary className="cursor-pointer text-[16px] font-semibold text-ink">查找条件</summary>
        <div className="mt-4 flex flex-col gap-4 border-t border-hair pt-4">
          <form action={sitePath('/quanguo/zhuti/wenzhang/')} method="get" aria-label="选择文章省份和城市" className="flex flex-col gap-3">
            <div className="flex min-w-0 flex-col gap-1"><label htmlFor="article-province" className="text-[13px] font-semibold">省级地区</label><select id="article-province" name="province" value={draftProvince} onChange={event => setDraftProvince(event.target.value)} required className="input"><option value="">选择省份</option>{manifest.provinces.map(province => <option key={province.slug} value={province.slug}>{province.name}（{province.count.toLocaleString('zh-CN')} 篇）</option>)}</select></div>
            <div className="flex min-w-0 flex-col gap-1"><label htmlFor="article-city" className="text-[13px] font-semibold">城市</label><select key={draftProvince} id="article-city" name="city" defaultValue={draftProvince === selectedProvince?.slug ? selectedCity?.slug ?? '' : ''} required disabled={!draftProvince} className="input disabled:bg-page disabled:text-sub"><option value="">选择城市</option>{draftCities.map(city => <option key={city.slug} value={city.slug}>{city.name}（{city.count.toLocaleString('zh-CN')} 篇）</option>)}</select></div>
            {query.q && <input type="hidden" name="q" value={query.q} />}
            <button type="submit" className="btn-primary w-full">查看文章</button>
          </form>
          {result && <form key={[query.province, query.city, result.q].join('|')} action={sitePath('/quanguo/zhuti/wenzhang/')} method="get" role="search" aria-label="检索企业资料文章" className="flex flex-col gap-3 border-t border-hair pt-4">
            <input type="hidden" name="province" value={query.province} /><input type="hidden" name="city" value={query.city} />
            <div className="flex min-w-0 flex-col gap-1"><label htmlFor="article-q" className="text-[13px] font-semibold">企业名称关键词</label><input id="article-q" name="q" type="search" defaultValue={result.q} maxLength={80} placeholder="输入企业名称" className="input" /></div>
            <button type="submit" className="btn-primary w-full">检索文章</button>
          </form>}
        </div>
      </details>
      <a href={sitePath('/quanguo/zhuti/')} className="inline-flex min-h-11 items-center py-2 text-sm font-semibold text-brand">← 全国登记主体候选</a>
    </aside>
    <div className="directory-results">
      <div className="notice"><p className="m-0">来源快照日期：<time dateTime={manifest.exportedAt}>{manifest.exportedAt}</time>。本文集由本站资料整理，不代表专家审核或实地探访；登记状态、经营范围和主体类型不能确认当前养老服务、备案或具体场所的运营关系。</p></div>
      {invalidLocation && <div className="notice" role="alert">省市参数无效，请重新选择省份和城市。<a href={sitePath('/quanguo/zhuti/wenzhang/')} className="underlink ml-2">清除地区条件</a></div>}
      {!result && !invalidLocation && <div className="border-y border-line py-6"><h2 className="m-0 text-lg font-semibold">选择省份和城市</h2><p className="mb-0 mt-2 text-sm leading-6 text-body">本批 {manifest.total.toLocaleString('zh-CN')} 篇登记资料说明，依据 {manifest.sourceFiles.length} 份跨省导出快照中的有效信用代码记录整理；不含广东独立快照，也不代表养老机构数量。</p></div>}
      {result && <>
        {result.q && <p className="m-0 text-[13px] text-sub">当前关键词：{result.q} · <a href={sitePath(cityHref)} className="underlink">清除搜索条件</a></p>}
        {result.issues.length > 0 && <div className="notice" role="status">{result.issues.join(' ')}</div>}
        <div className="results-heading"><p className="m-0 text-[15px]" role="status" aria-live="polite">{selectedProvince?.name} · {selectedCity?.name} · 匹配 <b>{result.total.toLocaleString('zh-CN')}</b> 篇资料文章</p><span className="text-[13px] text-sub">按来源行顺序展示</span></div>
        {result.total === 0 ? <div className="border-y border-line py-8 text-center"><h2 className="m-0 text-lg font-semibold">没有找到资料文章</h2><p className="mt-2 text-sm text-body">缩短企业名称关键词后重试。</p><a href={sitePath(cityHref)} className="inline-flex min-h-11 items-center font-semibold text-brand">查看当前城市全部文章 →</a></div> :
          <ul className="m-0 flex list-none flex-col gap-3 p-0" aria-label="企业资料文章列表">{result.items.map(record => {
            const source = manifest.sourceFiles.find(item => item.id === record.sourceId);
            const href = sitePath(enterpriseArticleHref(query.province!, query.city!, record.id, returnTo));
            return <li key={record.id} className="min-w-0"><article className="record-card"><div className="px-5 py-4 sm:py-5"><h2 className="m-0 break-words text-[18px] font-semibold leading-7"><a href={href} className="text-ink no-underline hover:text-brand">{record.title}</a></h2><p className="mb-0 mt-2 break-words text-sm leading-6 text-body">{record.summary}</p></div><footer className="record-evidence" aria-label="文章来源与日期"><span className="min-w-0 break-words">{source?.filename} · 原始文件第 {record.rowNumber} 行 · 来源快照 <time dateTime={manifest.exportedAt}>{manifest.exportedAt}</time></span><a href={href} className="inline-flex min-h-11 items-center font-semibold">阅读全文 →</a></footer></article></li>;
          })}</ul>}
        {result.total > 0 && <DirectoryPager label="企业资料文章分页" page={result.page} pageCount={result.pageCount} hint="每页 20 篇" hrefFor={page => sitePath(enterpriseArticleListHref({ province: query.province, city: query.city, q: result.q, page }))} />}
      </>}
      <div className="border-t border-line pt-4 text-[13px] leading-6 text-sub"><p className="m-0">来源：企查查高级搜索导出快照 · {manifest.sourceRowCount.toLocaleString('zh-CN')} 行原始记录。缺少有效信用代码的记录继续保留在登记主体候选库，本批未据此生成文章。</p><a href={sitePath('/data/enterprise-articles/manifest.v1.json')} className="underlink mt-2 inline-flex min-h-11 items-center">查看文章快照清单 →</a></div>
    </div>
  </div>;
}

export function EnterpriseArticleDirectoryView() {
  const params = useSearchParams();
  const province = params.get('province') ?? '';
  const city = params.get('city') ?? '';
  const query: EnterpriseArticleSearchParams = { province, city, q: params.get('q') ?? '', page: params.get('page') ?? '1' };
  const locationKey = province + ':' + city;
  const [state, setState] = useState<DirectoryState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState({ status: 'loading' });
    const load = async () => {
      const manifest = await loadEnterpriseArticleManifest(controller.signal);
      const location = findEnterpriseArticleCity(manifest, province, city);
      const index = location ? await loadEnterpriseArticleIndex(manifest, province, city, controller.signal) : null;
      if (!controller.signal.aborted) setState({ status: 'ready', manifest, index, locationKey });
    };
    void load().catch(error => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : '企业资料文章列表读取失败。' });
    });
    return () => controller.abort();
  }, [province, city, locationKey, attempt]);
  if (state.status === 'loading' || (state.status === 'ready' && state.locationKey !== locationKey)) return <ListSkeleton label="正在加载企业资料文章列表…" />;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath('/quanguo/zhuti/wenzhang/')} className="underlink ml-4">返回地区选择</a></div>;
  return <EnterpriseArticleDirectoryContent key={locationKey} manifest={state.manifest} index={state.index} query={query} />;
}
