import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { GuangdongOfficialHistoryFacts } from '../components/GuangdongOfficialHistoryFacts';
import { InstitutionReferenceDetailContent } from '../components/InstitutionReferenceDetailView';
import { provinceOfficialHistory } from '../lib/province-public';
import type { ReferenceDetailRecord, ReferenceManifest } from '../lib/institution-reference-types';
import type { ProvinceHistoryAssociation } from '../lib/province-history-types';

Object.assign(globalThis, { React });

const missingAddressAssociation: ProvinceHistoryAssociation = {
  referenceId: 'qi-6bc157e26959-32157',
  status: 'address-unavailable',
  creditCodeMatch: 'match',
  addressMatch: 'reference-missing',
};

test('official historical facts render separately and disclose an uncheckable lead address', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  const html = renderToStaticMarkup(React.createElement(GuangdongOfficialHistoryFacts, {
    record,
    association: missingAddressAssociation,
    sourceBedsValue: 0,
  }));

  assert.match(html, /官方历史资料/);
  assert.match(html, /资料时点：2024 年 7 月/);
  assert.match(html, /<dt>官方记录床位<\/dt><dd[^>]*>50 张/);
  assert.match(html, /本条线索床位：0 张/);
  assert.match(html, /本条线索地址未提供，无法完成地址比对/);
  assert.match(html, /统一社会信用代码与官方历史资料一致/);
  assert.match(html, /东莞市企石镇宝华路115号/);
  assert.doesNotMatch(html, /陈荣庄|0769-86726606|sourceSha256/);
});

test('exact credit-code and address match is labeled verified', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  const relation = record.associations.find(item => item.referenceId === 'qi-6bc157e26959-32175');
  assert.ok(relation);
  const html = renderToStaticMarkup(React.createElement(GuangdongOfficialHistoryFacts, {
    record,
    association: relation,
  }));

  assert.match(html, /信用代码与地址均一致/);
  assert.doesNotMatch(html, /本条线索床位/);
});

test('reference detail renders linked historical evidence without replacing lead values', () => {
  const historical = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(historical);
  const association = missingAddressAssociation;
  const record: ReferenceDetailRecord = {
    id: association.referenceId, sourceRow: 32157, name: historical.name, region: '广东省东莞市', address: null,
    beds: 0, creditCode: historical.creditCode, codeStatus: 'valid', sourceFields: {},
  };
  const manifest: ReferenceManifest = {
    schemaVersion: 1, snapshotId: provinceOfficialHistory.referenceSnapshotId, receivedAt: '2026-01-01', rowCount: 1,
    source: { title: '来源线索表', sha256: 'a'.repeat(64), asOf: null }, provinces: [],
  };
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, {
    manifest, record, provinceName: '广东省', cityName: '东莞市', from: null, historyMatches: [{ record: historical, association }],
  }));
  assert.match(html, /资料时点：2024 年 7 月/);
  assert.match(html, /<dt>官方记录床位<\/dt><dd[^>]*>50 张/);
  assert.match(html, /本条线索床位：0 张/);
  assert.match(html, /本条线索地址未提供，无法完成地址比对/);
  assert.match(html, /href="[^"]*#official-history"/);
  assert.equal((html.match(/id="official-history"/g) ?? []).length, 1);
  assert.match(html, /id="official-history-gd-src-000673"/);
  assert.doesNotMatch(html, /id="(?:official|registry)"|已关联民政部平台机构/);
});

test('a historical load failure preserves lead facts and offers a separate retry', () => {
  const manifest: ReferenceManifest = {
    schemaVersion: 1, snapshotId: 'test', receivedAt: '2026-01-01', rowCount: 1,
    source: { title: '来源线索表', sha256: 'a'.repeat(64), asOf: null }, provinces: [],
  };
  const record: ReferenceDetailRecord = {
    id: 'qi-6bc157e26959-2', sourceRow: 2, name: '甲养老院', region: '广东省东莞市', address: null,
    beds: 0, creditCode: null, codeStatus: 'missing', sourceFields: {},
  };
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, {
    manifest, record, provinceName: '广东省', cityName: '东莞市', from: null, historyError: 'HTTP 503', onHistoryRetry() {},
  }));
  assert.match(html, /甲养老院/);
  assert.match(html, /原表床位数/);
  assert.match(html, /role="alert"/);
  assert.match(html, /HTTP 503/);
  assert.match(html, /重试历史资料/);
  assert.match(html, /填写资料纠错表单/);
});

test('published building area retains zero and decimal measurements', () => {
  const record = provinceOfficialHistory.records.find(item => item.recordId === 'gd-src-000673');
  assert.ok(record);
  for (const buildingAreaSquareMeters of [0, 123.45]) {
    const html = renderToStaticMarkup(React.createElement(GuangdongOfficialHistoryFacts, {
      record: { ...record, buildingAreaSquareMeters },
    }));
    assert.match(html, new RegExp('<dt>建筑面积<\\/dt><dd[^>]*>' + String(buildingAreaSquareMeters).replace('.', '\\.') + ' ㎡'));
  }
});
