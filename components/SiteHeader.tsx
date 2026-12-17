'use client';

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type CSSProperties } from 'react';
import { logicalPathname, sitePath } from '@/lib/site-path';
import { Logo } from './DirectoryUi';
import { AccountNavigationFeedback } from './AccountNavigationFeedback';
import { SiteRegionMenu } from './SiteRegionMenu';
import type { MenuCity } from '@/lib/city-menu';
import { directoryFilterKeys, directoryFilterValue } from './mca-public-directory-filters';

const categoryGroups = [
  { id: 'institutions', name: '找养老院', sections: [
    { name: '机构目录', links: [
      { href: '/quanguo/pingtai/', name: '全国机构名录' },
    ] },
    { name: '机构参考', links: [
      { href: '/quanguo/cankao/', name: '机构线索' },
      { href: '/quanguo/jiage/', name: '价格参考' },

    ] },
    { name: '资料核验', links: [
      { href: '/quanguo/laiyuan/', name: '官方来源目录' },
      { href: '/quanguo/zhuti/', name: '登记主体候选' },
      { href: '/quanguo/gongshang/', name: '已核对登记资料' },
      { href: '/rules/', name: '来源与方法' },
      { href: '/corrections/', name: '资料纠错' },
    ] },
  ] },
  { id: 'services', name: '居家养老', sections: [
    { name: '居家服务', links: [
      { href: '/quanguo/shangmen/', name: '全国上门服务' },
      { href: '/quanguo/shangmen/?view=records', name: '全国服务记录' },
    ] },
    { name: '社区服务与保障', links: [
      { href: '/quanguo/shequ/', name: '社区养老设施' },
      { href: '/quanguo/changhuxian/', name: '长护险指南' },
    ] },
  ] },
  { id: 'guides', name: '养老指南', sections: [
    { name: '养老阅读', links: [{ href: '/lanmu/kepu/', name: '养老指南文章' }] },
    { name: '办事与保障', links: [
      { href: '/quanguo/banshi/', name: '办事指南总览' },
      { href: '/quanguo/banshi/#personal-items', name: '个人办事事项' },
      { href: '/quanguo/banshi/#org-items', name: '机构办事事项' },
      { href: '/butie/', name: '养老补贴指南' },
    ] },
    { name: '人才与安全', links: [
      { href: '/rencai/', name: '养老人才指南' },
      { href: '/anquan/', name: '安全教育' },
    ] },
    { name: '选题规划', links: [
      { href: '/xuanti/', name: '全国文章选题库' },
    ] },
  ] },
  { id: 'policy', name: '政策资讯', sections: [
    { name: '政策与规范', links: [
      { href: '/zhengce/', name: '政策文件' },
      { href: '/zhengce/?type=fagui', name: '法律法规' },
      { href: '/zhengce/?type=biaozhun', name: '标准规范' },
    ] },
    { name: '公开资讯', links: [
      { href: '/zhengce/?type=zixun', name: '官方资讯动态' },
    ] },
    { name: '平台文章', links: [
      { href: '/zixun/wenzhang/', name: '养老科普与机构文章' },
    ] },
  ] },
] as const;

const primaryNav: Array<{ href: string; name: string } | { groupId: string; href: string; name: string }> = [
  { href: '/', name: '首页' },
  { groupId: 'institutions', href: '/quanguo/cankao/', name: '找养老院' },
  { groupId: 'services', href: '/quanguo/shequ/', name: '居家养老' },
  { groupId: 'guides', href: '/lanmu/kepu/', name: '养老指南' },
  { groupId: 'policy', href: '/zhengce/', name: '政策资讯' },
];

