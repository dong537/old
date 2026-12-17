import assert from 'node:assert/strict';
import test from 'node:test';
import { getReferenceProvinceManifest } from '../lib/institution-reference-static';
import { renderHome } from './render-home';
import * as React from 'react';

Object.assign(globalThis, {React});

test('首页地区卡保留省市链接，不渲染任何机构明细；四个侧栏独立于切换面板', () => {
  const html = renderHome();
  const region = html.match(/<section id="home-find"[\s\S]*?<\/section>/)?.[0] ?? '';
  const province = getReferenceProvinceManifest().provinces.find(item => item.name === '广东省')!;
  const shenzhen = province.cities.find(item => item.name === '深圳市')!;
  assert.ok(region.includes('province='+province.slug+'&amp;city='+province.cities[0].slug+'">广东省</a>'));
  assert.ok(region.includes('province='+province.slug+'&amp;city='+shenzhen.slug+'">深圳市</a>'));
  assert.doesNotMatch(region, /home-region-result|\/cankao\/detail|机构线索分页/);
  const sidebar = html.match(/<aside class="home-editorial-rail"[\s\S]*?<\/aside>/)?.[0] ?? '';
  const labels = ['机构与服务入口','政策焦点','照护精选','近期发布'];
  let previous = -1;
  for (const label of labels) {
    const start=sidebar.indexOf('>'+label+'</span></h3>');
    assert.ok(start>previous,label);
    previous=start;
  }
  assert.equal((sidebar.match(/<h3/g)??[]).length,4);
  assert.doesNotMatch(sidebar, /最新入驻|最新评论|查看量|实时床位/);
});
