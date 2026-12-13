import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import GuangzhouPage from '../app/guangzhou/page';
import { metadata as guangzhouDirectoryMetadata } from '../app/guangzhou/jigou/page';

Object.assign(globalThis, { React });

test('Guangzhou entry offers district browsing before advice and hides unavailable features', () => {
  const html = renderToStaticMarkup(React.createElement(GuangzhouPage));
  const districts = html.indexOf('按区找');
  const sourceContext = html.indexOf('先看记录来自哪里');
  assert.ok(districts >= 0 && sourceContext > districts, '按区找应先于背景说明');
  assert.ok(/href="\/guangzhou\/jigou\/?\?district=/.test(html), '行政区应直达机构列表');
  assert.doesNotMatch(html, /<button[^>]*disabled/);
  assert.doesNotMatch(html, /本月榜单|已认领并核验|失能老人月费中位数/);
});

test('Guangzhou profile keeps the official-style sections before provenance and fee marks', () => {
  // The route imports the Next-only @company-data alias, so verify its page structure
  // here and leave rendered output to the static build/browser checks.
  const source = readFileSync('app/guangzhou/jigou/[id]/page.tsx', 'utf8');
  const overview = source.indexOf('<PublicInstitutionHero ');
  const summary = source.indexOf('<PublicInstitutionSummary ');
  const navigation = source.indexOf('<PublicInstitutionBottomNav ');
  const details = source.indexOf('<PublicInstitutionDetailSections ');
  const provenance = source.indexOf('<section id="sources"');
  const feeMarks = source.indexOf('<section id="custody"');
  const contact = source.indexOf('id="contact"');
  assert.ok(overview >= 0 && summary > overview && navigation > summary && details > navigation && provenance > details && feeMarks > provenance,
    '详情页目录应位于摘要之后、主要字段之前');
  assert.ok(contact > overview && contact < provenance, '联系出口应在来源之前');
  assert.doesNotMatch(source, /<section id="(?:fees|medical|visits|followups|history)"/);
  assert.match(source, /WITHHELD_PHONE_MESSAGE/);
  assert.match(source, /<ReturnToList/);
  assert.match(source, /<CompanyInfo/);

  const guangdongSource = readFileSync('app/guangdong/jigou/[id]/page.tsx', 'utf8');
  const guangdongSummary = guangdongSource.indexOf('<PublicInstitutionSummary ');
  const guangdongNavigation = guangdongSource.indexOf('<PublicInstitutionBottomNav ');
  const guangdongDetails = guangdongSource.indexOf('<PublicInstitutionDetailSections ');
  assert.ok(guangdongNavigation > guangdongSummary && guangdongDetails > guangdongNavigation,
    '广东详情页目录应位于摘要之后、主要字段之前');
});

test('Guangzhou directory provides a page-specific search description', () => {
  assert.match(guangzhouDirectoryMetadata.description, /广州官方养老机构名单/);
  assert.ok(guangzhouDirectoryMetadata.description.length > 30);
});
