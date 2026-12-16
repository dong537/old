import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime';
import CommunityFacilitiesPage, { metadata } from '../app/quanguo/shequ/page';
import { CommunityFacilityDirectory } from '../components/CommunityFacilityDirectory';
import type { CommunityFacilityManifest } from '../lib/community-facility-types';
import manifestData from '../public/data/community-facilities/manifest.v1.json';
import initialData from '../public/data/community-facilities/initial.v1.json';

Object.assign(globalThis, { React });

function renderDirectory(query: string) {
  return renderToStaticMarkup(React.createElement(SearchParamsContext.Provider, {
    value: new URLSearchParams(query),
  }, React.createElement(CommunityFacilityDirectory, {
    manifest: manifestData as CommunityFacilityManifest,
    initialRecords: initialData.records,
  })));
}

test('community directory reads the current Next search parameters for its inputs and area', () => {
  const province = manifestData.provinces[1];
  const city = province.cities[1];
  const params = new URLSearchParams({ province: province.slug, city: city.slug, q: '  社区养老  ' });
  const html = renderDirectory(params.toString());

  assert.match(html, new RegExp(`<option value="${province.slug}" selected=""`));
  assert.match(html, new RegExp(`<option value="${city.slug}" selected=""`));
  assert.match(html, /id="community-query"[^>]*value="社区养老"/);
  assert.match(html, new RegExp(`${province.name} · ${city.label}</h2>`));
  assert.doesNotMatch(html, /上海君护健康管理有限公司/);
});

test('community directory normalizes invalid areas and limits the URL search input', () => {
  const province = manifestData.provinces[0];
  const city = province.cities[0];
  const params = new URLSearchParams({ province: 'unknown', city: 'unknown', q: `  ${'社'.repeat(90)}  ` });
  const html = renderDirectory(params.toString());

  assert.match(html, new RegExp(`<option value="${province.slug}" selected=""`));
  assert.match(html, new RegExp(`<option value="${city.slug}" selected=""`));
  assert.match(html, new RegExp(`id="community-query"[^>]*value="${'社'.repeat(80)}"`));
});

test('community facility directory renders its source snapshot and Dataset metadata', () => {
  const html = renderToStaticMarkup(React.createElement(CommunityFacilitiesPage));
  assert.equal(metadata.title, '全国社区养老服务设施目录');
  assert.match(html, /全国社区养老服务设施/);
  assert.match(html, /46,173 条/);
  assert.match(html, /上海君护健康管理有限公司/);
  assert.match(html, /2026 年 12 月 15 日/);
  assert.match(html, /社区养老服务设施资料快照/);
  assert.match(html, /"@type":"Dataset"/);
  assert.match(html, /https:\/\/yanglao\.mca\.gov\.cn/);
  assert.doesNotMatch(html, /PRIVATE-CONTACT|113\.123456|PRIVATE-REGISTRY/);
});
