import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime';
import { SiteHeader } from '../components/SiteHeader';

Object.assign(globalThis, { React });

const menuGroups = [
  { id: 'institutions', label: '找养老院', primaryHref: '/quanguo/cankao/', sections: [
    { label: '机构目录', links: [['全国机构名录', '/quanguo/pingtai/']] },
    { label: '机构参考', links: [['机构线索', '/quanguo/cankao/'], ['价格参考', '/quanguo/jiage/']] },
    { label: '资料核验', links: [['官方来源目录', '/quanguo/laiyuan/'], ['登记主体候选', '/quanguo/zhuti/'],
      ['已核对登记资料', '/quanguo/gongshang/'], ['来源与方法', '/rules/'], ['资料纠错', '/corrections/']] },
  ] },
  { id: 'services', label: '居家养老', primaryHref: '/quanguo/shequ/', sections: [
    { label: '居家服务', links: [['全国上门服务', '/quanguo/shangmen/'], ['全国服务记录', '/quanguo/shangmen/?view=records']] },
    { label: '社区服务与保障', links: [['社区养老设施', '/quanguo/shequ/'], ['长护险指南', '/quanguo/changhuxian/']] },
  ] },
  { id: 'guides', label: '养老指南', primaryHref: '/lanmu/kepu/', sections: [
    { label: '养老阅读', links: [['养老指南文章', '/lanmu/kepu/']] },
    { label: '办事与保障', links: [['办事指南总览', '/quanguo/banshi/'], ['个人办事事项', '/quanguo/banshi/#personal-items'], ['机构办事事项', '/quanguo/banshi/#org-items'], ['养老补贴指南', '/butie/']] },
    { label: '人才与安全', links: [['养老人才指南', '/rencai/'], ['安全教育', '/anquan/']] },
    { label: '选题规划', links: [['全国文章选题库', '/xuanti/']] },
  ] },
  { id: 'policy', label: '政策资讯', primaryHref: '/zhengce/', sections: [
    { label: '政策与规范', links: [['政策文件', '/zhengce/'], ['法律法规', '/zhengce/?type=fagui'], ['标准规范', '/zhengce/?type=biaozhun']] },
    { label: '公开资讯', links: [['官方资讯动态', '/zhengce/?type=zixun']] },
  ] },
] as const;

function renderHeader(pathname: string, query = ''): string {
  return renderToStaticMarkup(
    React.createElement(AppRouterContext.Provider, { value: { push: () => undefined } as never },
      React.createElement(PathnameContext.Provider, { value: pathname },
        React.createElement(SearchParamsContext.Provider, { value: new URLSearchParams(query) },
          React.createElement(SiteHeader, { publishedAt: '2026-11-21' })))),
  );
}

function getNav(html: string, device: 'desktop' | 'mobile'): string {
  const pattern = device === 'desktop'
    ? /<nav\b(?=[^>]*aria-label="主导航")(?=[^>]*class="site-desktop-nav")[^>]*>[\s\S]*?<\/nav>/
    : /<nav\b(?=[^>]*aria-label="移动端导航")[^>]*>[\s\S]*?<\/nav>/;
  return html.match(pattern)?.[0] ?? '';
}

function getLinks(nav: string): Array<{ label: string; href: string; attributes: string }> {
  return [...nav.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/g)].map(match => ({
    label: match[2].replace(/<[^>]*>/g, '').trim(),
    href: match[1].match(/\bhref="([^"]+)"/)?.[1] ?? '',
    attributes: match[1],
  }));
}

function normalizeDestination(href: string): string {
  const url = new URL(href, 'https://yanglaoxy.com');
  const path = url.pathname.replace(/\/$/, '') || '/';
  const query = [...url.searchParams.entries()].sort(([leftKey, leftValue], [rightKey, rightValue]) =>
    leftKey.localeCompare(rightKey) || leftValue.localeCompare(rightValue));
  return path + (query.length ? '?' + new URLSearchParams(query).toString() : '') + url.hash;
}

function getDesktopGroup(nav: string, id: string): string {
  const start = nav.indexOf(`data-nav-hover="${id}"`);
  if (start < 0) return '';
  const nextGroup = nav.indexOf('data-nav-hover="', start + 1);
  return nav.slice(start, nextGroup < 0 ? nav.indexOf('</nav>', start) : nextGroup);
}

function getMobileGroup(nav: string, label: string): string {
  const start = nav.indexOf(`<details class="site-mobile-nav-group"><summary>${label}`);
  if (start < 0) return '';
  const close = nav.indexOf('</details>', start);
  return close < 0 ? '' : nav.slice(start, close + '</details>'.length);
}

function getSections(group: string) {
  return [...group.matchAll(/<section\b[^>]*>([\s\S]*?)<\/section>/g)].map(match => ({
    label: match[1].match(/<h3\b[^>]*>([\s\S]*?)<\/h3>/)?.[1].trim() ?? '',
    destinations: getLinks(match[1]).map(link => normalizeDestination(link.href)),
  }));
}

function withMobilePrimarySection(group: typeof menuGroups[number]) {
  return group.sections.some(section => section.links.some(([, href]) => href === group.primaryHref))
    ? group.sections
    : [{ label: '栏目首页', links: [[`${group.label}首页`, group.primaryHref]] }, ...group.sections];
}

