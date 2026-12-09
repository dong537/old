import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import CorrectionPage from '../app/corrections/page';
import { CorrectionForm } from '../components/CorrectionForm';

Object.assign(globalThis, { React });

test('站内纠错表单使用普通中文字段并在接口未开通时真实禁用', () => {
  const output = renderToStaticMarkup(React.createElement(CorrectionPage));
  assert.match(output, /<form\b/);
  assert.match(output, /机构名称/);
  assert.match(output, /纠错类型/);
  assert.match(output, /问题描述/);
  assert.match(output, /参考资料/);
  assert.match(output, /联系方式（选填）/);
  assert.match(output, /在线纠错服务尚未开通/);
  assert.match(output, /<button[^>]*disabled[^>]*>暂不可提交<\/button>/);
  assert.doesNotMatch(output, /GitHub|Issues|公开工单|平台 ID/);
});
test('详情页上下文自动进入表单且记录编号无需用户填写', () => {
  const output = renderToStaticMarkup(React.createElement(CorrectionForm, {
    endpoint: undefined,
    initialContext: {
      institutionName: '广州市示例养老院',
      recordId: '440100_123',
      pageUrl: '/quanguo/pingtai/440100_123/',
    },
  }));
  assert.match(output, /name="institutionName"[^>]*value="广州市示例养老院"/);
  assert.match(output, /type="hidden"[^>]*name="recordId"[^>]*value="440100_123"/);
  assert.match(output, /相关页面/);
  assert.match(output, /\/quanguo\/pingtai\/440100_123\//);
  assert.doesNotMatch(output, />\s*记录编号\s*<\/label>/);
});

test('站内表单说明联系方式不会公开且失败不会伪装成功', () => {
  const output = renderToStaticMarkup(React.createElement(CorrectionPage));
  assert.match(output, /联系方式为选填/);
  assert.match(output, /不会公开/);
  assert.match(output, /只有收到真实受理编号/);
  assert.doesNotMatch(output, /提交成功/);
});
