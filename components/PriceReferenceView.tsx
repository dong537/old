'use client';

import { DirectoryNavigation } from './DirectoryNavigation';
import { CompareToggle, CompareTray } from './McaCompareControls';

import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { DirectoryPager, Empty } from './DirectoryUi';
import { filterPriceReference, priceRangeText, priceReferenceHref, type PriceReferenceDataset, type PriceReferenceRecord } from '@/lib/price-reference';
import { mcaOfficialDetailHref, mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { sitePath } from '@/lib/site-path';

function PriceFilters({ records, params }: { records: readonly PriceReferenceRecord[]; params: URLSearchParams }) {
  const initialProvince = params.get('province') ?? '';
  const initialCity = params.get('city') ?? '';
  const [province, setProvince] = useState(initialProvince);
  const [city, setCity] = useState(initialCity);
  useEffect(() => { setProvince(initialProvince); setCity(initialCity); }, [initialProvince, initialCity]);
  const provinces = [...new Set(records.map(record => record.province))].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  const cities = [...new Set(records.filter(record => !province || record.province === province).map(record => record.city).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b, 'zh-CN'));
  return <form action={sitePath('/quanguo/jiage/')} method="get" className="filter-panel grid gap-4 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)_auto] lg:items-end" role="search" aria-label="筛选机构月费记录" data-search-focus-results>
    <div><label className="label" htmlFor="price-keyword">机构名称或地址</label><input key={params.get("q") ?? ""} id="price-keyword" name="q" type="search" className="input" maxLength={80} defaultValue={params.get('q') ?? ''} placeholder="输入机构名称、区县或地址" /></div>
    <div><label className="label" htmlFor="price-province">省级地区</label><select id="price-province" name="province" className="input" value={province} onChange={event => { setProvince(event.target.value); setCity(''); }}>
      <option value="">已收录地区</option>{initialProvince && !provinces.includes(initialProvince) && <option value={initialProvince}>{initialProvince}（暂无月费记录）</option>}{provinces.map(value => <option key={value} value={value}>{value}</option>)}
    </select></div>
    <div><label className="label" htmlFor="price-city">城市 / 辖区</label><select id="price-city" name="city" className="input" value={city} onChange={event => setCity(event.target.value)}>
      <option value="">全部城市 / 辖区</option>{city && !cities.includes(city) && <option value={city}>{city}（暂无月费记录）</option>}{cities.map(value => <option key={value} value={value}>{value}</option>)}
    </select></div>
    <div className="flex flex-wrap items-center gap-3"><button className="btn-primary" type="submit">查询月费</button><a href={sitePath('/quanguo/jiage/')} className="inline-flex min-h-11 items-center text-sm underline underline-offset-4">清除筛选</a></div>
  </form>;
}

type ComparePaths = Readonly<Record<string, string>>;
export function PriceReferenceContent({ data, query, comparePaths }: { data: PriceReferenceDataset; query: string; comparePaths?: ComparePaths }) {
  const params = new URLSearchParams(query);
  const result = filterPriceReference(data.records, params);
  const returnHref = priceReferenceHref(params, result.page);
  return <DirectoryNavigation committedQuery={query}><div className="flex min-w-0 flex-col gap-5">
    <div className="price-flow-find"><div className="price-flow-label"><span aria-hidden="true">01</span><h2>按地区查月费</h2></div><PriceFilters records={data.records} params={params} /></div>
    {comparePaths && <CompareTray from={returnHref} compact />}
    <section data-directory-results className="flex min-w-0 flex-col gap-5" aria-label="机构月费结果"><div className="results-heading"><h2 className="m-0 text-lg">机构月费明细</h2><p className="m-0 text-sm text-sub" role="status" aria-live="polite">找到 {result.total.toLocaleString('zh-CN')} 条{result.zeroRangeCount > 0 && <> · 其中 {result.zeroRangeCount} 条为来源 0–0 原值</>}</p></div>
    {result.total === 0 ? <Empty><p className="m-0">没有符合条件的月费记录。</p><p className="mb-0 mt-2 text-sm">试试缩短关键词，或<a href={sitePath('/quanguo/jiage/')} className="underlink">清除筛选</a>查看已收录样本。没有记录不代表当地没有机构。</p></Empty> : <>
      <ul className="compact-price-grid compact-directory-grid m-0 list-none p-0">{result.records.map(record => <li key={record.id}><article className="card compact-price-card min-w-0">
        <div className="min-w-0"><h3 className="m-0 text-base leading-7"><a href={sitePath(mcaPublicDetailHref(record.id) + '?' + new URLSearchParams({ from: returnHref }).toString())} className="text-ink no-underline hover:text-brand">{record.name}</a></h3><p className="mb-0 mt-1 text-sm text-sub">{record.region}</p><p className="mb-0 mt-1 text-sm text-body">{record.address ?? '来源未列示详细地址'}</p></div>
        <div className="compact-price-value min-w-0"><p className="mb-1 mt-0 text-xs text-sub">平台列示月总费用</p><p className="m-0 text-lg font-semibold text-brand-ink">{priceRangeText(record.min, record.max)}</p><p className="sr-only">费用组成与适用照护需求请向机构确认。</p></div>
        <div className="compact-price-source min-w-0 text-xs text-sub"><p className="m-0 leading-5">资料快照日期：<time dateTime={record.updatedAt.slice(0, 10)}>{record.updatedAt.slice(0, 10)}</time></p>{record.needsRefresh && <p className="mb-0 mt-1 font-medium text-caution">资料可能需要更新，请优先核对官网。</p>}<div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm"><a href={sitePath(mcaPublicDetailHref(record.id) + '?' + new URLSearchParams({ from: returnHref }).toString())} className="inline-flex min-h-11 items-center">查看详情 →</a><a href={mcaOfficialDetailHref(record.id)} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center">官网原页 ↗</a>{comparePaths?.[record.id] && <CompareToggle pick={{ id: record.id, name: record.name, source: 'csv', detailPath: comparePaths[record.id], observedAt: record.updatedAt }} />}</div></div>
      </article></li>)}</ul>
      <DirectoryPager label="价格参考分页" page={result.page} pageCount={result.pageCount} hrefFor={page => sitePath(priceReferenceHref(params, page))} hint="每页 20 条 · 按来源索引顺序" />
    </>}
    </section>
  </div></DirectoryNavigation>;
}

export function PriceReferenceView({ data, comparePaths }: { data: PriceReferenceDataset; comparePaths?: ComparePaths }) {
  const params = useSearchParams();
  return <PriceReferenceContent data={data} query={params.toString()} comparePaths={comparePaths} />;
}
