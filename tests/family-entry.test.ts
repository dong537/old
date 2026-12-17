import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime';
import { headerSearchHref, SiteHeader } from '../components/SiteHeader';
import { catalog } from '../lib/catalog';
import GuangzhouPage from '../app/guangzhou/page';
import { HomeChannelPanel } from '../components/HomeChannelPanel';
import { renderHome } from './render-home';

Object.assign(globalThis, { React });

function withNavigation(pathname: string, query: string, child: React.ReactNode) {
  return React.createElement(AppRouterContext.Provider, { value: { push: () => undefined } as never },
    React.createElement(PathnameContext.Provider, { value: pathname },
      React.createElement(SearchParamsContext.Provider, { value: new URLSearchParams(query) }, child)));
}

test('site search starts with the current URL keyword', () => {
  const html = renderToStaticMarkup(withNavigation('/guangzhou/jigou/gz-000001/', 'q=颐福居',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  const input = html.match(/<input\b[^>]*id="site-q"[^>]*>/)?.[0];
  assert.ok(input, '全站搜索框应存在');
  assert.match(input, /value="颐福居"/);
});

test('directory header keeps the nationwide search available', () => {
  const html = renderToStaticMarkup(withNavigation('/guangzhou/jigou/', 'q=颐福居',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  assert.match(html, /<form\b[^>]*action="(?:\/eldercare)?\/quanguo\/pingtai\/?"/);
});

test('site search retains active Guangzhou filters while replacing the keyword', () => {
  const href = headerSearchHref('/guangzhou/jigou/', ' 新关键词 ', '/guangzhou/jigou/',
    '?q=旧词&district=越秀区&compare=gz-000001&advanceFee=yes&deposit=no&membershipFee=unknown&page=3');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.searchParams.get('q'), '新关键词');
  assert.equal(url.searchParams.get('district'), '越秀区');
  assert.equal(url.searchParams.get('compare'), 'gz-000001');
  assert.equal(url.searchParams.get('advanceFee'), 'yes');
  assert.equal(url.searchParams.get('deposit'), 'no');
  assert.equal(url.searchParams.get('membershipFee'), 'unknown');
  assert.equal(url.searchParams.has('page'), false);
});

test('searching nationwide from a legacy Guangzhou list drops regional-only filters', () => {
  const href = headerSearchHref('/quanguo/cankao/', ' 海珠 ', '/guangzhou/jigou/',
    '?district=越秀区&compare=gz-000001&deposit=yes&page=3');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.searchParams.get('q'), '海珠');
  assert.equal(url.searchParams.has('district'), false);
  assert.equal(url.searchParams.has('compare'), false);
  assert.equal(url.searchParams.has('deposit'), false);
});

test('header search from a static province page keeps the province', () => {
  const href = headerSearchHref('/quanguo/cankao/', ' 颐养 ',
    '/quanguo/cankao/sheng/p-e69f6da6173d/page/2/', '');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.pathname, '/quanguo/cankao/');
  assert.equal(url.searchParams.get('province'), 'p-e69f6da6173d');
  assert.equal(url.searchParams.get('q'), '颐养');
  assert.equal(url.searchParams.has('page'), false);
});

test('platform snapshot search keeps its source and active filters', () => {
  const href = headerSearchHref('/quanguo/pingtai/', ' 新词 ', '/quanguo/pingtai/BA7E6A754BB0A66AE053E897A6C0B507/',
    '?province=北京市&city=北京市&type=养老机构&page=3');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.pathname, '/quanguo/pingtai/');
  assert.equal(url.searchParams.get('q'), '新词');
  assert.equal(url.searchParams.get('province'), '北京市');
  assert.equal(url.searchParams.get('city'), '北京市');
  assert.equal(url.searchParams.get('type'), '养老机构');
  assert.equal(url.searchParams.has('page'), false);
});