export function headerSearchHref(searchRoute: string, q: string, currentPathname: string, currentSearch: string): string {
  const live = new URLSearchParams(currentSearch);
  const next = new URLSearchParams();
  const staticProvince = currentPathname.match(/^\/quanguo\/cankao\/sheng\/([a-z0-9-]+)(?:\/page\/[1-9]\d*)?\/?$/)?.[1];
  const keyword = q.trim().slice(0, searchRoute === '/xuanti/' ? 100 : 80);
  if (keyword) next.set('q', keyword);
  if (/^\/guangzhou\/jigou\/?$/.test(currentPathname) && searchRoute === '/guangzhou/jigou/') {
    for (const key of ['district', 'compare', 'advanceFee', 'deposit', 'membershipFee']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (/^\/guangdong\/jigou\/?$/.test(currentPathname)) {
    // 广东旧列表的城市参数不是全国来源页的城市 slug。
  } else if (/^\/guangdong\/zhuti\/?$/.test(currentPathname)) {
    // 进入全国主体目录时只保留关键词。
  } else if (/^\/quanguo\/laiyuan(?:\/detail)?\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (/^\/quanguo\/pingtai(?:\/[A-Za-z0-9_-]+)?\/?$/.test(currentPathname) && searchRoute === '/quanguo/pingtai/') {
    for (const key of ['province', 'city', 'type']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
    for (const key of directoryFilterKeys) {
      const value = directoryFilterValue(live, key);
      if (value) next.set(key, value);
    }
  } else if (staticProvince && searchRoute === '/quanguo/cankao/') {
    next.set('province', staticProvince);
  } else if (/^\/quanguo\/cankao(?:\/detail)?\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (/^\/quanguo\/zhuti(?:\/detail)?\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
    if (!/\/detail\/?$/.test(currentPathname)) {
      for (const key of ['type', 'status']) {
        const value = live.get(key);
        if (value) next.set(key, value);
      }
    }
  } else if (/^\/guangzhou\/shangmen\/?$/.test(currentPathname)) {
    for (const key of ['district', 'recordType', 'grade']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if ((searchRoute === '/quanguo/fuwu/' || searchRoute === '/quanguo/shangmen/') && /^\/quanguo\/(?:fuwu|shangmen)\/?$/.test(currentPathname)) {
    if (live.get('view') === 'records') next.set('view','records');
    for (const key of ['province', 'city', 'item']) {
      const value = live.get(key);
      if (value || (key === 'province' && value === '' && live.get('view') === 'records')) next.set(key, value ?? '');
    }
  } else if (/^\/quanguo\/shequ\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (searchRoute === '/quanguo/jiage/' && /^\/quanguo\/jiage\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (searchRoute === '/xuanti/' && /^\/xuanti\/?$/.test(currentPathname)) {
    const category = live.get('category');
    if (category) next.set('category', category);
  } else if (/^\/zhengce(?:\/[^/]+)?\/?$/.test(currentPathname) && searchRoute === '/zhengce/') {
    const type = live.get('type');
    if (type) next.set('type', type);
  }
  return searchRoute + (next.size ? '?' + next : '');
}

function SiteHeaderContent({ searchKeyword, currentSearch, showMcaPreview, regionCities, hasPublishedEditorialArticles }: { publishedAt: string; searchKeyword: string; currentSearch: string; showMcaPreview: boolean; regionCities: readonly MenuCity[]; hasPublishedEditorialArticles: boolean }) {
  const pathname = logicalPathname(usePathname()).replace(/\/+$/u, '') || '/';
  const isNationalRecordsRoute = pathname === '/quanguo/shangmen' && new URLSearchParams(currentSearch).get('view') === 'records';
  const isNationalHomeServiceRoute = pathname === '/quanguo/shangmen';
  const isServiceRoute = pathname === '/guangzhou/shangmen' || pathname.startsWith('/guangzhou/shangmen/');
  const isCommunityRoute = pathname === '/quanguo/shequ' || pathname.startsWith('/quanguo/shequ/');
  const isProvinceRoute = pathname === '/guangdong/jigou' || pathname.startsWith('/guangdong/jigou/');
  const isNationalOfficialRoute = pathname === '/quanguo/laiyuan' || pathname.startsWith('/quanguo/laiyuan/');
  const isInstitutionReferenceRoute = pathname === '/quanguo/cankao' || pathname.startsWith('/quanguo/cankao/');
  const isQccRoute = pathname === '/guangdong/zhuti' || pathname.startsWith('/guangdong/zhuti/');
  const isNationalQccRoute = pathname === '/quanguo/zhuti' || pathname.startsWith('/quanguo/zhuti/');
  const isPolicyRoute = pathname === '/zhengce' || pathname.startsWith('/zhengce/');
  const isPriceRoute = pathname === '/quanguo/jiage';
  const isTopicRoute = pathname === '/xuanti';
  const isSafetyRoute = pathname === '/anquan';
  const searchRoute = isPriceRoute ? '/quanguo/jiage/' : isTopicRoute ? '/xuanti/' : isSafetyRoute ? '/anquan/' : isNationalHomeServiceRoute ? '/quanguo/shangmen/' : isCommunityRoute ? '/quanguo/shequ/' : isServiceRoute ? '/guangzhou/shangmen/' : isProvinceRoute || isNationalOfficialRoute ? '/quanguo/laiyuan/' : isQccRoute || isNationalQccRoute ? '/quanguo/zhuti/' : isInstitutionReferenceRoute ? '/quanguo/cankao/' : isPolicyRoute ? '/zhengce/' : '/quanguo/pingtai/';
  const searchLabel = isPriceRoute ? '搜索养老机构月费' : isTopicRoute ? '搜索当前选题分类' : isSafetyRoute ? '搜索安全教育资料标题' : isCommunityRoute ? '搜索社区养老设施' : (isServiceRoute || isNationalRecordsRoute || isNationalHomeServiceRoute) ? '搜索养老服务记录' : isProvinceRoute || isNationalOfficialRoute ? '搜索官方来源记录' : isQccRoute || isNationalQccRoute ? '搜索登记主体' : isInstitutionReferenceRoute ? '搜索机构线索' : isPolicyRoute ? '搜索政策资讯' : '搜索全国养老机构';
  const searchPlaceholder = isPriceRoute ? '输入机构名称、地区或地址' : isTopicRoute ? '输入选题标题、专题或地区' : isSafetyRoute ? '输入安全教育资料标题' : isCommunityRoute ? '输入设施名称或地区' : isPolicyRoute ? '输入政策名称、文号或发布单位' : isQccRoute || isNationalQccRoute ? '输入登记主体名称' : '输入机构名称或所在地区';
  const router = useRouter();
  const [q, setQ] = useState(searchKeyword);
  const currentParams = new URLSearchParams(currentSearch);
  const formFilters = new URL(headerSearchHref(searchRoute, '', pathname, currentSearch), 'https://local.invalid').searchParams;
  const sectionsForGroup = (groupId: string) => {
    const group = categoryGroups.find(candidate => candidate.id === groupId);
    if (!group) return [];
    const sections = group.id === 'policy' && !hasPublishedEditorialArticles
      ? group.sections.filter(section => section.name !== '平台文章')
      : group.sections;
    return group.id === 'institutions' && showMcaPreview
      ? sections.map((section, index) => index === 0
        ? { ...section, links: [...section.links, { href: '/quanguo/mca-preview/', name: '全国平台本机预览' }] }
        : section)
      : sections;
  };
  const linksForGroup = (groupId: string) => sectionsForGroup(groupId).flatMap(section => section.links);
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const headerRef = useRef<HTMLElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const hoverTimer = useRef<number | undefined>(undefined);
  const hoverOpened = useRef<string | null>(null);
  const menuRoot = (id: string) => document.getElementById('site-menu-' + id);
  const clearHover = () => {
    window.clearTimeout(hoverTimer.current);
    hoverTimer.current = undefined;
  };
  const hasKeyboardFocus = () => {
    const target = document.activeElement;
    if (!target?.matches(':focus-visible')) return false;
    return headerRef.current?.querySelector('[data-nav-panel="open"]')?.contains(target) ||
      target.matches('button[aria-expanded="true"][aria-controls^="site-"]');
  };
  const switchMenu = (id: string, clickedWithPointer: boolean) => {
    clearHover();
    const hovered = hoverOpened.current === id;
    hoverOpened.current = null;
    setOpenMenu(current => current === id && !(clickedWithPointer && hovered) ? null : id);
  };
  const hoverBoundary = (id: string) => ({
    'data-nav-hover': id,
    onPointerEnter: (event: ReactPointerEvent<HTMLElement>) => {
      if (event.pointerType !== 'mouse') return;
      clearHover();
      if (openMenu === id && menuRoot(id)?.dataset.navPanel === 'open') return;
      hoverTimer.current = window.setTimeout(() => {
        if (hasKeyboardFocus()) return;
        hoverOpened.current = id;
        setOpenMenu(id);
      }, openMenu ? 95 : 80);
    },
    onPointerLeave: (event: ReactPointerEvent<HTMLElement>) => {
      if (event.pointerType !== 'mouse' || (id === 'region' && document.activeElement?.closest('#site-menu-region'))) return;
      clearHover();
      hoverTimer.current = window.setTimeout(() => {
        if (hasKeyboardFocus()) return;
        hoverOpened.current = null;
        setOpenMenu(null);
      }, 250);
    },
  });
  useEffect(() => () => window.clearTimeout(hoverTimer.current), []);
  useEffect(() => {
    const header = headerRef.current;
    if (!header) return;
    const root = document.documentElement;
    const updateHeight = () => root.style.setProperty('--site-header-h', Math.ceil(header.getBoundingClientRect().height) + 'px');
    const updateSurface = () => { header.dataset.scrolled = String(window.scrollY > 12); };
    const observer = new ResizeObserver(updateHeight);
    observer.observe(header);
    updateHeight();
    updateSurface();
    window.addEventListener('scroll', updateSurface, { passive: true });
    return () => {
      observer.disconnect();
      window.removeEventListener('scroll', updateSurface);
      root.style.removeProperty('--site-header-h');
    };
  }, []);

  const closeMobile = () => {
    const details = headerRef.current?.querySelector<HTMLDetailsElement>('.site-nav-mobile');
    if (!details) return;
    details.querySelectorAll<HTMLDetailsElement>('.site-mobile-nav-group[open]').forEach(group => { group.open = false; });
    details.open = false;
  };

  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
      const mobile = headerRef.current?.querySelector<HTMLDetailsElement>('.site-nav-mobile[open]');
      if (mobile && !mobile.contains(target)) closeMobile();
      const panel = openMenu ? menuRoot(openMenu) : null;
      if (openMenu && (panel?.contains(target) || triggerRefs.current[openMenu]?.contains(target))) return;
      if (!headerRef.current?.contains(target) || openMenu) {
        clearHover();
        hoverOpened.current = null;
        setOpenMenu(null);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.isComposing) return;
      const mobileMenu = headerRef.current?.querySelector<HTMLDetailsElement>('.site-nav-mobile[open]');
      if (mobileMenu && openMenu !== 'region' && openMenu !== 'account') {
        const openGroup = [...mobileMenu.querySelectorAll<HTMLDetailsElement>('.site-mobile-nav-group[open]')].at(-1);
        event.preventDefault();
        if (openGroup) {
          openGroup.open = false;
          openGroup.querySelector<HTMLElement>(':scope > summary')?.focus();
        } else {
          closeMobile();
          mobileMenu.querySelector<HTMLElement>(':scope > summary')?.focus();
        }
        return;
      }
      clearHover();
      hoverOpened.current = null;
      if (!openMenu) return;
      const trigger = triggerRefs.current[openMenu];
      if (!trigger?.getClientRects().length) { setOpenMenu(null); return; }
      event.preventDefault();
      trigger.focus();
      setOpenMenu(null);
    };
    const desktop = window.matchMedia('(min-width: 1024px)');
    const closeOnViewportChange = () => { clearHover(); hoverOpened.current = null; setOpenMenu(null); closeMobile(); };
    document.addEventListener('pointerdown', closeOutside);
    document.addEventListener('keydown', closeOnEscape);
    desktop.addEventListener('change', closeOnViewportChange);
    return () => {
      document.removeEventListener('pointerdown', closeOutside);
      document.removeEventListener('keydown', closeOnEscape);
      desktop.removeEventListener('change', closeOnViewportChange);
    };
  }, [openMenu]);
  const isCurrent = (href: string) => {
    const target = new URL(href, 'https://yanglaoxy.com');
    if (target.hash) return false;
    const hrefPath = target.pathname;
    const normalizedPath = hrefPath.length > 1 ? hrefPath.replace(/\/$/, '') : hrefPath;
    const pathMatches = pathname === normalizedPath || pathname.startsWith(normalizedPath + '/');
    if (!pathMatches) return false;
    if (normalizedPath === '/quanguo/shangmen') return (target.searchParams.get('view') === 'records') === (currentParams.get('view') === 'records');
    if (normalizedPath === '/zhengce') {
      const expectedType = target.searchParams.get('type') ?? 'zhengce';
      return (currentParams.get('type') ?? 'zhengce') === expectedType;
    }
    if (href === '/') return pathname === '/';
    return true;
  };
  const navLink = (item: { href: string; name: string }, mobile = false) => {
    const current = isCurrent(item.href);
    return <Link key={item.href} href={item.href} aria-current={current ? 'page' : undefined}
      onClick={event => {
        event.currentTarget.blur();
        clearHover(); hoverOpened.current = null; setOpenMenu(null);
        if (mobile) {
          closeMobile();
        }
      }} className="site-menu-link site-nav-feedback">{item.name}</Link>;
  };
  return <>
    <header ref={headerRef} className="site-header" data-scrolled="false">
      <div className="site-brand-row site-shell">
        <Logo />
        <div className="site-region-wrap" {...hoverBoundary('region')} onBlur={event=>{
          if (!event.currentTarget.contains(event.relatedTarget as Node | null) && openMenu === 'region') { clearHover(); hoverOpened.current = null; setOpenMenu(null); }
        }}>
          <button type="button" className="site-region-entry" aria-controls="site-menu-region" aria-expanded={openMenu==='region'}
            ref={node=>{triggerRefs.current.region=node;}} onClick={event=>switchMenu('region',event.detail>0)}>
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" width="16" height="16"><path d="M20 10c0 5-8 10-8 10s-8-5-8-10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg>
            选择地区<span className="site-nav-chevron" aria-hidden="true"/>
          </button>
          <SiteRegionMenu cities={regionCities} open={openMenu==='region'} onClose={()=>{
            clearHover();hoverOpened.current=null;setOpenMenu(null);triggerRefs.current.region?.focus();
          }} onNavigate={()=>{clearHover();hoverOpened.current=null;setOpenMenu(null);}} />
        </div>
        <nav ref={navRef} aria-label="主导航" className="site-desktop-nav" onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null) && openMenu !== 'region') { clearHover(); hoverOpened.current = null; setOpenMenu(null); }
        }}>
          <Link href={'/'} aria-current={pathname === '/' ? 'page' : undefined} className="site-nav-item site-nav-feedback">首页</Link>
          {categoryGroups.map(group => {
            const primary = primaryNav.find(item => 'groupId' in item && item.groupId === group.id);
            if (!primary || !('groupId' in primary)) return null;
            const links = linksForGroup(group.id);
            const active = isCurrent(primary.href) || links.some(item => isCurrent(item.href));
            return <div key={group.id} {...hoverBoundary(group.id)} className={'site-nav-group' + (active ? ' is-current' : '')}>
              <Link href={primary.href} aria-current={group.id !== 'policy' && isCurrent(primary.href) ? 'page' : undefined}
                onClick={() => { clearHover(); hoverOpened.current = null; setOpenMenu(null); }}
                className={'site-nav-item site-nav-feedback' + (active ? ' is-current' : '')}>{group.name}</Link>
              <button type="button" ref={node => { triggerRefs.current[group.id] = node; }} aria-label={`${group.name}更多栏目`}
                aria-expanded={openMenu === group.id} aria-controls={'site-menu-' + group.id}
                onClick={event => switchMenu(group.id, event.detail > 0)} className="site-nav-menu-button site-nav-feedback">
                <span aria-hidden="true" className="site-nav-chevron" />
              </button>
              <div id={'site-menu-' + group.id} data-nav-panel={openMenu === group.id ? 'open' : 'closed'} aria-hidden={openMenu !== group.id} inert={openMenu !== group.id}
                className="site-nav-panel site-dropdown site-dropdown-list" style={{ "--site-menu-columns": sectionsForGroup(group.id).length } as CSSProperties}>
                {sectionsForGroup(group.id).map(section => <section className="site-dropdown-section" key={section.name}>
                  <h3>{section.name}</h3>
                  <div>{section.links.map(item => navLink(item))}</div>
                </section>)}
              </div>
            </div>;
          })}
        </nav>
        {pathname !== '/' && <form action={sitePath(searchRoute)} method="get" role="search" aria-label={searchLabel} className="site-header-search"
          onSubmit={event => {
            event.preventDefault();
            router.push(headerSearchHref(searchRoute, q, logicalPathname(window.location.pathname), window.location.search));
          }}>
          {[...formFilters].map(([key, value]) => <input key={key} type="hidden" name={key} value={value} />)}
          <label htmlFor="site-q" className="sr-only">{searchLabel}</label>
          <input id="site-q" name="q" type="search" value={q} onChange={event => setQ(event.target.value)} maxLength={isTopicRoute ? 100 : 80} placeholder={searchPlaceholder} />
          <button type="submit">搜索</button>
        </form>}
        <div className="site-account-wrap" onBlur={event=>{
          if (!event.currentTarget.contains(event.relatedTarget as Node | null) && openMenu === 'account') setOpenMenu(null);
        }}>
          <button type="button" className="site-account-trigger site-nav-feedback" aria-label="账户与登录"
            aria-controls="site-menu-account" aria-expanded={openMenu==='account'}
            ref={node=>{triggerRefs.current.account=node;}} onClick={()=>switchMenu('account',false)}>
            <span className="site-account-avatar"><svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round"><circle cx="12" cy="8" r="3.3"/><path d="M5 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1"/></svg></span>
            <span>登录</span><i aria-hidden="true" className="site-nav-chevron"/>
          </button>
          <div id="site-menu-account" className="site-account-panel" data-nav-panel={openMenu==='account'?'open':'closed'}
            aria-label="账户与访客入口" aria-hidden={openMenu!=='account'} inert={openMenu!=='account'}>
            <div className="site-account-summary"><span className="site-account-stamp" aria-hidden="true">访</span><div><strong>访客浏览</strong><p>不用登录，也能查机构、政策和办事指南。</p></div></div>
            <Link className="site-account-login-link" href="/login/" onClick={()=>setOpenMenu(null)}>用户登录 <span aria-hidden="true">→</span><AccountNavigationFeedback /></Link>
            <div className="site-account-shortcuts">
              <Link href="/quanguo/jiage/" onClick={()=>setOpenMenu(null)}>查询月费</Link>
              <Link href="/quanguo/banshi/" onClick={()=>setOpenMenu(null)}>办事指南</Link>
            </div>
          </div>
        </div>

      </div>
      <div className="site-nav-bar">
        <div className="site-shell">
          <details className="site-nav-mobile" onToggle={event => {
            if (event.target === event.currentTarget && !event.currentTarget.open) closeMobile();
          }}>
            <summary><span className="site-nav-hamburger" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 6h16M4 12h16M4 18h16" /></svg></span>网站导航<span className="site-nav-chevron" aria-hidden="true" /></summary>
            <div className="site-mobile-panel">
              <nav aria-label="移动端导航">{primaryNav.map(item => {
              if (!('groupId' in item)) return navLink(item, true);
              const group = categoryGroups.find(candidate => candidate.id === item.groupId);
              if (!group) return null;
              return <details className="site-mobile-nav-group" key={group.id} onToggle={event => {
                const active = event.currentTarget;
                if (event.target !== active || !active.open) return;
                active.parentElement?.querySelectorAll<HTMLDetailsElement>('.site-mobile-nav-group[open]').forEach(other => {
                  if (other !== active) other.open = false;
                });
              }}>
                <summary>{group.name}<span aria-hidden="true" className="site-nav-chevron" /></summary>
                <div className="site-mobile-nav-sections">
                  {!group.sections.some(section => section.links.some(link => link.href === item.href)) && <section>
                    <h3>栏目首页</h3>
                    <div>{navLink({ href: item.href, name: `${group.name}首页` }, true)}</div>
                  </section>}
                  {sectionsForGroup(group.id).map(section => <section key={section.name}>
                    <h3>{section.name}</h3>
                    <div>{section.links.map(link => navLink(link, true))}</div>
                  </section>)}
                </div>
              </details>;
              })}</nav>
            </div>
          </details>
        </div>
      </div>
    </header>
  </>;
}

function SiteHeaderWithParams({ publishedAt, showMcaPreview, regionCities, hasPublishedEditorialArticles }: { publishedAt: string; showMcaPreview: boolean; regionCities: readonly MenuCity[]; hasPublishedEditorialArticles: boolean }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchKeyword = searchParams.get('q') ?? '';
  const currentSearch = searchParams.toString();
  return <SiteHeaderContent key={pathname + ':' + currentSearch} publishedAt={publishedAt} searchKeyword={searchKeyword} currentSearch={currentSearch} showMcaPreview={showMcaPreview} regionCities={regionCities} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />;
}

export function SiteHeader({ publishedAt, showMcaPreview = false, regionCities = [], hasPublishedEditorialArticles = false }: { publishedAt: string; showMcaPreview?: boolean; regionCities?: readonly MenuCity[]; hasPublishedEditorialArticles?: boolean }) {
  return <Suspense fallback={<SiteHeaderContent publishedAt={publishedAt} searchKeyword="" currentSearch="" showMcaPreview={showMcaPreview} regionCities={regionCities} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />}>
    <SiteHeaderWithParams publishedAt={publishedAt} showMcaPreview={showMcaPreview} regionCities={regionCities} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />
  </Suspense>;
}
