import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime';
import { SiteHeader } from '../components/SiteHeader';

Object.assign(globalThis, { React });

function renderHeader(pathname: string, search = ''): string {
  return renderToStaticMarkup(
    React.createElement(AppRouterContext.Provider, { value: { push: () => undefined } as never },
      React.createElement(PathnameContext.Provider, { value: pathname },
        React.createElement(SearchParamsContext.Provider, { value: new URLSearchParams(search) },
          React.createElement(SiteHeader, { publishedAt: '2026-11-21', showMcaPreview: true })))),
  );
}

test('national platform institution detail keeps the institution category active in the shared navigation', () => {
  const html = renderHeader('/quanguo/mca-preview/detail/');
  const desktop = html.match(/<nav aria-label="主导航"[\s\S]*?<\/nav>/)?.[0] ?? '';
  assert.match(desktop, /<a\b(?=[^>]*aria-current="page")(?=[^>]*href="\/quanguo\/pingtai")[^>]*>找养老机构<\/a>/);
  assert.doesNotMatch(desktop, /<a\b(?=[^>]*aria-current="page")(?=[^>]*href="\/")[^>]*>首页<\/a>/);
});

test('desktop and mobile navigation retain institution, policy and source entry points', () => {
  const html = renderHeader('/');
  for (const name of ['主导航', '移动端导航', '移动端资料入口']) {
    assert.ok(html.includes('aria-label="' + name + '"'));
  }
  for (const id of ['institutions', 'policy', 'sources', 'help']) {
    assert.ok(html.includes('aria-controls="site-menu-' + id + '"'));
  }
});

test('policy and industry news dropdowns expose their category links on desktop and mobile', () => {
  const html = renderHeader('/');
  const desktopPolicy = html.match(/<div id="site-menu-policy"[\s\S]*?<\/div>/)?.[0] ?? '';
  const desktopNews = html.match(/<div id="site-menu-news"[\s\S]*?<\/div>/)?.[0] ?? '';

  for (const label of ['政策文件', '法律法规', '标准规范', '全部资料']) {
    assert.ok(desktopPolicy.includes(label), label);
    assert.ok((html.match(new RegExp('>' + label + '<\\/a>', 'g')) ?? []).length >= 2, label);
  }
  assert.match(desktopNews, /官方资讯动态|全部资讯/);
  assert.match(html, /class="site-mobile-nav-group"/);
  assert.match(html, /aria-label="移动端导航"[\s\S]*?行业新闻/);
});

test('policy category links follow the active query and hash menu links follow their page', () => {
  const policy = renderHeader('/zhengce/', '?type=fagui');
  const help = renderHeader('/quanguo/banshi/');
  assert.match(policy, /<a\b(?=[^>]*href="\/zhengce\/?\?type=fagui")(?=[^>]*aria-current="page")[^>]*>法律法规<\/a>/);
  assert.match(help, /<a\b(?=[^>]*href="\/quanguo\/banshi\/?#personal-items")(?=[^>]*aria-current="page")[^>]*>办事咨询与官方渠道<\/a>/);
});

test('desktop dropdown panels are present for motion but not interactive when collapsed', () => {
  const html = renderHeader('/');
  for (const id of ['site-menu-institutions', 'site-menu-policy', 'site-menu-sources']) {
    const tag = html.match(new RegExp('<div id="' + id + '"[^>]*>'))?.[0] ?? '';
    assert.match(tag, /data-nav-panel="closed"/);
    assert.match(tag, /aria-hidden="true"/);
    assert.match(tag, /\binert=""/);
    assert.doesNotMatch(tag, /class="hidden /);
  }
  assert.match(html, /<details class="site-nav-mobile"/);
  assert.match(html, /class="site-nav-chevron/);
});

test('desktop category triggers share a hover boundary with their panels', () => {
  const html = renderHeader('/');
  for (const [key, id] of [['institutions', 'site-menu-institutions'], ['policy', 'site-menu-policy'], ['sources', 'site-menu-sources']]) {
    const wrapper = html.indexOf('data-nav-hover="' + key + '"');
    const button = html.indexOf('aria-controls="' + id + '"');
    const panel = html.indexOf('id="' + id + '"');
    assert.ok(wrapper >= 0 && wrapper < button && button < panel, key);
  }
  assert.match(html, /<details class="site-nav-mobile"/);
});
