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
  assert.match(html, /href="\/zhengce\/?\?type=all"/);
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

test('首页保留政策资讯栏目与可操作的办事页签', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.doesNotMatch(html, /资料解读|longtan-zhaoru-bed-fee-source-guide/);
  assert.match(html, /<h2 id="home-policy-title">政策资讯<\/h2>/);
  assert.match(html, /href="\/zhengce\/?\?type=all"/);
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

test('首页按交互预览组织主任务并保留真实入口', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  assert.match(html, /class="[^"]*home-hero[^"]*"/);
  assert.doesNotMatch(html, /服务查询类别|home-service-bar/);
  assert.match(html, /class="[^"]*home-service-layout[^"]*"/);
  assert.match(html, /class="[^"]*home-guidance-column[^"]*"/);
  assert.match(html, /class="[^"]*home-news-list[^"]*"/);
  assert.match(html, /class="[^"]*home-region-content[^"]*"/);
  const shortcuts = html.match(/<ul class="home-shortcuts">[\s\S]*?<\/ul>/)?.[0] ?? '';
  assert.equal([...shortcuts.matchAll(/<li>/g)].length, 5);
  for (const route of ['pingtai', 'shangmen', 'jiage', 'changhuxian', 'banshi']) {
    assert.match(shortcuts, new RegExp('href="/quanguo/' + route + '/?"'));
  }
  assert.doesNotMatch(html, /来源线索，非当前在营名录|已选：/);
  assert.match(html, /每条资料，标明来源与时间/);
  assert.match(html, /<h2 id="home-policy-title">政策资讯<\/h2>/);
  assert.doesNotMatch(html, /href="#"/);
});

test('首页指南正文和二级标题进入初始 HTML', () => {
  const html = renderToStaticMarkup(React.createElement(HomePage));
  for (const heading of [
    '第一次去养老院，重点看什么？', '先看生活空间', '再问日常安排', '离开前带走费用清单',
    '每月预算 5000 元，怎么筛选？', '先看区间上限', '把固定费用算全', '单独问清首次付款',
    '公办、民办和公建民营怎么选？', '先核对举办方和运营方', '再比较实际服务',
    '上门照护和日间照料有什么区别？', '服务地点不同', '对照家庭时间表',
    '如何核实长护险定点机构？', '查当地公开名单', '向医保经办机构确认',
  ]) {
    assert.ok(html.includes(heading), heading);
  }
  assert.match(html, /<h3>先看生活空间<\/h3>/);
});
