import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { McaPublicDirectoryContent } from '../components/McaPublicDirectoryView';
import { McaPublicDetailView } from '../components/McaPublicDetailView';
import { mapMcaPreviewDetail } from '../lib/mca-preview-dto';
import { mcaOfficialDetailHref } from '../lib/mca-preview-ui';
import { mcaPublicReturnHref } from '../lib/mca-public-ui';
import type { McaPreviewDetail, McaPreviewIndexRecord } from '../lib/mca-preview-types';
import type { McaPublicDetailRecord, McaPublicIndexRecord, McaPublicManifest } from '../lib/mca-public-types';

const mcaId = 'AD3777D91F431D21E053E897A6C077E1';
const snapshotId = 'observed-aaaaaaaaaaaaaaaaaaaaaaaa';
const detailPath = 'details/' + createHash('sha256').update(mcaId).digest('hex') + '.v1.json';
const manifest: McaPublicManifest = {
  schemaVersion: 1, scope: 'partial_observed_mca_institutions', snapshotId,
  sourcePage: 'https://yanglao.mca.gov.cn/?#/index/institutionList',
  snapshotCapturedAtUtc: '2026-11-18T17:58:00Z', generatedAtUtc: '2026-11-21T01:00:00Z',
  recordCount: 2, listObservedCount: 2, withDetailCount: 1, detailOnlyCount: 0,
  nationalComplete: false, currentStatusVerified: false,
  sourceSnapshots: [],
};
const record: McaPublicIndexRecord = {
  mcaId, detailPath, name: '北京测试养老中心', facilityTypeCode: '3', facilityTypeLabel: '养老机构',
  areaCode: '110101', regionLabel: '北京市', regionPath: '北京市/东城区', address: '龙潭路 1 号',
  listedBeds: 55, nursingBeds: 55, listedMonthlyFeeMin: 8000, listedMonthlyFeeMax: 15000,
  platformStarCode: '02', evaluationCount: 0, overallEvaluation: 0,
  functionPositioningLabel: '机构养老', platformTagsRaw: '护理',
  listedContactPhone: { state: 'observed', value: '01012345678', observationCount: 1 },
  serviceCategoryLabel: { state: 'observed', value: '机构养老', observationCount: 1 },
  subsidyCode: { state: 'observed', value: '1', observationCount: 1 },
  dayCareBeds: { state: 'observed', value: 0, observationCount: 1 },
  fullCareBeds: { state: 'observed', value: 55, observationCount: 1 },
  listObservedAtUtc: { earliest: '2026-11-18T17:57:00Z', latest: '2026-11-18T17:58:00Z' },
  hasDetail: true, listObservationCount: 1, detailObservationCount: 1, conflictFields: [],
};
const listOnly: McaPublicIndexRecord = {
  ...record, mcaId: 'BA7E6A754BB0A66AE053E897A6C0B507', name: '仅列表机构',
  detailPath: null, hasDetail: false, detailObservationCount: 0,
};

function publicDetail(): McaPublicDetailRecord {
  const observation: McaPreviewDetail['detailObservations'][number] = {
    source: { fetchedAtUtc: '2026-11-18T17:58:00Z' },
    endpoints: {
      orgBaseDetail: { source: {}, sourceFields: {
        ahae0021: 1112.7, ahae0635: '1', ahae2572: '张女士', ahae2573: '01012345678',
        orgBaseInfo: { infoDetail: '养老照护介绍', point: '116,39' },
        orgServiceInfo: { serviceDetail: '生活照料', serviceTeam: '护理团队', serviceTime: '全天', serviceRadius: '本区域', serviceRadiusExplain: '服务说明' },
        hae5List: [{ ahae2372: 'private-photo-file-id' }],
      } },
      yangLaoOrgDetail: { source: {}, sourceFields: {
        ahae2347: 55, ahae0019: 0, ahae2343: 55, ahae2323: 55,
        hae8List: [{ axbe8002: '04', axbe8004: 8000, axbe8003: 15000, axbe8005: '实际收费以机构确认为准' }],
        hae4List: [{ axbe4001: 'fee-1', axbe4002: '床位费', axbe4003: '按房型', axbe4004: '2000 元/月' }],
      } },
    },
  };
  const privateDetail: McaPreviewDetail = {
    schemaVersion: 1, mcaId, publishable: false, selectedFieldSources: {}, conflictFields: [],
    listObservations: [], detailObservations: [observation],
  };
  const dto = mapMcaPreviewDetail(record as McaPreviewIndexRecord, privateDetail, snapshotId);
  return { schemaVersion: 1, snapshotId, mcaId,
    sourcePage: mcaOfficialDetailHref(mcaId),
    detailObservedAtUtc: { earliest: '2026-11-18T17:57:30Z', latest: '2026-11-18T17:58:00Z' },
    platformDetail: dto.platformDetail,
    facts: dto.facts, conflictLabels: dto.conflictLabels };
}

