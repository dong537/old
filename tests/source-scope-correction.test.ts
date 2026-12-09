import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import HomePage from '../app/page';
import RulesPage from '../app/rules/page';
import CorrectionPage from '../app/corrections/page';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { summarizeMcaCatalog } from '../lib/mca-catalog-scope';
import { correctionFormHref } from '../lib/correction-channel';
import { McaPublicDirectoryContent } from '../components/McaPublicDirectoryView';

Object.assign(globalThis, { React });

test('主目录统一使用合并平台 ID 和有详情 ID 的不同口径', () => {
  const manifest = mcaCatalogLoader.getManifest();
  const scope = summarizeMcaCatalog(manifest);
  assert.equal(scope.recordCount, manifest.recordCount);
  assert.equal(scope.detailCount, manifest.detailCount);
  assert.equal(scope.indexOnlyCount, manifest.recordCount - manifest.detailCount);
  assert.equal(scope.csvRowCount, manifest.csvRowCount);
  assert.equal(scope.csvStaleCount, manifest.csvStaleCount);
  assert.equal(scope.csvExportDate, manifest.csvExportDate);
  assert.equal(scope.nationalComplete, false);
  assert.equal(scope.currentStatusVerified, false);
});

test('首页与方法论使用同一清单并解释非全量、非当前状态', () => {
  const scope = summarizeMcaCatalog(mcaCatalogLoader.getManifest());
  const home = renderToStaticMarkup(React.createElement(HomePage));
  const rules = renderToStaticMarkup(React.createElement(RulesPage));
  for (const html of [home, rules]) {
    assert.ok(html.includes(scope.recordCount.toLocaleString('zh-CN') + ' 条去重平台记录'));
    assert.ok(html.includes(scope.detailCount.toLocaleString('zh-CN') + ' 条有详情'));
    assert.ok(html.includes(scope.indexOnlyCount.toLocaleString('zh-CN') + ' 条仅有索引'));
    assert.match(html, /非全国全量|不代表全国全量/);
    assert.match(html, /不代表当前在营/);
  }
});

test('平台目录同样区分有详情与仅有索引的数量', () => {
  const manifest = mcaCatalogLoader.getManifest();
  const scope = summarizeMcaCatalog(manifest);
  const html = renderToStaticMarkup(React.createElement(McaPublicDirectoryContent, {
    manifest, records: mcaCatalogLoader.getIndex().records, params: new URLSearchParams(),
  }));
  assert.ok(html.includes(scope.recordCount.toLocaleString('zh-CN') + ' 条去重平台记录'));
  assert.ok(html.includes(scope.detailCount.toLocaleString('zh-CN') + ' 条有详情'));
  assert.ok(html.includes(scope.indexOnlyCount.toLocaleString('zh-CN') + ' 条仅有索引'));
  assert.ok(html.includes(scope.csvStaleCount.toLocaleString('zh-CN') + ' 条待刷新'));
});

test('机构纠错链接留在站内并带入机构、记录编号和页面地址', () => {
  const id = 'BA7E6A754BB0A66AE053E897A6C0B507';
  const href = correctionFormHref({
    institutionName: '测试养老院',
    recordId: id,
    pageUrl: '/quanguo/pingtai/' + id + '/',
  });
  const url = new URL(href, 'https://example.test');
  assert.equal(url.origin, 'https://example.test');
  assert.equal(url.pathname, '/corrections/');
  assert.equal(url.searchParams.get('institution'), '测试养老院');
  assert.equal(url.searchParams.get('record'), id);
  assert.equal(url.searchParams.get('page'), '/quanguo/pingtai/' + id + '/');
  assert.doesNotMatch(url.href, /github|phone|contact|health|身份证/i);
});

test('纠错说明页清楚说明站内渠道、暂不可提交和证据核实', () => {
  const html = renderToStaticMarkup(React.createElement(CorrectionPage));
  assert.match(html, /无需注册或登录/);
  assert.match(html, /暂不可提交/);
  assert.match(html, /身份证|病历/);
  assert.match(html, /机构名称/);
  assert.match(html, /参考资料/);
  assert.match(html, /核实/);
  assert.doesNotMatch(html, /GitHub|issues\/new|平台 ID/i);
});
