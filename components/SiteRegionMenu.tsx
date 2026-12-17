'use client';

import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { cityMenuHref, filterCityMenu, type MenuCity } from '@/lib/city-menu';

const popular=['北京市','上海市','广州市','深圳市','杭州市','成都市','武汉市','南京市'];
export function SiteRegionMenu({cities,open,onClose,onNavigate}:{
  cities:readonly MenuCity[];open:boolean;onClose:()=>void;onNavigate:()=>void;
}) {
  const [query,setQuery]=useState('');
  const [initial,setInitial]=useState('');
  const list=useRef<HTMLDivElement>(null);
  const search=useRef<HTMLInputElement>(null);
  const filtered=useMemo(()=>filterCityMenu(cities,query),[cities,query]);
  const letters=useMemo(()=>[...new Set(cities.map(c=>c.initial))],[cities]);
  const group=useMemo(()=>{
    const out=new Map<string,MenuCity[]>();
    for(const c of filtered) {
      if (!out.has(c.initial)) out.set(c.initial,[]);
      out.get(c.initial)!.push(c);
    }
    return [...out];
  },[filtered]);
  const quick=useMemo(()=>popular.flatMap(name=>cities.find(c=>c.name===name)??[]),[cities]);
  const duplicates=useMemo(()=>{
    const count=new Map<string,number>();
    cities.forEach(c=>count.set(c.name,(count.get(c.name)??0)+1));
    return count;
  },[cities]);
  useEffect(()=>{
    if (!open) {
      setQuery('');setInitial('');
      if(list.current)list.current.scrollTop=0;
    }
  },[open]);
  useEffect(()=>{if(list.current)list.current.scrollTop=0;},[query]);
  const jump=(letter:string)=>{
    const box=list.current;
    const row=box?.querySelector<HTMLElement>('[data-city-letter="'+letter+'"]');
    if(!box||!row)return;
    box.scrollTo({top:row.offsetTop,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
    setInitial(letter);
  };
  const link=(city:MenuCity,duplicate=false)=><Link prefetch={false} key={city.provinceSlug+':'+city.citySlug}
    href={cityMenuHref(city)} onClick={onNavigate} className="site-city-link">
    {city.name}{duplicate && <small>· {city.province}</small>}
  </Link>;
  return <section id="site-menu-region" className="site-region-panel" data-nav-panel={open?'open':'closed'} aria-label="全国城市选择" aria-hidden={!open} inert={!open}>
    <div className="site-region-panel-head">
      <div><h2>按城市找养老机构</h2><p>可搜城市或省份，也可用首字母定位。</p></div>
      <button type="button" className="site-region-close" aria-label="关闭地区菜单" onClick={onClose}><span aria-hidden="true">×</span></button>
    </div>
    <div className="site-region-tools">
      <form role="search" aria-label="搜索城市" onSubmit={event=>{
        event.preventDefault();list.current?.querySelector<HTMLAnchorElement>('a')?.focus();
      }}>
        <label htmlFor="site-city-query" className="sr-only">搜索城市或省份</label>
        <input ref={search} id="site-city-query" type="search" value={query} autoComplete="off" maxLength={30}
          placeholder="输入城市或省份，例如深圳" onChange={e=>{setQuery(e.target.value);setInitial('');}} />
      </form>
      <div className="site-region-quick" aria-label="热门城市"><strong>热门</strong>{quick.map(c=>link(c))}</div>
    </div>
    {!query.trim() && <div className="site-city-alphabet" aria-label="按拼音首字母跳转">
      {letters.map(letter=><button key={letter} type="button" aria-pressed={letter===initial} onClick={()=>jump(letter)}>{letter}</button>)}
    </div>}
    <div ref={list} className="site-region-results" tabIndex={0} aria-label="城市列表">
      {query.trim() && <p className="site-region-count" role="status">找到 {filtered.length} 个城市</p>}
      {group.length ? group.map(([letter,items])=><div key={letter} className="site-city-row" data-city-letter={letter}>
        <h3>{letter}</h3><div>{items.map(c=>link(c,(duplicates.get(c.name)??0)>1))}</div>
      </div>):<p className="site-region-empty">没有找到匹配的城市。试试完整地名或省份名。</p>}
    </div>
    <div className="site-region-panel-foot">仅显示已有机构资料的地区<Link href="/quanguo/cankao/" onClick={onNavigate}>查看全国目录 <span aria-hidden="true">→</span></Link></div>
  </section>;
}
