import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { HomeRegionDirectory } from '../components/HomeRegionDirectory';
import { referenceRecordsWithDetailIds } from '../lib/institution-reference-search';
import type { ReferenceIndexRecord, ReferenceManifest } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });

const records: ReferenceIndexRecord[] = Array.from({ length: 12 }, (_, index) => ({
  id: 'qi-source-' + (index + 2),
  sourceRow: index + 2,
  name: '养老机构' + (index + 1),
  region: '广东省广州市天河区',
  address: '天河路' + (index + 1) + '号',
  beds: index,
  chunk: 'chunk-001.v1.json',
}));

const manifest: ReferenceManifest = {
  schemaVersion: 1,
  snapshotId: 'v1-test',
  receivedAt: '2026-12-01',
  rowCount: 15,
  source: { title: '养老机构信息表', sha256: 'a'.repeat(64), asOf: null },
  provinces: [
    { slug: 'guangdong', name: '广东省', count: 14, cities: [
      { slug: 'guangzhou', name: '广州市', count: 12, indexPath: 'guangdong/guangzhou/index.v1.json' },
      { slug: 'shenzhen', name: '深圳市', count: 2, indexPath: 'guangdong/shenzhen/index.v1.json' },
    ] },
    { slug: 'beijing', name: '北京市', count: 1, cities: [
      { slug: 'beijing', name: '北京市', count: 1, indexPath: 'beijing/beijing/index.v1.json' },
    ] },
  ],
};

function renderDirectory() {
  return renderToStaticMarkup(React.createElement(HomeRegionDirectory, {
    manifest,
    initialProvinceSlug: 'guangdong',
    initialCitySlug: 'guangzhou',
    initialRecords: referenceRecordsWithDetailIds(records).slice(0, 10),
  }));
}

test('homepage region filters are buttons and the default city shows ten local results', () => {
  const html = renderDirectory();

  assert.match(html, /role="group" aria-labelledby="home-province-heading"/);
  assert.match(html, /role="group" aria-labelledby="home-city-heading"/);
  assert.match(html, /id="home-province-heading">省份/);
  assert.match(html, /id="home-city-heading">城市/);
  assert.match(html, /<button[^>]*aria-pressed="true"[^>]*>广东省<\/button>/);
  assert.match(html, /<button[^>]*aria-pressed="true"[^>]*>广州市<\/button>/);
  assert.equal([...html.matchAll(/class="home-region-result"/g)].length, 10);
  assert.match(html, /养老机构10/);
  assert.doesNotMatch(html, /养老机构11/);
  assert.doesNotMatch(html, /href="\/quanguo\/cankao\/\?province=/);
  assert.match(html, /href="\/quanguo\/cankao\/detail\/?\?province=guangdong&amp;city=guangzhou&amp;id=qi-source-2&amp;from=%2F%3Fprovince%3Dguangdong%26city%3Dguangzhou%26page%3D1"/);
  assert.doesNotMatch(html, /href="#"/);
  assert.doesNotMatch(html, /href="\/quanguo\/cankao\/sheng\//);
  assert.match(html, /aria-label="机构线索分页"/);
  assert.match(html, /<button type="button" disabled="">上一页<\/button><span>第 1 \/ 2 页<\/span><button type="button">下一页<\/button>/);
});
