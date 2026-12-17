import assert from 'node:assert/strict';
import test from 'node:test';
import { filterCommunityFacilities, pageCommunityFacilities } from '../lib/community-facility-query';
import type { CommunityFacilityRecord } from '../lib/community-facility-types';

const records: CommunityFacilityRecord[] = Array.from({ length: 21 }, (_, index) => ({
  id: `facility-${index + 1}`,
  name: index === 12 ? '天河 社区养老服务站' : `社区设施 ${index + 1}`,
  province: '广东省',
  city: '广州市',
  district: index === 12 ? '天河区' : '越秀区',
  address: index === 12 ? '幸福路 12 号' : null,
  addressStatus: index === 12 ? 'recorded' : 'not_provided',
  facilityClass: '村级/社区设施',
  source: {
    publisher: '民政部全国养老服务信息平台',
    title: '社区养老服务设施全量导出',
    url: 'https://yanglao.mca.gov.cn/#/index/communityServiceList',
    asOf: '2026-12-15',
    license: '公开可引用',
  },
}));

test('community facility filtering searches names, areas, and addresses without losing Chinese text', () => {
  assert.deepEqual(filterCommunityFacilities(records, ' 天河 社区 '), [records[12]]);
  assert.deepEqual(filterCommunityFacilities(records, '幸福 路'), [records[12]]);
  assert.deepEqual(filterCommunityFacilities(records, '不存在'), []);
  assert.equal(filterCommunityFacilities(records, '   '), records);
});

test('community facility pagination returns stable ten-record pages', () => {
  assert.deepEqual(pageCommunityFacilities(records, 1, 10), records.slice(0, 10));
  assert.deepEqual(pageCommunityFacilities(records, 2, 10), records.slice(10, 20));
  assert.deepEqual(pageCommunityFacilities(records, 3, 10), [records[20]]);
  assert.throws(() => pageCommunityFacilities(records, 0, 10), RangeError);
  assert.throws(() => pageCommunityFacilities(records, 1, 0), RangeError);
});

test('community facility terms match city or province separately and never cross field boundaries', () => {
  assert.deepEqual(filterCommunityFacilities(records, '广州市 幸福路'), [records[12]]);
  assert.deepEqual(filterCommunityFacilities(records, '广东省 １２'), [records[11], records[12]]);
  assert.deepEqual(filterCommunityFacilities(records, '号天河区'), []);
});
