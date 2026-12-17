import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime';
import { SiteHeader, headerSearchHref } from '../components/SiteHeader';
import { queryTopicBank } from '../lib/topic-bank';
import { buildPolicyDirectoryItems, queryPolicyDirectory } from '../lib/policy-directory';
import { filterMcaPreviewRecords } from '../lib/mca-preview-ui';
import { filterPriceReference } from '../lib/price-reference';

Object.assign(globalThis, { React });

test('header uses the page search scope for topic, price and safety, and preserves only scoped filters', () => {
  for (const [path, description, filters] of [
    ['/xuanti/', '搜索当前选题分类', 'category=city-articles'],
    ['/quanguo/jiage/', '搜索养老机构月费', 'province=湖南省&city=长沙市'],
    ['/anquan/', '搜索安全教育资料标题', ''],
  ]) {
    const html = renderToStaticMarkup(
      React.createElement(AppRouterContext.Provider, { value: { push: () => undefined } as never },
        React.createElement(PathnameContext.Provider, { value: path },
          React.createElement(SearchParamsContext.Provider, { value: new URLSearchParams(filters) },
            React.createElement(SiteHeader, { publishedAt: '2026-11-22' })))));
    assert.ok(html.includes('aria-label="' + description + '"'));
    assert.ok(html.includes('action="' + path + '"') || html.includes('action="/eldercare' + path + '"'));
    const href = new URL(headerSearchHref(path, '  颐养 ', path, '?' + filters + '&page=4&from=elsewhere'), 'https://example.test');
    for (const [key, value] of new URLSearchParams(filters)) assert.equal(href.searchParams.get(key), value);
    assert.equal(href.searchParams.get('q'), '颐养');
    assert.equal(href.searchParams.has('page'), false);
    assert.equal(href.searchParams.has('from'), false);
  }
});

test('topic search matches real fields only, handles mixed-width terms, and permits AND across fields', () => {
  const rows = [{ title: '照护中心ABC', topic: '费用合同', city: '广州市' }];
  assert.equal(queryTopicBank(rows, { q: '广州 ＡＢＣ' }).total, 1);
  assert.equal(queryTopicBank(rows, { q: 'ABC费用' }).total, 0);
  assert.equal(queryTopicBank(rows, { q: '广 州' }).total, 1);
});

test('policy document numbers can be pasted with ASCII brackets and terms need not be in the same field', () => {
  const items = buildPolicyDirectoryItems([{ id:'a', section:'zhengce', title:'养老服务管理办法', source:'民政部', docNo:'民发〔2026〕1号', content:'' }]);
  assert.equal(queryPolicyDirectory(items, { q:'民发[2026]1号' }).total, 1);
  assert.equal(queryPolicyDirectory(items, { q:'民政部 管理办法' }).total, 1);
  assert.equal(queryPolicyDirectory(items, { q:'政策以外' }).total, 0);
});

test('public directory finds a region from its record even when its address does not repeat the city', () => {
  const records = [
    { mcaId: 'a', name:'颐 养 ABC', address:'幸福路18号', regionPath:'湖南省/长沙市/雨花区', facilityTypeLabel:null },
    { mcaId: 'b', name:'颐养 ABC', address:'长江路20号', regionPath:'湖北省/武汉市/武昌区', facilityTypeLabel:null },
  ];
  const result = filterMcaPreviewRecords(records, new URLSearchParams({ q: '长沙市 ＡＢＣ' }));
  assert.deepEqual(result.items.map(item => item.mcaId), ['a']);
});

test('price independently matches region and institution terms while retaining its province filter', () => {
  const records = [
    { id:'a', name:'颐养中心', address:'幸福路18号', province:'湖南省', city:'长沙市', region:'湖南省 · 长沙市 · 雨花区', min:1000, max:2500, updatedAt:'2026-11-26', needsRefresh:false },
    { id:'b', name:'颐养中心', address:'幸福路18号', province:'湖北省', city:'武汉市', region:'湖北省 · 武汉市 · 武昌区', min:1000, max:2500, updatedAt:'2026-11-26', needsRefresh:false },
  ];
  assert.deepEqual(filterPriceReference(records, new URLSearchParams({ q:'长沙 颐养', province:'湖南省' })).records.map(item=>item.id), ['a']);
  assert.equal(filterPriceReference(records, new URLSearchParams({ q:'长沙 颐养', province:'湖北省' })).total, 0);
});
