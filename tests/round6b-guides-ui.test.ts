import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import NationalLtciGuide from '../app/quanguo/changhuxian/page';
import GuangzhouLtciGuide from '../app/guangzhou/changhuxian/page';
import PersonGuidePage from '../app/quanguo/banshi/page';
import TalentPage from '../app/rencai/page';
import SubsidyPage from '../app/butie/page';

Object.assign(globalThis, { React });

const render = (Page: () => React.ReactNode) => renderToStaticMarkup(React.createElement(Page));

test('6B 指南专题采用文档式专题骨架和可访问的页内目录', () => {
  for (const Page of [NationalLtciGuide, GuangzhouLtciGuide, PersonGuidePage, TalentPage, SubsidyPage]) {
    const html = render(Page);
    assert.match(html, /class="[^"]*guide-portal/);
    assert.match(html, /aria-label="面包屑"/);
    assert.match(html, /aria-label="本页目录"/);
    assert.equal((html.match(/<h1\b/g) ?? []).length, 1);
  }
});

test('全国与广州长护险明确地区边界并保留真实证据', () => {
  const national = render(NationalLtciGuide);
  const guangzhou = render(GuangzhouLtciGuide);
  assert.match(national, /不把广州规则作为全国规则/);
  assert.match(national, /已核对的地方来源/);
  assert.match(guangzhou, /不代替资格审核/);
  assert.match(guangzhou, /id="source-/);
  assert.match(guangzhou, /官方公开记录/);
});

test('办事、人才和补贴页使用各自内容结构而非重复卡片栈', () => {
  const service = render(PersonGuidePage);
  const talent = render(TalentPage);
  const subsidy = render(SubsidyPage);
  assert.match(service, /<ol class="banshi-card-list" aria-label="机构事项列表"/);
  assert.match(service, /<ol class="banshi-card-list" aria-label="个人事项列表"/);
  assert.match(service, /<details class="banshi-detail"><summary>/);
  assert.match(service, /事项编号/);
  assert.match(talent, /class="[^"]*skill-ladder/);
  assert.match(talent, /2019版/);
  assert.match(subsidy, /class="[^"]*subsidy-flow/);
  assert.match(subsidy, /民办函〔2025〕49号/);
});
