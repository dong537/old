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

test('national platform preview detail keeps the institution category and correct entry active', () => {
  const html = renderHeader('/quanguo/mca-preview/detail/');
  const desktop = html.match(/<nav aria-label="主导航"[\s\S]*?<\/nav>/)?.[0] ?? '';
  assert.doesNotMatch(desktop, /<a\b(?=[^>]*aria-current="page")(?=[^>]*href="\/quanguo\/pingtai")[^>]*>全国机构资料<\/a>/);
  assert.match(desktop, /<button\b(?=[^>]*aria-controls="site-menu-institutions")(?=[^>]*class="site-nav-item site-nav-feedback is-current")[^>]*>/);
  assert.match(desktop, /<a\b(?=[^>]*aria-current="page")(?=[^>]*href="\/quanguo\/mca-preview")[^>]*>全国平台本机预览<\/a>/);
  assert.doesNotMatch(desktop, /<a\b(?=[^>]*aria-current="page")(?=[^>]*href="\/")[^>]*>首页<\/a>/);
});

test('desktop and mobile navigation share one set of available entry points', () => {
  const html = renderHeader('/');
  for (const name of ['主导航', '移动端导航']) {
    assert.ok(html.includes('aria-label="' + name + '"'));
  }
  for (const id of ['institutions', 'services', 'policy', 'resources']) {
    assert.ok(html.includes('aria-controls="site-menu-' + id + '"'));
  }
  assert.equal((html.match(/href="\/quanguo\/mca-preview"/g) ?? []).length, 2);
  const institutionMenu = html.match(/<div id="site-menu-institutions"[\s\S]*?<\/div>/)?.[0] ?? '';
  const resourcesMenu = html.match(/<div id="site-menu-resources"[\s\S]*?<\/div>/)?.[0] ?? '';
  assert.match(institutionMenu, /全国平台本机预览/);
  assert.doesNotMatch(resourcesMenu, /全国平台本机预览/);
  assert.match(html, /site-menu-resources"[^>]*class="site-nav-panel site-dropdown site-dropdown-list site-dropdown-right/);
});

test('available policy materials share a vertical menu without an all-materials or news placeholder link', () => {
  const html = renderHeader('/');
  const desktopPolicy = html.match(/<div id="site-menu-policy"[\s\S]*?<\/div>/)?.[0] ?? '';

  for (const label of ['政策文件', '法律法规', '标准规范', '官方资讯动态', '安全教育']) {
    assert.ok(desktopPolicy.includes(label), label);
    assert.ok((html.match(new RegExp('>' + label + '<\\/a>', 'g')) ?? []).length >= 2, label);
  }
  assert.match(desktopPolicy, /site-dropdown-list/);
  assert.doesNotMatch(html, /全部资料/);
  assert.doesNotMatch(html, /\/zixun\//);
  assert.doesNotMatch(html, /行业新闻/);
  assert.match(html, /class="site-mobile-nav-group"/);
  assert.match(html, /aria-label="移动端导航"[\s\S]*?资料核验/);
  assert.match(html, /id="site-menu-services"[\s\S]*?广州服务记录[\s\S]*?个人办事事项[\s\S]*?养老补贴指南[\s\S]*?养老人才指南/);
  assert.match(html, /aria-label="移动端导航"[\s\S]*?全国平台本机预览/);
});

test('policy category links follow the active query and hash menu links follow their page', () => {
  const policy = renderHeader('/zhengce/', '?type=fagui');
  const help = renderHeader('/quanguo/banshi/');
  assert.match(policy, /<a\b(?=[^>]*href="\/zhengce\/?\?type=fagui")(?=[^>]*aria-current="page")[^>]*>法律法规<\/a>/);
  assert.match(help, /<a\b(?=[^>]*href="\/quanguo\/banshi\/?#personal-items")(?=[^>]*aria-current="page")[^>]*>个人办事事项<\/a>/);
});

test('desktop dropdown panels are present for motion but not interactive when collapsed', () => {
  const html = renderHeader('/');
  for (const id of ['site-menu-institutions', 'site-menu-policy', 'site-menu-resources']) {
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
  for (const [key, id] of [['institutions', 'site-menu-institutions'], ['policy', 'site-menu-policy'], ['resources', 'site-menu-resources']]) {
    const wrapper = html.indexOf('data-nav-hover="' + key + '"');
    const button = html.indexOf('aria-controls="' + id + '"');
    const panel = html.indexOf('id="' + id + '"');
    assert.ok(wrapper >= 0 && wrapper < button && button < panel, key);
  }
  assert.match(html, /<details class="site-nav-mobile"/);
});
