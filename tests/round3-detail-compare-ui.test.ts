import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { McaPublicDetailView } from '../components/McaPublicDetailView';
import { compareRows } from '../components/mca-compare-data';
import { mcaPublicLoader } from '../lib/mca-public-static';

const sampledId = 'BA7E6A754BB0A66AE053E897A6C0B507';

function renderDetail() {
  const record = mcaPublicLoader.getIndex().records.find(item => item.mcaId === sampledId);
  const detail = mcaPublicLoader.getDetail(sampledId);
  assert.ok(record && detail);
  return renderToStaticMarkup(React.createElement(McaPublicDetailView, {
    record,
    detail,
    manifest: mcaPublicLoader.getManifest(),
  }));
}

test('round 3 detail uses the approved portal breadcrumb, hero and section navigation', () => {
  const html = renderDetail();
  assert.match(html, /class="[^"]*detail-breadcrumb[^"]*"/);
  assert.match(html, /class="[^"]*detail-hero[^"]*"/);
  assert.match(html, /aria-label="机构详情章节"/);
  for (const label of ['基本信息', '收费标准', '服务内容', '设施条件', '数据来源']) {
    assert.ok(html.includes(label), `详情页缺少 ${label}`);
  }
  assert.match(html, /加入对比/);
  assert.match(html, /查看机构咨询方式/);
});

test('round 4 detail keeps the visible chapter order aligned with the document and removes decorative arrows', () => {
  const html = renderDetail();
  const nav = html.slice(html.indexOf('aria-label="机构详情章节"'), html.indexOf('</nav>', html.indexOf('aria-label="机构详情章节"')));
  assert.ok(nav.indexOf('收费标准') < nav.indexOf('基本信息'), '章节导航应与正文先收费、后基本信息的顺序一致');
  assert.match(html, /查看收费标准/);
  assert.match(html, /查看服务内容/);
  assert.match(html, /查看资料来源/);
  assert.doesNotMatch(html, /看费用明细 ↓|查看服务信息 ↓|看来源与引用 ↓/);
});

test('comparison table covers nature, fee units, services, facilities and provenance', () => {
  const labels = compareRows.map(([, label]) => label);
  for (const label of ['机构性质', '月总费用', '床位费', '护理费', '膳食费', '服务项目', '设施与相关标签', '资料来源与采集日期']) {
    assert.ok(labels.includes(label as never), `对比表缺少 ${label}`);
  }
});

test('comparison view exposes removal, clear and sticky mobile comparison affordances', async () => {
  const fs = await import('node:fs');
  const text = fs.readFileSync(new URL('../components/McaCompareView.tsx', import.meta.url), 'utf8');
  const css = fs.readFileSync(new URL('../app/content-pages.css', import.meta.url), 'utf8');
  assert.match(text, /清空对比/);
  assert.match(text, /sticky left-0/);
  assert.match(text, /overflow-x-auto/);
  assert.match(text, /aria-describedby="compare-scroll-help"/);
  assert.match(text, /className="compare-sticky-head"/);
  assert.doesNotMatch(text, />← \{filtered/);
  assert.doesNotMatch(text, /查看本站档案 →/);
  assert.match(css, /\.compare-sticky-head th\s*\{[^}]*position:\s*sticky/s);
});
