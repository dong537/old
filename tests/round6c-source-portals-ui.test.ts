import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import OfficialPage from '../app/quanguo/laiyuan/page';
import SubjectPage from '../app/quanguo/zhuti/page';
import ArticlePage from '../app/quanguo/zhuti/wenzhang/page';
import OfficialDetailPage from '../app/quanguo/laiyuan/detail/page';
import SubjectDetailPage from '../app/quanguo/zhuti/detail/page';
import ArticleDetailPage from '../app/quanguo/zhuti/wenzhang/detail/page';

Object.assign(globalThis, { React });
const html = (Page: () => React.ReactNode) => renderToStaticMarkup(React.createElement(Page));

test('6C 三类目录首屏具有语义标题、来源类别与非空加载说明', () => {
  const cases = [[OfficialPage,'官方公开信息'],[SubjectPage,'第三方登记资料'],[ArticlePage,'平台整理内容']] as const;
  for (const [Page, label] of cases) {
    const output = html(Page);
    assert.match(output, /class="[^"]*source-portal/);
    assert.equal((output.match(/<h1\b/g) ?? []).length, 1);
    assert.ok(output.includes(label));
    assert.match(output, /role="status"/);
  }
});

test('6C 详情页的初始 HTML 具有可读取的单一 H1', () => {
  for (const Page of [OfficialDetailPage, SubjectDetailPage, ArticleDetailPage]) {
    const output = html(Page);
    assert.equal((output.match(/<h1\b/g) ?? []).length, 1);
  }
});

test('6C 初始 HTML 不序列化城市结果记录并保留真实查询组件', () => {
  const official = html(OfficialPage);
  const subject = html(SubjectPage);
  assert.doesNotMatch(official, /cq-mzj-20251222-0001/);
  assert.doesNotMatch(subject, /qcc-n-92ec154232928067f63a/);
  assert.match(official, /全国官方养老服务来源记录/);
  assert.match(subject, /候选记录不计作养老机构数量/);
});
