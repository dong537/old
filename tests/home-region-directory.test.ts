import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { HomeRegionDirectory } from '../components/HomeRegionDirectory';

import type { ReferenceManifest } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });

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
  }));
}

test('homepage province links land on the first city and city links land on their own directory', () => {
  const html=renderDirectory();
  assert.match(html,/role="group" aria-labelledby="home-province-heading"/);
  assert.match(html,/role="group" aria-labelledby="home-city-heading"/);
  assert.match(html,/aria-current="location" href="\/quanguo\/cankao\/?\?province=guangdong&amp;city=guangzhou">广东省<\/a>/);
  assert.match(html,/href="\/quanguo\/cankao\/?\?province=guangdong&amp;city=shenzhen">深圳市<\/a>/);
  assert.match(html,/href="\/quanguo\/cankao\/?\?province=beijing&amp;city=beijing">北京市<\/a>/);
  assert.doesNotMatch(html,/\/detail|结果|分页|<button/);
});