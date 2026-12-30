'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { RegionPicker } from './RegionPicker';
import { useSearchParams } from 'next/navigation';
import { DirectoryPager } from './DirectoryUi';
import { DirectoryNavigation } from './DirectoryNavigation';
import { HomeServiceLazyFacts } from './HomeServiceLazyFacts';
import { homeServiceListHref, homeServicePage, isSuspiciousSourceAddress, parseHomeServiceSelection, selectHomeServiceMatches,
  type HomeServiceMatches, type HomeServiceRecord, type HomeServiceSelection, type NationalHomeServiceCatalog } from '@/lib/national-home-services';
import { homeServiceShard, homeServiceShardMatches, loadHomeServiceShard, summarizeHomeServiceDirectory,
  type HomeServiceDirectorySummary } from '@/lib/national-home-services-directory';
import { mcaOfficialDetailHref, mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { sitePath } from '@/lib/site-path';

function removeFilter(selected: HomeServiceSelection, key: keyof HomeServiceSelection, recordsView: boolean) {
  return sitePath(homeServiceListHref({ ...selected, [key]: '', ...(key === 'province' ? {city:''} : {}) },1,recordsView));
}

function serviceParams(query: string, recordsView: boolean): URLSearchParams {
  const params = new URLSearchParams(query);
  if (recordsView && !params.has('province')) params.set('province','北京市');
  return params;
}

function HomeServiceView({ summary, selected, matches, recordsView = false, showPageHeader = false, retry }: {
  summary: HomeServiceDirectorySummary;
  selected: HomeServiceSelection;
  matches: HomeServiceMatches | null;
  recordsView?: boolean;
  showPageHeader?: boolean;
  retry?: () => void;
}) {
  const pageHref='/quanguo/shangmen/';
  const resetHref=pageHref+(recordsView?'?view=records':'');
  const [province, setProvince] = useState(selected.province);
  const [city, setCity] = useState(selected.city);
  const region = summary.regions.find(region => region.name === province);
  const cities = region?.cities ?? [];
  const returnHref = homeServiceListHref(selected, matches?.page ?? 1, recordsView);
  const unknownFilters = [
    ...(province && !region ? [province] : []),
    ...(city && !cities.includes(city) ? [city] : []),
    ...(selected.item && !summary.projects.includes(selected.item) ? [selected.item] : []),
  ];
  const active = (['q', 'province', 'city', 'item'] as const).filter(key => selected[key]);


  return <>
    {showPageHeader && <>
      <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub"><span>当前位置：</span><Link href="/">首页</Link><span aria-hidden="true">›</span><span>养老服务</span><span aria-hidden="true">›</span><span>{recordsView?'全国服务记录':'上门养老服务'}</span></nav>
      <header className="directory-page-heading">
        {!recordsView && <p>全国养老服务信息平台资料快照</p>}
        <h1>{recordsView?'全国服务记录':'全国上门养老服务'}</h1>
        <p>{recordsView?'按地区查看已收录的上门、居家服务线索，不代表在营、可预约或长护险定点资格。':'按地区与公开项目查找服务线索，再核对实际服务范围、时间和费用。'}</p>
        {recordsView && <p><Link href="/guangzhou/shangmen/">另查广州医保历史考核与定点公示 →</Link></p>}
      </header>
    </>}
    <DirectoryNavigation><div className="directory-flow home-service-directory compact-home-service flex min-w-0 flex-col gap-4">
    <div className="directory-filter-panel" id="home-service-filter">
      <form action={sitePath(pageHref)} method="get" role="search" aria-label="筛选上门养老服务" className="directory-filter-form">
        {recordsView && <input type="hidden" name="view" value="records" />}<input type="hidden" name="province" value={province} />
        <fieldset><legend>查找上门养老服务</legend><div className="home-service-search"><input id="home-service-q" type="search" name="q" defaultValue={selected.q} maxLength={80} className="field" placeholder="输入机构名称、地址或服务项目" /><button type="submit" className="btn-primary">查询服务</button></div></fieldset>
        <div className="service-region-fields">
          <RegionPicker id="home-service-province" label="省份" value={province} placeholder="全部省级地区" onChange={next=>{
            setProvince(next);setCity('');
            if(recordsView) window.history.pushState(null,'',sitePath(homeServiceListHref({...selected,province:next,city:''},1,true)));
          }} options={[{value:'',label:'全部省级地区'},...summary.regions.map(({ name }) => ({value:name,label:name}))]} />
          <div><label className="region-picker-label" htmlFor="home-service-city">城市</label>
            { !province && <input type="hidden" name="city" value="" /> }
            <select id="home-service-city" name="city" className="field" value={city} disabled={!province} onChange={event=>{
              const next=event.target.value;
              setCity(next);
              if(recordsView) window.history.pushState(null,'',sitePath(homeServiceListHref({...selected,province,city:next},1,true)));
            }}><option value="">{province?'全部城市／区县':'先选省份'}</option>{city && !cities.includes(city) && <option value={city}>{city}</option>}{cities.map(value=><option key={value}>{value}</option>)}</select>
          </div>
        </div>
        <details className="directory-more-filters browse-disclosure" open={Boolean(selected.item)}><summary>更多筛选{selected.item ? `：${selected.item}` : ''}</summary><div className="home-service-more"><label htmlFor="home-service-item">服务项目</label><select id="home-service-item" name="item" className="field" defaultValue={selected.item}><option value="">全部列示项目</option>{selected.item && !summary.projects.includes(selected.item) && <option value={selected.item}>{selected.item}（当前资料无记录）</option>}{summary.projects.map(value => <option key={value}>{value}</option>)}</select><p>只按来源明确列出的上门服务项目筛选，不根据机构名称推断。</p></div></details>
        <div className="directory-filter-actions"><p>机构所在地不等于上门服务范围，服务时间与费用请展开记录核对。</p><button type="submit" className="btn-primary">应用筛选</button><a className="underlink" href={sitePath(resetHref)}>重置条件</a></div>
      </form>
      <div className="home-service-current" aria-label="当前筛选"><strong>当前筛选</strong>{active.length === 0 ? <span>全部已收录线索</span> : active.map(key => <a key={key} href={removeFilter(selected, key, recordsView)} aria-label={`移除筛选 ${selected[key]}`}>{selected[key]}<span aria-hidden="true"> ×</span></a>)}</div>
    </div>

    {unknownFilters.length > 0 && <p className="notice m-0 text-sm" role="status">已保留链接中的筛选条件：{unknownFilters.join('、')}。当前资料无对应记录，可调整筛选或重置条件。</p>}
    <section data-directory-results id="home-service-results" className="directory-results" aria-labelledby="home-service-results-title">
      <div className="home-service-result-heading"><div><h2 id="home-service-results-title">上门养老服务线索</h2><p>来源为全国养老服务信息平台公开快照，不代表当前可预约。</p></div>{matches && <p role="status">匹配 <strong>{matches.total.toLocaleString('zh-CN')}</strong> 家 · 第 {matches.page}/{matches.pageCount} 页</p>}</div>
      {matches === null && (retry ? <div className="home-service-empty"><p role="alert">暂时无法读取服务记录。</p><button className="btn-outline" type="button" onClick={retry}>重试</button></div> : <p role="status">正在读取服务记录…</p>)}
      {matches?.total === 0 && <div className="home-service-empty"><h3>没有符合条件的记录</h3><p>试着缩短关键词或调整地区。未收录不代表当地没有上门服务。</p><a className="btn-outline" href={sitePath(resetHref)}>重置条件</a></div>}
      {matches && matches.total > 0 && <ul aria-label="上门养老服务线索" className="home-service-list compact-directory-grid">
        {matches.items.map(record => {
          const detailHref = sitePath(mcaPublicDetailHref(record.id) + '?from=' + encodeURIComponent(returnHref) + '#mca-public-service');
          const suspicious = isSuspiciousSourceAddress(record.address);
          return <li key={record.id}><article className="home-service-record"><div className="home-service-record-main"><div className="home-service-record-copy"><h3><a href={detailHref}>{record.name}</a></h3><p className="home-service-area">{record.province} · {record.city || '地区未细分'} · {record.area}</p><p className="home-service-address"><span>来源地址</span>{suspicious ? '疑似联系方式，已隐藏原值' : record.address ?? '来源未提供'}{suspicious && <em>来源地址疑似异常</em>}</p><dl><dt>公开服务项目</dt><dd>{record.projects.length ? record.projects.join('、') : '来源未列出具体项目，请向机构核对'}</dd><dt>收录依据</dt><dd>{record.categories.length ? record.categories.join('、') : '上门服务项目栏有记录'}</dd></dl><HomeServiceLazyFacts id={record.id} /></div></div><footer><span>{record.collectorStatus === 'stale' ? '采集状态待刷新 · ' : ''}采集器本地时间 {record.updatedAtLocal}（时区未注明）</span><span><a href={detailHref}>查看服务与联系信息 →</a><a href={mcaOfficialDetailHref(record.id)} target="_blank" rel="noopener noreferrer">官网原页 ↗</a></span></footer></article></li>;
        })}
      </ul>}
    </section>
    {matches && <DirectoryPager label="上门服务分页" page={matches.page} pageCount={matches.pageCount} hrefFor={page => sitePath(homeServiceListHref(selected, page, recordsView))} />}
    <section className="home-service-method" aria-labelledby="home-service-method-title"><div><p>数据来源与口径</p><h2 id="home-service-method-title">每条线索都可返回原始来源核对</h2></div><div><p>资料快照日期 <time dateTime={summary.exportDate}>{summary.exportDate}</time>。只收录“服务类别”明示上门／居家，或“上门服务项目”有内容的机构；共 {summary.total.toLocaleString('zh-CN')} 家、覆盖 {summary.regions.length} 个省级地区。</p><p>未根据名称、标签或零元收费推断服务能力；缺失费用不代表免费。使用前请核对服务地址、人员、项目、价格和合同。</p><nav aria-label="相关资料"><a href={sitePath('/quanguo/changhuxian/')}>长护险指南 →</a><a href={sitePath('/guangzhou/shangmen/')}>广州历史公示记录 →</a><a href={sitePath('/quanguo/pingtai/')}>全部机构资料 →</a></nav></div></section>
  </div></DirectoryNavigation></>;
}

export function NationalHomeServiceContent({ catalog, query, recordsView = false, showPageHeader = false }: {
  catalog: NationalHomeServiceCatalog; query: string; recordsView?: boolean; showPageHeader?: boolean;
}) {
  const params = serviceParams(query, recordsView);
  const selected = parseHomeServiceSelection(params);
  return <HomeServiceView summary={summarizeHomeServiceDirectory(catalog)} selected={selected}
    matches={selectHomeServiceMatches(catalog.records, selected, params.get('page'))} recordsView={recordsView} showPageHeader={showPageHeader} />;
}

type InitialDirectory = { summary: HomeServiceDirectorySummary; firstPage: HomeServiceRecord[] };

function initialMatches(summary: HomeServiceDirectorySummary, items: HomeServiceRecord[]) {
  return { total: summary.total, ...homeServicePage(summary.total, null), items };
}

export function NationalHomeServiceFallback({ summary, firstPage }: InitialDirectory) {
  return <HomeServiceView summary={summary} selected={parseHomeServiceSelection(new URLSearchParams())} matches={initialMatches(summary, firstPage)} showPageHeader />;
}

function LoadedHomeServiceDirectory({ summary, firstPage, query, recordsView }: InitialDirectory & { query: string; recordsView: boolean }) {
  const { selected, rawPage } = useMemo(() => {
    const params = serviceParams(query, recordsView);
    return { selected: parseHomeServiceSelection(params), rawPage: params.get('page') };
  }, [query, recordsView]);
  const shard = useMemo(() => homeServiceShard(summary, selected, rawPage), [summary, selected, rawPage]);
  const [records, setRecords] = useState<HomeServiceRecord[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!shard) return;
    let active = true;
    const controller = new AbortController();
    loadHomeServiceShard(shard, summary.snapshotId, controller.signal).then(loaded => {
      if (active) setRecords(loaded);
    }, () => {
      if (active) setFailed(true);
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, [shard, summary.snapshotId, attempt]);

  let matches: HomeServiceMatches | null;
  if (shard) matches = records ? homeServiceShardMatches(records, shard, summary.total, selected, rawPage) : null;
  else matches = Object.values(selected).some(Boolean) ? selectHomeServiceMatches([], selected, rawPage) : initialMatches(summary, firstPage);
  return <HomeServiceView summary={summary} selected={selected} matches={matches} recordsView={recordsView} showPageHeader
    retry={failed ? () => { setFailed(false); setAttempt(value => value + 1); } : undefined} />;
}

export function NationalHomeServiceDirectory(props: InitialDirectory) {
  const searchParams = useSearchParams();
  const query = searchParams.toString();
  return <LoadedHomeServiceDirectory key={query} {...props} query={query} recordsView={searchParams.get('view') === 'records'} />;
}
