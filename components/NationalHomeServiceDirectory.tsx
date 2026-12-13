'use client';

import React, { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { DirectoryPager } from './DirectoryUi';
import { DirectoryNavigation } from './DirectoryNavigation';
import { HomeServiceLazyFacts } from './HomeServiceLazyFacts';
import { filterHomeServices, homeServiceListHref, isSuspiciousSourceAddress, type HomeServiceSelection, type NationalHomeServiceCatalog } from '@/lib/national-home-services';
import { mcaOfficialDetailHref, mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { sitePath } from '@/lib/site-path';

function removeFilter(selected: HomeServiceSelection, key: keyof HomeServiceSelection) {
  return sitePath(homeServiceListHref({ ...selected, [key]: '' }));
}

export function NationalHomeServiceContent({ catalog, query }: { catalog: NationalHomeServiceCatalog; query: string }) {
  const result = filterHomeServices(catalog.records, new URLSearchParams(query));
  const [province, setProvince] = useState(result.selected.province);
  const [city, setCity] = useState(result.selected.city);
  const cities = province ? filterHomeServices(catalog.records, new URLSearchParams({ province })).cities : [];
  const returnHref = homeServiceListHref(result.selected, result.page);
  const unknownFilters = [...(province && !result.provinces.includes(province) ? [province] : []), ...(city && !cities.includes(city) ? [city] : []), ...(result.selected.item && !result.projects.includes(result.selected.item) ? [result.selected.item] : [])];
  const active = ([['q', result.selected.q], ['province', result.selected.province], ['city', result.selected.city], ['item', result.selected.item]] as const).filter(([, value]) => value);
  const choice = (selected: boolean) => 'directory-filter-choice' + (selected ? ' is-active' : '');

  return <DirectoryNavigation><div className="home-service-directory flex min-w-0 flex-col gap-7">
    <div className="directory-filter-panel" id="home-service-filter">
      <form action={sitePath('/quanguo/shangmen/')} method="get" role="search" aria-label="筛选上门养老服务" className="directory-filter-form">
        <input type="hidden" name="province" value={province} /><input type="hidden" name="city" value={city} />
        <fieldset><legend>查找上门养老服务</legend><div className="home-service-search"><input id="home-service-q" type="search" name="q" defaultValue={result.selected.q} maxLength={80} className="field" placeholder="输入机构名称、地址或服务项目" /><button type="submit" className="btn-primary">查询服务</button></div></fieldset>
        <fieldset className="directory-filter-row"><legend>省份</legend><div className="directory-filter-options"><button type="button" className={choice(!province)} onClick={() => { setProvince(''); setCity(''); }}>全部</button>{result.provinces.map(value => <button type="button" key={value} className={choice(province === value)} onClick={() => { setProvince(value); setCity(''); }}>{value}</button>)}</div></fieldset>
        <fieldset className="directory-filter-row"><legend>城市</legend><div className="directory-filter-options"><button type="button" className={choice(!city)} disabled={!province} onClick={() => setCity('')}>{province ? '全部' : '请先选择省份'}</button>{cities.map(value => <button type="button" key={value} className={choice(city === value)} onClick={() => setCity(value)}>{value}</button>)}</div></fieldset>
        <details className="directory-more-filters" open={Boolean(result.selected.item)}><summary>更多筛选{result.selected.item ? `：${result.selected.item}` : ''}</summary><div className="home-service-more"><label htmlFor="home-service-item">服务项目</label><select id="home-service-item" name="item" className="field" defaultValue={result.selected.item}><option value="">全部列示项目</option>{result.selected.item && !result.projects.includes(result.selected.item) && <option value={result.selected.item}>{result.selected.item}（当前资料无记录）</option>}{result.projects.map(value => <option key={value}>{value}</option>)}</select><p>只按来源明确列出的上门服务项目筛选，不根据机构名称推断。</p></div></details>
        <div className="directory-filter-actions"><p>机构所在地不等于上门服务范围，服务时间与费用请展开记录核对。</p><button type="submit" className="btn-primary">应用筛选</button><a className="underlink" href={sitePath('/quanguo/shangmen/')}>重置条件</a></div>
      </form>
      <div className="home-service-current" aria-label="当前筛选"><strong>当前筛选</strong>{active.length === 0 ? <span>全部已收录线索</span> : active.map(([key, value]) => <a key={key} href={removeFilter(result.selected, key)} aria-label={`移除筛选 ${value}`}>{value}<span aria-hidden="true"> ×</span></a>)}</div>
    </div>

    {unknownFilters.length > 0 && <p className="notice m-0 text-sm" role="status">已保留链接中的筛选条件：{unknownFilters.join('、')}。当前资料无对应记录，可调整筛选或重置条件。</p>}
    <section id="home-service-results" className="min-w-0" aria-labelledby="home-service-results-title">
      <div className="home-service-result-heading"><div><h2 id="home-service-results-title">上门养老服务线索</h2><p>来源为全国养老服务信息平台公开快照，不代表当前可预约。</p></div><p role="status">匹配 <strong>{result.total.toLocaleString('zh-CN')}</strong> 家 · 第 {result.page}/{result.pageCount} 页</p></div>
      {result.total === 0 ? <div className="home-service-empty"><h3>没有符合条件的记录</h3><p>试着缩短关键词或调整地区。未收录不代表当地没有上门服务。</p><a className="btn-outline" href={sitePath('/quanguo/shangmen/')}>重置条件</a></div> : <ul aria-label="上门养老服务线索" className="home-service-list">
        {result.items.map(record => {
          const detailHref = sitePath(mcaPublicDetailHref(record.id) + '?from=' + encodeURIComponent(returnHref) + '#mca-public-service');
          const suspicious = isSuspiciousSourceAddress(record.address);
          return <li key={record.id}><article className="home-service-record"><div className="home-service-record-main"><div className="home-service-record-place"><span>{record.province}</span><strong>{record.city || '地区未细分'}</strong></div><div className="home-service-record-copy"><h3><a href={detailHref}>{record.name}</a></h3><p className="home-service-area">{record.area}</p><p className="home-service-address"><span>来源地址</span>{record.address ?? '来源未提供'}{suspicious && <em>来源地址疑似异常</em>}</p><dl><dt>公开服务项目</dt><dd>{record.projects.length ? record.projects.join('、') : '来源未列出具体项目，请向机构核对'}</dd><dt>收录依据</dt><dd>{record.categories.length ? record.categories.join('、') : '上门服务项目栏有记录'}</dd></dl><HomeServiceLazyFacts id={record.id} /></div></div><footer><span>{record.collectorStatus === 'stale' ? '采集状态待刷新 · ' : ''}采集器本地时间 {record.updatedAtLocal}（时区未注明）</span><span><a href={detailHref}>查看服务与联系信息 →</a><a href={mcaOfficialDetailHref(record.id)} target="_blank" rel="noopener noreferrer">官网原页 ↗</a></span></footer></article></li>;
        })}
      </ul>}
    </section>
    <DirectoryPager label="上门服务分页" page={result.page} pageCount={result.pageCount} hrefFor={page => sitePath(homeServiceListHref(result.selected, page))} />
    <section className="home-service-method" aria-labelledby="home-service-method-title"><div><p>数据来源与口径</p><h2 id="home-service-method-title">每条线索都可返回原始来源核对</h2></div><div><p>资料快照日期 <time dateTime={catalog.exportDate}>{catalog.exportDate}</time>。只收录“服务类别”明示上门／居家，或“上门服务项目”有内容的机构；共 {catalog.records.length.toLocaleString('zh-CN')} 家、覆盖 {catalog.provinces.length} 个省级地区。</p><p>未根据名称、标签或零元收费推断服务能力；缺失费用不代表免费。使用前请核对服务地址、人员、项目、价格和合同。</p><nav aria-label="相关资料"><a href={sitePath('/quanguo/changhuxian/')}>长护险指南 →</a><a href={sitePath('/guangzhou/shangmen/')}>广州历史公示记录 →</a><a href={sitePath('/quanguo/pingtai/')}>全部机构资料 →</a></nav></div></section>
  </div></DirectoryNavigation>;
}

export function NationalHomeServiceDirectory({ catalog }: { catalog: NationalHomeServiceCatalog }) {
  const searchParams = useSearchParams();
  return <NationalHomeServiceContent key={searchParams.toString()} catalog={catalog} query={searchParams.toString()} />;
}
