import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import RankingPage from '../app/quanguo/bangdan/page';
import RulesPage from '../app/rules/page';
import CorrectionPage from '../app/corrections/page';

Object.assign(globalThis, { React });
const html = (Page: () => React.ReactNode) => renderToStaticMarkup(React.createElement(Page));

test('榜单页面明确发布状态且不生成机构名次', () => {
  const output = html(RankingPage);
  assert.match(output, /榜单发布说明/);
  assert.match(output, /发布条件/);
  assert.match(output, /本期未发布/);
  assert.doesNotMatch(output, /第[一二三123]名|综合评分|推荐机构/);
});

test('来源与方法使用段落目录和长文语义布局', () => {
  const output = html(RulesPage);
  assert.match(output, /class="[^"]*methods-layout/);
  assert.match(output, /aria-label="来源与方法目录"/);
  assert.equal((output.match(/<h1\b/g) ?? []).length, 1);
  assert.ok((output.match(/<section\b/g) ?? []).length >= 10);
});

test('纠错页面提供站内表单并明确服务状态与隐私边界', () => {
  const output = html(CorrectionPage);
  assert.match(output, /class="[^"]*correction-layout/);
  assert.match(output, /在线纠错服务尚未开通/);
  assert.match(output, /请勿填写.*病历.*身份证/);
  assert.match(output, /<form\b/);
  assert.doesNotMatch(output, /GitHub|Issues|公开工单/);
});
