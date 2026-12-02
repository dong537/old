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

test('纠错页面仅提供真实渠道并明确公开与隐私风险', () => {
  const output = html(CorrectionPage);
  assert.match(output, /class="[^"]*correction-process/);
  assert.match(output, /GitHub Issues/);
  assert.match(output, /公开可见/);
  assert.match(output, /请勿填写老人病历、身份证/);
  assert.doesNotMatch(output, /<form\b/);
});