test('platform detail header searches nationwide institutions', () => {
  const html = renderToStaticMarkup(withNavigation('/quanguo/pingtai/BA7E6A754BB0A66AE053E897A6C0B507/', 'q=颐养',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  assert.match(html, /<form\b[^>]*action="(?:\/eldercare)?\/quanguo\/pingtai\/?"/);
  assert.match(html, /<form\b[^>]*aria-label="搜索全国养老机构"/);
  assert.match(html, /<input\b[^>]*id="site-q"[^>]*value="颐养"/);
});

test('site search preserves the institution reference area and its category entry', () => {
  const html = renderToStaticMarkup(withNavigation('/quanguo/cankao/', '',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  assert.match(html, /<form\b[^>]*action="(?:\/eldercare)?\/quanguo\/cankao\/?"/);
  assert.match(html, /href="\/quanguo\/cankao"[^>]*>机构线索<\/a>/);
  const href = headerSearchHref('/quanguo/cankao/', ' 新词 ', '/quanguo/cankao/detail/',
    '?province=p-abc&city=c-def&id=qi-old-2&page=3');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.searchParams.get('q'), '新词');
  assert.equal(url.searchParams.get('province'), 'p-abc');
  assert.equal(url.searchParams.get('city'), 'c-def');
  assert.equal(url.searchParams.has('page'), false);
  assert.equal(url.searchParams.has('id'), false);
});

test('community facility search stays in its directory and retains the selected area', () => {
  const html = renderToStaticMarkup(withNavigation('/quanguo/shequ/', 'province=p-north&city=c-harbor&q=旧词',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  assert.match(html, /<form\b[^>]*action="(?:\/eldercare)?\/quanguo\/shequ\/?"/);
  assert.match(html, /aria-label="搜索社区养老设施"/);
  assert.match(html, /输入设施名称或地区/);
  assert.match(html, /href="\/quanguo\/shequ"[^>]*>社区养老设施<\/a>/);
  const href = headerSearchHref('/quanguo/shequ/', ' 新设施 ', '/quanguo/shequ/',
    '?province=p-north&city=c-harbor&page=3');
  const url = new URL(href, 'https://example.test');
  assert.equal(url.pathname, '/quanguo/shequ/');
  assert.equal(url.searchParams.get('q'), '新设施');
  assert.equal(url.searchParams.get('province'), 'p-north');
  assert.equal(url.searchParams.get('city'), 'c-harbor');
  assert.equal(url.searchParams.has('page'), false);
});

test('Guangzhou entry points to nationwide official records separately from candidates', () => {
  const html = renderToStaticMarkup(React.createElement(GuangzhouPage));
  assert.match(html, /查全国官方来源/);
  assert.match(html, /href="\/quanguo\/laiyuan"/);
  assert.match(html, /不代表全国完整机构名录/);
  assert.doesNotMatch(html, /href="\/guangdong\/jigou/);
  assert.match(html, /查全国机构线索/);
  assert.match(html, /href="\/quanguo\/cankao"/);
});

test('home starts with nationwide search and separates source types', () => {
  const home = renderHome();
  const form = home.match(/<form\b[^>]*action="(?:\/eldercare)?\/quanguo\/pingtai\/?"[^>]*>/)?.[0];
  assert.ok(form, '首页应直接提供民政部平台部分采集快照搜索');
  assert.match(home, /<input\b[^>]*name="q"[^>]*>/);
  assert.match(home, /不代表当前在营、空床或实时收费/);
  assert.match(home, /href="(?:\/eldercare)?\/quanguo\/cankao\/?"/);
  assert.doesNotMatch(home, /href="(?:\/eldercare)?\/quanguo\/cankao\/detail(?:\?|\/)/);
  assert.match(home, /地方官方来源/);
  assert.match(home, /登记主体候选/);
  assert.doesNotMatch(home, /href="(?:\/eldercare)?\/guangzhou\/jigou\/?"/);
  assert.match(form, /action="(?:\/eldercare)?\/quanguo\/pingtai\/?"/);
  assert.match(home, /民政部平台部分采集快照/);
});

test('home follows the observed portal order while keeping unsupported services explicit', () => {
  const home = renderHome();
  const institutionPanel = renderToStaticMarkup(React.createElement(HomeChannelPanel, {channel:'jigou'}));
  const order = ['id="home-hero"', 'aria-label="常用服务"', 'id="home-find"', 'id="home-advice"', 'id="home-verify"'];
  for (let index = 1; index < order.length; index++) {
    assert.ok(home.indexOf(order[index - 1]) < home.indexOf(order[index]), `wrong homepage section order: ${order[index]}`);
  }
  assert.match(institutionPanel, /aria-label="办事指南类别"/);
  assert.match(institutionPanel, /id="online-tab-personal" role="tab"[^>]*aria-selected="true"/);
  assert.match(institutionPanel, /办理前查机构来源线索/);
  assert.match(institutionPanel, /办理前核对资料日期/);
  assert.match(home, /role="group" aria-labelledby="home-province-heading"/);
  for (const heading of ['养老机构', '官方资讯', '每条资料，标明来源与时间']) {
    assert.match(home, new RegExp('<h2\\b[^>]*>' + heading + '</h2>'));
  }
  assert.match(institutionPanel, /<h2\b[^>]*>办事指南<\/h2>/);
  const shortcuts = home.match(/<nav\b[^>]*aria-label="常用服务"[\s\S]*?<\/nav>/)?.[0] ?? '';
  for (const route of ['pingtai', 'shangmen', 'jiage', 'changhuxian', 'banshi']) {
    assert.match(shortcuts, new RegExp('href="(?:/eldercare)?/quanguo/' + route + '/?"'));
  }
  assert.doesNotMatch(home, /养老地图分类|elderlyCareMap|机构地图点位/);
  assert.doesNotMatch(home, /本站整理机构备案、等级评定等事项口径/);
  assert.doesNotMatch(home, /预约成功|当前空床|立即申领/);
});

test('header keeps institution and source verification links in their task menus', () => {
  const header = renderToStaticMarkup(withNavigation('/', '',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  assert.match(header, /<summary[^>]*>[\s\S]*?网站导航[\s\S]*?<\/summary>/);
  assert.match(header, /找养老院/);
  assert.match(header, /资料核验/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/cankao\/?"[^>]*>机构线索<\/a>/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/laiyuan\/?"[^>]*>官方来源目录<\/a>/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/zhuti\/?"[^>]*>登记主体候选<\/a>/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/pingtai\/?"[^>]*>全国机构名录<\/a>/);
  assert.doesNotMatch(header, /广州机构名录/);
  assert.doesNotMatch(header, /<button[^>]*disabled/);
  assert.doesNotMatch(header, /<form\b[^>]*class="[^"]*site-header-search/); // 首页检索由主内容提供，避免重复搜索框。
});

test('header keeps a compact set of task categories on desktop and mobile', () => {
  const header = renderToStaticMarkup(withNavigation('/', '',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  const desktop = header.match(/<nav aria-label="主导航"[\s\S]*?<\/nav>/)?.[0] ?? '';
  const groups = [...desktop.matchAll(/<button\b(?=[^>]*aria-controls="site-menu-[^"]+")(?=[^>]*aria-label="([^"]+)更多栏目")[^>]*>/g)]
    .map(match => match[1]);
  assert.deepEqual(groups, ['找养老院', '居家养老', '养老指南', '政策资讯']);
  assert.match(desktop, /^<nav\b[^>]*><a\b[^>]*>首页<\/a>/);
  const desktopLinks = [...desktop.matchAll(/<a\b([^>]*)>([^<]*)<\/a>/g)].map(match => ({
    attributes: match[1],
    label: match[2],
    href: match[1].match(/\bhref="([^"]+)"/)?.[1] ?? '',
  }));
  for (const [label, href] of [['找养老院', '/quanguo/cankao'], ['居家养老', '/quanguo/shequ'],
    ['养老指南', '/lanmu/kepu'], ['政策资讯', '/zhengce']]) {
    const expected = new URL(href, 'https://yanglaoxy.com');
    const link = desktopLinks.find(candidate => {
      const destination = new URL(candidate.href, 'https://yanglaoxy.com');
      return candidate.label === label && destination.pathname === expected.pathname && destination.search === expected.search && destination.hash === expected.hash;
    });
    assert.ok(link, `${label} has a direct primary destination`);
    assert.match(link.attributes, /class="[^"]*site-nav-item/);
  }
  assert.doesNotMatch(header, /type=all|全部政策与资讯/);
  assert.match(header, /href="(?:\/eldercare)?\/zhengce\/?"[^>]*>政策文件<\/a>/);
  assert.match(header, /href="(?:\/eldercare)?\/zhengce\/?\?type=zixun"[^>]*>官方资讯动态<\/a>/);
  for (const href of ['/quanguo/pingtai', '/quanguo/cankao', '/quanguo/shequ', '/quanguo/shangmen', '/quanguo/changhuxian',
    '/anquan', '/butie', '/rencai', '/quanguo/jiage', '/quanguo/cankao', '/quanguo/laiyuan',
    '/quanguo/zhuti', '/quanguo/gongshang', '/rules', '/corrections']) {
    assert.ok(header.includes('href="' + href + '"'), href);
  }
  assert.doesNotMatch(header, /行业新闻|\/zixun\/|榜单发布说明/);
  assert.doesNotMatch(header, /东营|移动端 App|用户中心|href="#"/);
  assert.doesNotMatch(header, /aria-label="本站资料入口"/);
  assert.doesNotMatch(header, /机构对比|\/quanguo\/duibi/);
  const mobile = header.match(/<nav aria-label="移动端导航"[\s\S]*?<\/nav>/)?.[0] ?? '';
  const mobileGroups = [...mobile.matchAll(/<summary>([^<]+)<span/g)].map(match => match[1]);
  assert.deepEqual(mobileGroups, groups);
  for (const href of ['/zhengce', '/anquan', '/quanguo/banshi#personal-items', '/butie', '/rencai', '/corrections']) {
    assert.ok(mobile.includes('href="' + href + '"'), href);
  }
});

test('header groups available pages by the current task categories', () => {
  const header = renderToStaticMarkup(withNavigation('/', '',
    React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
  const desktop = header.match(/<nav aria-label="主导航"[\s\S]*?<\/nav>/)?.[0] ?? '';
  const labels = ['首页', '找养老院', '机构目录', '全国机构名录', '机构参考', '机构线索', '价格参考',
    '资料核验', '官方来源目录', '登记主体候选', '已核对登记资料', '来源与方法', '资料纠错',
    '居家养老', '居家服务', '全国上门服务', '全国服务记录', '社区服务与保障', '社区养老设施', '长护险指南',
    '养老指南', '养老阅读', '养老指南文章', '办事与保障', '办事指南总览', '个人办事事项', '机构办事事项', '养老补贴指南', '人才与安全', '养老人才指南', '安全教育', '选题规划', '全国文章选题库',
    '政策资讯', '政策与规范', '政策文件', '法律法规', '标准规范', '公开资讯', '官方资讯动态'];
  for (const label of labels) {
    assert.ok(desktop.includes(label), label);
  }
  for (let index = 1; index < labels.length; index++) {
    assert.ok(desktop.indexOf(labels[index - 1]) < desktop.indexOf(labels[index]), labels[index]);
  }
  assert.match(desktop, /href="(?:\/eldercare)?\/quanguo\/pingtai\/?"/);
  assert.match(desktop, /href="(?:\/eldercare)?\/rules\/?"/);
  for (const [route, label] of [['shangmen', '全国上门服务'], ['changhuxian', '长护险指南'], ['jiage', '价格参考']]) {
    assert.match(desktop, new RegExp('href="(?:/eldercare)?/quanguo/' + route + '/?"[^>]*>' + label + '</a>'));
  }
  assert.doesNotMatch(desktop, /待开放|aria-disabled/);
  assert.doesNotMatch(desktop, /养老地图|elderlyCareMap/);
  assert.doesNotMatch(desktop, /target="_blank"/);
  assert.doesNotMatch(desktop, /yanglao\.mca\.gov\.cn/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/laiyuan\/?"/);
  assert.match(header, /href="(?:\/eldercare)?\/quanguo\/zhuti\/?"/);
});

test('available pages keep their menu entry active with the appropriate search scope', () => {
  for (const [route, label, searchRoute] of [['shangmen', '全国上门服务', '/quanguo/shangmen'], ['changhuxian', '长护险指南', '/quanguo/pingtai'], ['jiage', '价格参考', '/quanguo/jiage']]) {
    const html = renderToStaticMarkup(withNavigation('/quanguo/' + route + '/', '',
      React.createElement(SiteHeader, { publishedAt: catalog.source.publishedAt })));
    assert.match(html, new RegExp('<a\\b(?=[^>]*aria-current="page")(?=[^>]*href="/quanguo/' + route + '")[^>]*>' + label + '</a>'));
    assert.match(html, new RegExp('<form\\b[^>]*action="(?:/eldercare)?' + searchRoute + '/?"'));
  }
});
