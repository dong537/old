'use client';

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { logicalPathname, sitePath } from '@/lib/site-path';
import { Logo } from './DirectoryUi';
import { directoryFilterKeys, directoryFilterValue } from './mca-public-directory-filters';

const categoryGroups = [
  { id: 'institutions', name: '找养老院', sections: [
    { name: '机构目录', links: [
      { href: '/quanguo/pingtai/', name: '全国机构查询' },
      { href: '/guangzhou/jigou/', name: '广州机构名录' },
    ] },
    { name: '机构参考', links: [
      { href: '/quanguo/cankao/', name: '机构线索' },
      { href: '/quanguo/jiage/', name: '价格参考' },
      { href: '/quanguo/duibi/', name: '机构对比' },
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
      { href: '/guangzhou/shangmen/', name: '广州服务记录' },
    ] },
    { name: '社区服务与保障', links: [
      { href: '/quanguo/shequ/', name: '社区养老设施' },
      { href: '/quanguo/changhuxian/', name: '长护险指南' },
    ] },
  ] },
  { id: 'guides', name: '养老指南', sections: [
    { name: '办事与保障', links: [
      { href: '/quanguo/banshi/#personal-items', name: '个人办事事项' },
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
    { name: '全部资料', links: [
      { href: '/zhengce/?type=all', name: '全部政策与资讯' },
    ] },
    { name: '政策与规范', links: [
      { href: '/zhengce/?type=zhengce', name: '政策文件' },
      { href: '/zhengce/?type=fagui', name: '法律法规' },
      { href: '/zhengce/?type=biaozhun', name: '标准规范' },
    ] },
    { name: '公开资讯', links: [
      { href: '/zhengce/?type=zixun', name: '资讯动态' },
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
  { groupId: 'guides', href: '/quanguo/banshi/', name: '养老指南' },
  { groupId: 'policy', href: '/zhengce/?type=all', name: '政策资讯' },
];

export function headerSearchHref(searchRoute: string, q: string, currentPathname: string, currentSearch: string): string {
  const live = new URLSearchParams(currentSearch);
  const next = new URLSearchParams();
  const staticProvince = currentPathname.match(/^\/quanguo\/cankao\/sheng\/([a-z0-9-]+)(?:\/page\/[1-9]\d*)?\/?$/)?.[1];
  if (q.trim()) next.set('q', q.trim());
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
  } else if (/^\/quanguo\/shequ\/?$/.test(currentPathname)) {
    for (const key of ['province', 'city']) {
      const value = live.get(key);
      if (value) next.set(key, value);
    }
  } else if (/^\/zhengce(?:\/[^/]+)?\/?$/.test(currentPathname) && searchRoute === '/zhengce/') {
    const type = live.get('type');
    if (type) next.set('type', type);
  }
  return searchRoute + (next.size ? '?' + next : '');
}

function SiteHeaderContent({ searchKeyword, currentSearch, showMcaPreview, hasPublishedEditorialArticles }: { publishedAt: string; searchKeyword: string; currentSearch: string; showMcaPreview: boolean; hasPublishedEditorialArticles: boolean }) {
  const pathname = logicalPathname(usePathname());
  const isServiceRoute = pathname === '/guangzhou/shangmen' || pathname.startsWith('/guangzhou/shangmen/');
  const isCommunityRoute = pathname === '/quanguo/shequ' || pathname.startsWith('/quanguo/shequ/');
  const isProvinceRoute = pathname === '/guangdong/jigou' || pathname.startsWith('/guangdong/jigou/');
  const isNationalOfficialRoute = pathname === '/quanguo/laiyuan' || pathname.startsWith('/quanguo/laiyuan/');
  const isInstitutionReferenceRoute = pathname === '/quanguo/cankao' || pathname.startsWith('/quanguo/cankao/');
  const isQccRoute = pathname === '/guangdong/zhuti' || pathname.startsWith('/guangdong/zhuti/');
  const isNationalQccRoute = pathname === '/quanguo/zhuti' || pathname.startsWith('/quanguo/zhuti/');
  const isPolicyRoute = pathname === '/zhengce' || pathname.startsWith('/zhengce/');
  const searchRoute = isCommunityRoute ? '/quanguo/shequ/' : isServiceRoute ? '/guangzhou/shangmen/' : isProvinceRoute || isNationalOfficialRoute ? '/quanguo/laiyuan/' : isQccRoute || isNationalQccRoute ? '/quanguo/zhuti/' : isInstitutionReferenceRoute ? '/quanguo/cankao/' : isPolicyRoute ? '/zhengce/' : '/quanguo/pingtai/';
  const searchLabel = isCommunityRoute ? '搜索社区养老设施' : isServiceRoute ? '搜索养老服务记录' : isProvinceRoute || isNationalOfficialRoute ? '搜索官方来源记录' : isQccRoute || isNationalQccRoute ? '搜索登记主体' : isInstitutionReferenceRoute ? '搜索机构线索' : isPolicyRoute ? '搜索政策资讯' : '搜索全国养老机构';
  const searchPlaceholder = isCommunityRoute ? '输入设施名称或地区' : isPolicyRoute ? '输入政策名称、文号或发布单位' : isQccRoute || isNationalQccRoute ? '输入登记主体名称' : '输入机构名称或所在地区';
  const router = useRouter();
  const [q, setQ] = useState(searchKeyword);
  const currentParams = new URLSearchParams(currentSearch);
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
  const navRef = useRef<HTMLDivElement>(null);
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const hoverTimer = useRef<number | undefined>(undefined);
  const hoverOpened = useRef<string | null>(null);
  const menuRoot = (id: string) => document.getElementById(id === 'all' ? 'site-mega-menu' : 'site-menu-' + id);
  const clearHover = () => {
    window.clearTimeout(hoverTimer.current);
    hoverTimer.current = undefined;
  };
  const hasKeyboardFocus = () => {
    const target = document.activeElement;
    if (!target?.matches(':focus-visible')) return false;
    return navRef.current?.querySelector('[data-nav-panel="open"]')?.contains(target) ||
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
      }, 85);
    },
    onPointerLeave: (event: ReactPointerEvent<HTMLElement>) => {
      if (event.pointerType !== 'mouse') return;
      clearHover();
      hoverTimer.current = window.setTimeout(() => {
        if (hasKeyboardFocus()) return;
        hoverOpened.current = null;
        setOpenMenu(null);
      }, 180);
    },
  });
  useEffect(() => () => window.clearTimeout(hoverTimer.current), []);

  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      const target = event.target as Node;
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
      if (mobileMenu) {
        const openGroup = [...mobileMenu.querySelectorAll<HTMLDetailsElement>('.site-mobile-nav-group[open]')].at(-1);
        event.preventDefault();
        if (openGroup) {
          openGroup.open = false;
          openGroup.querySelector<HTMLElement>(':scope > summary')?.focus();
        } else {
          mobileMenu.open = false;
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
    const closeOnViewportChange = () => { clearHover(); hoverOpened.current = null; setOpenMenu(null); };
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
    const hrefPath = target.pathname;
    const normalizedPath = hrefPath.length > 1 ? hrefPath.replace(/\/$/, '') : hrefPath;
    const pathMatches = pathname === normalizedPath || pathname.startsWith(normalizedPath + '/');
    if (!pathMatches) return false;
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
          const mobileMenu = event.currentTarget.closest('.site-nav-mobile') as HTMLDetailsElement | null;
          mobileMenu?.querySelectorAll<HTMLDetailsElement>('.site-mobile-nav-group[open]').forEach(group => { group.open = false; });
          if (mobileMenu) mobileMenu.open = false;
        }
      }} className="site-menu-link site-nav-feedback">{item.name}</Link>;
  };
  return <>
    <header ref={headerRef} className="site-header">
      <div className="site-brand-row site-shell">
        <Logo />
        <Link href="/quanguo/cankao/" className="site-region-entry">选择地区</Link>
        <nav ref={navRef} aria-label="主导航" className="site-desktop-nav" onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) { clearHover(); hoverOpened.current = null; setOpenMenu(null); }
        }}>
          <Link href="/" aria-current={pathname === '/' ? 'page' : undefined} className="site-nav-item site-nav-feedback">首页</Link>
          {categoryGroups.map(group => {
            const primary = primaryNav.find(item => 'groupId' in item && item.groupId === group.id);
            if (!primary || !('groupId' in primary)) return null;
            const links = linksForGroup(group.id);
            const active = isCurrent(primary.href) || links.some(item => isCurrent(item.href));
            return <div key={group.id} {...hoverBoundary(group.id)} className={'site-nav-group' + (active ? ' is-current' : '')}>
              <Link href={primary.href} aria-current={isCurrent(primary.href) ? 'page' : undefined}
                onClick={() => { clearHover(); hoverOpened.current = null; setOpenMenu(null); }}
                className={'site-nav-item site-nav-feedback' + (active ? ' is-current' : '')}>{group.name}</Link>
              <button type="button" ref={node => { triggerRefs.current[group.id] = node; }} aria-label={`${group.name}更多栏目`}
                aria-expanded={openMenu === group.id} aria-controls={'site-menu-' + group.id}
                onClick={event => switchMenu(group.id, event.detail > 0)} className="site-nav-menu-button site-nav-feedback">
                <span aria-hidden="true" className="site-nav-chevron" />
              </button>
              <div id={'site-menu-' + group.id} data-nav-panel={openMenu === group.id ? 'open' : 'closed'} aria-hidden={openMenu !== group.id} inert={openMenu !== group.id}
                className={'site-nav-panel site-dropdown site-dropdown-list' + (group.id === 'institutions' || group.id === 'services' ? ' site-dropdown-left' : group.id === 'guides' ? ' site-dropdown-center' : ' site-dropdown-right')}>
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
          <label htmlFor="site-q" className="sr-only">{searchLabel}</label>
          <input id="site-q" name="q" type="search" value={q} onChange={event => setQ(event.target.value)} maxLength={80} placeholder={searchPlaceholder} />
          <button type="submit">搜索</button>
        </form>}
      </div>
      <div className="site-nav-bar">
        <div className="site-shell">
          <details className="site-nav-mobile">
            <summary><span className="site-nav-hamburger" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 6h16M4 12h16M4 18h16" /></svg></span>网站导航<span className="site-nav-chevron" aria-hidden="true">⌄</span></summary>
            <div className="site-mobile-panel">
              <nav aria-label="移动端导航">{primaryNav.map(item => {
              if (!('groupId' in item)) return navLink(item, true);
              const group = categoryGroups.find(candidate => candidate.id === item.groupId);
              if (!group) return null;
              return <details className="site-mobile-nav-group" key={group.id}>
                <summary>{group.name}<span aria-hidden="true" className="site-nav-chevron">⌄</span></summary>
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

function SiteHeaderWithParams({ publishedAt, showMcaPreview, hasPublishedEditorialArticles }: { publishedAt: string; showMcaPreview: boolean; hasPublishedEditorialArticles: boolean }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchKeyword = searchParams.get('q') ?? '';
  const currentSearch = searchParams.toString();
  return <SiteHeaderContent key={pathname + ':' + currentSearch} publishedAt={publishedAt} searchKeyword={searchKeyword} currentSearch={currentSearch} showMcaPreview={showMcaPreview} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />;
}

export function SiteHeader({ publishedAt, showMcaPreview = false, hasPublishedEditorialArticles = false }: { publishedAt: string; showMcaPreview?: boolean; hasPublishedEditorialArticles?: boolean }) {
  return <Suspense fallback={<SiteHeaderContent publishedAt={publishedAt} searchKeyword="" currentSearch="" showMcaPreview={showMcaPreview} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />}>
    <SiteHeaderWithParams publishedAt={publishedAt} showMcaPreview={showMcaPreview} hasPublishedEditorialArticles={hasPublishedEditorialArticles} />
  </Suspense>;
}
