import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import RulesPage from '../app/rules/page';
import QccDirectoryPage from '../app/guangdong/zhuti/page';
import ProvinceDirectoryPage from '../app/guangdong/jigou/page';
import InstitutionReferencePage from '../app/quanguo/cankao/page';

Object.assign(globalThis, { React });

test('普通用户页面不用 GitHub、Issue、JSON 或平台 ID 指示操作', () => {
  const outputs = [
    renderToStaticMarkup(React.createElement(RulesPage)),
    renderToStaticMarkup(React.createElement(QccDirectoryPage)),
    renderToStaticMarkup(React.createElement(ProvinceDirectoryPage)),
    renderToStaticMarkup(React.createElement(InstitutionReferencePage)),
  ];
  for (const output of outputs) {
    assert.doesNotMatch(output, /GitHub|Issues?|查看[^<]{0,20}JSON|平台 ID/i);
  }
});
test('普通目录通过独立来源与方法入口提供核验说明', () => {
  const qcc = renderToStaticMarkup(React.createElement(QccDirectoryPage));
  const province = renderToStaticMarkup(React.createElement(ProvinceDirectoryPage));
  const reference = renderToStaticMarkup(React.createElement(InstitutionReferencePage));
  for (const output of [qcc, province, reference]) {
    assert.match(output, /来源与方法/);
    assert.match(output, /href="(?:\/eldercare)?\/rules\/#sources"/);
    assert.doesNotMatch(output, /原始数据下载|href="[^"]+\.json"/);
  }
});