test('desktop and mobile group the same real destinations by user task', () => {
  const html = renderHeader('/');
  const desktop = getNav(html, 'desktop');
  const mobile = getNav(html, 'mobile');

  assert.notEqual(desktop, '');
  assert.notEqual(mobile, '');
  assert.match(desktop, /<a\b[^>]*href="\/"[^>]*>首页<\/a>/);

  for (const group of menuGroups) {
    const desktopGroup = getDesktopGroup(desktop, group.id);
    const directLink = getLinks(desktop).find(link => link.label === group.label && normalizeDestination(link.href) === normalizeDestination(group.primaryHref));
    assert.ok(directLink, `${group.label} has a direct desktop destination`);
    assert.match(directLink.attributes, /class="[^"]*site-nav-item/);

    const trigger = desktop.match(new RegExp(`<button\\b(?=[^>]*aria-controls="site-menu-${group.id}")(?=[^>]*aria-label="${group.label}更多栏目")([^>]*)>`));
    assert.ok(trigger, `${group.label} has a desktop menu button`);
    assert.match(trigger[1], /type="button"/);
    assert.match(trigger[1], /aria-expanded="false"/);

    const panel = desktop.match(new RegExp(`<div\\b(?=[^>]*id="site-menu-${group.id}")([^>]*)>`))?.[1] ?? '';
    assert.match(panel, /aria-hidden="true"/);
    assert.match(panel, /inert=""/);

    const mobileGroup = getMobileGroup(mobile, group.label);
    assert.notEqual(mobileGroup, '', `${group.label} has a mobile details group`);
    const expectedSections = group.sections.map(section => ({
      label: section.label,
      destinations: section.links.map(([, href]) => normalizeDestination(href)),
    }));
    assert.deepEqual(getSections(desktopGroup), expectedSections, `${group.label} desktop sections`);
    const expectedMobileSections = withMobilePrimarySection(group).map(section => ({
      label: section.label,
      destinations: section.links.map(([, href]) => normalizeDestination(href)),
    }));
    assert.deepEqual(getSections(mobileGroup), expectedMobileSections, `${group.label} mobile sections`);
  }

  const desktopPolicyGroup = getDesktopGroup(desktop, 'policy');
  const mobilePolicyGroup = getMobileGroup(mobile, '政策资讯');
  for (const [label, href] of [['政策文件', '/zhengce/'], ['官方资讯动态', '/zhengce/?type=zixun']]) {
    for (const group of [desktopPolicyGroup, mobilePolicyGroup]) {
      assert.ok(getLinks(group).some(link => link.label === label && normalizeDestination(link.href) === normalizeDestination(href)),
        `policy navigation includes ${label}`);
    }
  }

  const desktopDestinations = [...new Set(getLinks(desktop).map(link => normalizeDestination(link.href)))].sort();
  const mobileDestinations = [...new Set(getLinks(mobile).map(link => normalizeDestination(link.href)))].sort();
  assert.deepEqual(mobileDestinations, desktopDestinations);
  for (const link of [...getLinks(desktop), ...getLinks(mobile)]) {
    assert.ok(link.href, `${link.label} has a destination`);
    assert.doesNotMatch(link.attributes, /\brole="button"|\btabindex="-1"/i, link.label);
  }
});

test('the matching directory entry is current on its page and nested routes', () => {
  const routes = [
    { pathname: '/', query: '', activeHrefs: ['/'] },
    { pathname: '/quanguo/pingtai/', query: '', activeHrefs: ['/quanguo/pingtai/'] },
    { pathname: '/quanguo/pingtai/record-1/', query: '', activeHrefs: ['/quanguo/pingtai/'] },
    { pathname: '/quanguo/shequ/', query: '', activeHrefs: ['/quanguo/shequ/'] },
    { pathname: '/quanguo/banshi/', query: '', activeHrefs: ['/quanguo/banshi/'] },
    { pathname: '/zhengce/', query: '', activeHrefs: ['/zhengce/'] },
    { pathname: '/zhengce/', query: 'type=zixun', activeHrefs: ['/zhengce/?type=zixun'] },
    { pathname: '/zhengce/policy-1/', query: '', activeHrefs: ['/zhengce/'] },
  ];

  for (const { pathname, query, activeHrefs } of routes) {
    const html = renderHeader(pathname, query);
    const expected = activeHrefs.map(normalizeDestination).sort();
    for (const device of ['desktop', 'mobile'] as const) {
      const activeLinks = getLinks(getNav(html, device)).filter(link => /\baria-current="page"/.test(link.attributes));
      const activeDestinations = [...new Set(activeLinks.map(link => normalizeDestination(link.href)))].sort();
      assert.deepEqual(activeDestinations, expected, `${pathname}?${query} ${device}`);
    }
  }

  const html = renderHeader('/quanguo/shequ/');
  assert.match(getNav(html, 'desktop'), /<a\b(?=[^>]*href="\/quanguo\/shequ\/?")(?=[^>]*class="[^"]*is-current")[^>]*>居家养老<\/a>/);
});

test('guest disclosure links to a local login page and keeps public tasks available', () => {
  const html = renderHeader('/');
  assert.match(html, /aria-controls="site-menu-account"/);
  assert.match(html, /href="\/login\/?"[^>]*>用户登录/);
  assert.match(html, /访客浏览/);
  assert.doesNotMatch(html, /type="password"/);
});

test('comparison starts from selected institutions, not the site header', () => {
  for (const path of ['/', '/quanguo/jiage/', '/quanguo/duibi/']) {
    assert.ok(!getLinks(renderHeader(path)).some(({href}) => normalizeDestination(href) === '/quanguo/duibi'));
  }
});
