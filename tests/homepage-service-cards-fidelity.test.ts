import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import HomePage from '../app/page';

Object.assign(globalThis, { React });

test('首页保留全国检索、费用、服务及独立来源入口', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.equal([...html.matchAll(/role="search"/g)].length, 1);
  assert.match(html, /action="\/quanguo\/pingtai\/?"/);
  for (const route of ['banshi', 'cankao', 'laiyuan', 'zhuti']) {
    assert.match(html, new RegExp('href="/quanguo/' + route + '/?"'));
  }
  assert.match(html, /href="\/zhengce\/?"/);
  assert.doesNotMatch(html, /aria-label="搜索快捷入口"|class="[^"]*home-service-bar/);
  assert.doesNotMatch(html, /href="#"/);
  assert.match(html, /<input\b(?=[^>]*name="q")(?=[^>]*maxLength="80")/i);
  assert.doesNotMatch(html, /尚未开放|建设中|预约成功|当前空床/);
});

test('首页地区线索与平台历史快照保持来源边界', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.match(html, /href="\/quanguo\/cankao\/detail\?/);
  assert.match(html, /非全国全量/);
  assert.match(html, /不代表当前在营、空床或实时收费/);
  assert.match(html, /资料快照日期/);
  assert.doesNotMatch(html, /来源表导出日期|CSV 文件日期/);
  assert.equal([...html.matchAll(/<h1\b/g)].length, 1);
});

test('首页隐藏资料解读并提供政策咨询与可操作的办事页签', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.doesNotMatch(html, /资料解读|longtan-zhaoru-bed-fee-source-guide/);
  assert.match(html, /<h2 id="home-policy-title">政策咨询<\/h2>/);
  assert.match(html, /href="\/zhengce\/?"/);
  assert.match(html, /href="\/quanguo\/banshi\/?"/);
  assert.match(html, /id="online-tab-personal" role="tab"[^>]*aria-selected="true"/);
  assert.doesNotMatch(html, /本站不接收申请/);
});

test('首页搜索之后提供查机构和费用入口', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  const quick = html.match(/<nav\b[^>]*aria-label="搜索快捷入口"[\s\S]*?<\/nav>/)?.[0] ?? '';
  assert.equal(quick, '');
  const searchForm = html.match(/<form\b[^>]*role="search"[^>]*>/)?.[0] ?? '';
  assert.match(searchForm, /action="\/quanguo\/pingtai\/?"/);
  assert.doesNotMatch(html, /class="[^"]*home-service-bar/);
  assert.doesNotMatch(html, /href="#"/);
  assert.ok(html.indexOf('id="home-find"') < html.indexOf('id="home-policy-title"'));
});

test('首页采用已确认方案 A 的视觉结构并接入真实入口', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.match(html, /class="[^"]*home-hero[^"]*"/);
  assert.doesNotMatch(html, /服务查询类别|home-service-bar/);
  assert.match(html, /class="[^"]*home-service-layout[^"]*"/);
  assert.match(html, /class="[^"]*home-region-content[^"]*"/);
  assert.match(html, /class="[^"]*home-editorial-layout[^"]*"/);
  assert.doesNotMatch(html, /来源线索，非当前在营名录|已选：/);
  assert.match(html, /每条资料，标明来源与时间/);
  assert.match(html, /养老场景插画/);
});