test('公开目录区分已采详情和仅列表观察，后者不产生本地详情链接', () => {
  const html = renderToStaticMarkup(React.createElement(McaPublicDirectoryContent, {
    records: [record, listOnly], params: new URLSearchParams(),
  }));
  assert.match(html, /\/quanguo\/pingtai\/AD3777D91F431D21E053E897A6C077E1\//);
  assert.doesNotMatch(html, /\/quanguo\/pingtai\/BA7E6A754BB0A66AE053E897A6C0B507\//);
  assert.match(html, /<dt>平台列示服务<\/dt><dd>机构养老<\/dd>/);
  assert.match(html, /<dt>详细地址<\/dt><dd>[^<]+<\/dd>/);
  assert.match(html, /参考月费/);
  assert.match(html, /href="https:\/\/yanglao\.mca\.gov\.cn\/\?\#\/index\/orgServicesDetail/);
  assert.doesNotMatch(html, /更多快照字段|该机构列表最晚采集|平台列表联系电话原值|时效待核/);
  assert.match(html, /mca-directory-search/);
  assert.match(html, /<input type="hidden" name="province" value=""/);
  assert.match(html, /<input type="hidden" name="city" value=""/);
  assert.match(html, /class="mca-directory-layout mca-directory-flow"/);
  assert.match(html, /<section class="directory-filter-panel mca-directory-filter-panel mca-directory-filter-band" aria-label="机构筛选条件"/);
  assert.match(html, /class="mca-directory-results-column mca-directory-results-full"/);
  assert.ok(html.indexOf('aria-label="机构筛选条件"') < html.indexOf('class="mca-directory-results-column mca-directory-results-full"'));
  assert.match(html, /role="group" aria-label="省份筛选"/);
  assert.match(html, /role="group" aria-label="城市筛选"/);
  assert.match(html, /aria-pressed="true" class="directory-filter-choice is-active"/);
  assert.match(html, /data-result-layout="horizontal-list"/);
  assert.doesNotMatch(html, /href="#directory-(?:filters|results)"/);
  assert.match(html, /<button[^>]*>修改筛选 ↑<\/button>/);
  assert.doesNotMatch(html, /data-photo-state|暂无公开图片/);
});

test('公开目录卡片只保留业务字段，不展示原始码、采集时间和观察次数', () => {
  const changed: McaPublicIndexRecord = {
    ...record,
    listedContactPhone: { state: 'missing', value: null, observationCount: 0 },
    dayCareBeds: { state: 'conflict', value: null, observationCount: 2 },
    functionPositioningLabel: null,
    platformTagsRaw: null,
    evaluationCount: null,
    conflictFields: ['platformTagsRaw'],
  };
  const html = renderToStaticMarkup(React.createElement(McaPublicDirectoryContent, {
    records: [changed], params: new URLSearchParams(),
  }));
  assert.match(html, /北京测试养老中心/);
  assert.doesNotMatch(html, /星级原码|补贴原码|功能定位原标签|平台标签原文|平台评价|平台列表联系电话原值|日托床位|全托床位|观察冲突|更多快照字段/);
});

test('公开详情显示业务字段和精简信源摘要，隐藏内部采集字段与地图', () => {
  const html = renderToStaticMarkup(React.createElement(McaPublicDetailView, {
    record, detail: publicDetail(), manifest,
  }));
  for (const value of ['北京测试养老中心', '55 个', '8,000', '15,000', '1,112.7',
    '养老照护介绍', '生活照料', '护理团队', '床位费', '张女士', '01012345678', '2026-11-18']) {
    assert.ok(html.includes(value), value);
  }
  assert.match(html, /日托床位[^<]*<\/dt>[^<]*<dd[^>]*>0 个/);
  assert.doesNotMatch(html, /图片记录|图片文件名|机构图片记录/);
  assert.match(html, /资料来源/);
  assert.match(html, /资料日期/);
  assert.match(html, /全国养老服务信息平台/);
  assert.match(html, /复制资料引用/);
  assert.match(html, /填写资料纠错表单/);
  assert.doesNotMatch(html, /平台列表补充字段|该机构详情采集时间|该机构列表采集时间|本批次最晚采集时间/);
  assert.doesNotMatch(html, /记录编号|采集器记录|来源表日期|资料状态原值|来源原值|来源文件校验值/);
  assert.doesNotMatch(html, /private-photo-file-id|sourceFields|ahae2572|地图|仅供本机/);
  assert.match(html, /快照不代表实时在营、实时空床或最新报价/);
  assert.doesNotMatch(html, /机构相关文章|资料解读|mca-public-articles/);
});

test('仅详情观察仍提供可读来源日期且不公开内部观察信息', () => {
  const detailOnly: McaPublicIndexRecord = {
    ...record, listObservationCount: 0, listObservedAtUtc: null,
    listedContactPhone: { state: 'missing', value: null, observationCount: 0 },
    serviceCategoryLabel: { state: 'missing', value: null, observationCount: 0 },
    subsidyCode: { state: 'missing', value: null, observationCount: 0 },
    dayCareBeds: { state: 'missing', value: null, observationCount: 0 },
    fullCareBeds: { state: 'missing', value: null, observationCount: 0 },
  };
  const html = renderToStaticMarkup(React.createElement(McaPublicDetailView, {
    record: detailOnly, detail: publicDetail(), manifest,
  }));
  assert.match(html, /资料日期/);
  assert.doesNotMatch(html, /平台列表补充字段|详情观察|列表观察|采集时间/);
});

test('detail return context preserves only a safe nationwide list filter', () => {
  assert.equal(mcaPublicReturnHref('/quanguo/pingtai/?province=%E5%8C%97%E4%BA%AC%E5%B8%82&q=%E5%85%BB%E8%80%81&page=2'),
    '/quanguo/pingtai/?province=%E5%8C%97%E4%BA%AC%E5%B8%82&q=%E5%85%BB%E8%80%81&page=2');
  assert.equal(mcaPublicReturnHref('https://outside.example/'), '/quanguo/pingtai/');
  assert.equal(mcaPublicReturnHref('/guangzhou/jigou/'), '/quanguo/pingtai/');
  assert.equal(mcaPublicReturnHref('/quanguo/pingtai/?page=0'), '/quanguo/pingtai/');
});

test('filtered directory links carry their return context into detail', () => {
  const html = renderToStaticMarkup(React.createElement(McaPublicDirectoryContent, {
    records: [record],
    params: new URLSearchParams({ q: '北京' }),
  }));
  assert.ok(html.includes('from=%2Fquanguo%2Fpingtai%2F%3Fq%3D'), '详情链接应保留筛选来源');
});

test('empty MCA search offers the separate QCC source directory and preserves its keyword', () => {
  const html = renderToStaticMarkup(React.createElement(McaPublicDirectoryContent, {
    records: [record], params: new URLSearchParams({ q: '东莞市企石医院' }),
  }));
  assert.match(html, /企查查来源线索/);
  assert.match(html, /href="\/quanguo\/cankao\/\?q=%E4%B8%9C%E8%8E%9E%E5%B8%82%E4%BC%81%E7%9F%B3%E5%8C%BB%E9%99%A2"/);
});
