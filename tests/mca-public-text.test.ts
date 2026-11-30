import assert from 'node:assert/strict';
import test from 'node:test';
import type { McaCatalogCsvFields } from '../lib/mca-catalog-types';
import { redactMcaPublicPersonalIdentifiers, redactMcaPublicText } from '../lib/mca-public-text';

const mask = '[证件号码已隐藏]';

// 人工合成测试值，不取自采集原件。
function syntheticIdentity(first17 = '11010120000229001'): string {
  const weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2];
  const check = '10X98765432';
  return first17 + check[weights.reduce((sum, weight, index) => sum + Number(first17[index]) * weight, 0) % 11];
}

test('valid date and checksum identities are hidden without a preceding label', () => {
  const identity = syntheticIdentity();
  const text = redactMcaPublicText('护理团队甲 ' + identity + '，团队乙 ' + identity.toLowerCase());
  assert.equal(text, '护理团队甲 ' + mask + '，团队乙 ' + mask);
  assert.equal(redactMcaPublicText(identity), mask);
  assert.equal(redactMcaPublicText('身份证号：' + identity), '身份证号：' + mask);
});

test('explicit personal identity labels hide 15 and 18 digit values even with invalid checksums', () => {
  const invalid = syntheticIdentity().slice(0, 17) + 'Z';
  const invalidNumericCheck = syntheticIdentity().slice(0, 17) + '9';
  const oldIdentity = '110101900101001';
  for (const label of ['身份证', '身份证号', '身份证号码', '公民身份号码', '公民身份证号码', '居民身份证号码']) {
    assert.equal(redactMcaPublicText(label + '： ' + invalidNumericCheck), label + '： ' + mask);
    assert.equal(redactMcaPublicText(label + ':' + oldIdentity), label + ':' + mask);
  }
  assert.equal(redactMcaPublicText(invalid), invalid);
});

test('unlabelled invalid dates, invalid checksums and embedded identifiers remain unchanged', () => {
  const identity = syntheticIdentity();
  const invalidDate = syntheticIdentity('11010120000230001');
  const wrongCheck = identity.slice(0, 17) + (identity.endsWith('9') ? '8' : '9');
  for (const value of [invalidDate, wrongCheck, '9' + identity, identity + '9', 'A' + identity,
    identity + '_', '13800138000', '010-12345678', '统一社会信用代码91330100MA1234567X', '备案号：110101900101001']) {
    assert.equal(redactMcaPublicText(value), value);
  }
});

test('typed projection clones text, arrays and nested charges while preserving IDs, nulls and numbers', () => {
  const identity = syntheticIdentity();
  const original: McaCatalogCsvFields = {
    org_id: identity, area_code: '110101000000', name: '测试机构', org_type: '养老机构', area: '北京市',
    address: '资料值 ' + identity, contact: identity, phone: '13800138000',
    intro: null, service_team: '护理员 ' + identity, service_detail: '',
    services: ['机构服务', '身份证号：' + identity], tags: null,
    fee_detail_json: [{ serviceType: null, project: identity, priceRangeText: '0 元/月' }],
    cx_fee_detail_json: null, rt_fee_detail_json: [],
    total_beds: 0, fee_month_min: null, evaluation: 0,
    found_date: null, building_area: null, beds: null, nursing_beds: null,
    fee_month_max: null, fee_bed_min: null, fee_bed_max: null, fee_care_min: null,
    fee_care_max: null, fee_meal_min: null, fee_meal_max: null, service_time: null,
    service_radius: null, service_radius_explain: null, point: null, risk_level: null,
    eval_count: null, status: 'ok', updated_at: '2026-11-30T12:00:00',
    cx_beds: null, cx_nursing_beds: null, cx_fee_day_min: null, cx_fee_day_max: null,
    rt_beds: null, rt_nursing_beds: null, rt_fee_day_min: null, rt_fee_day_max: null,
    home_fee_time_min: null, home_fee_time_max: null, home_service_project: null,
    assess_fee_home: null, assess_fee_site: null,
  };
  const before = JSON.stringify(original);
  const result = redactMcaPublicPersonalIdentifiers(original);
  assert.equal(JSON.stringify(original), before);
  assert.notEqual(result, original);
  assert.equal(result.org_id, identity);
  assert.equal(result.area_code, original.area_code);
  assert.equal(result.contact, mask);
  assert.equal(result.address, '资料值 ' + mask);
  assert.equal(result.service_team, '护理员 ' + mask);
  assert.equal(result.phone, '13800138000');
  assert.equal(result.intro, null);
  assert.equal(result.service_detail, '');
  assert.equal(result.total_beds, 0);
  assert.equal(result.fee_month_min, null);
  assert.equal(result.evaluation, 0);
  assert.deepEqual(result.services, ['机构服务', '身份证号：' + mask]);
  assert.equal(result.tags, null);
  assert.deepEqual(result.fee_detail_json, [{ serviceType: null, project: mask, priceRangeText: '0 元/月' }]);
  assert.equal(result.cx_fee_detail_json, null);
  assert.deepEqual(result.rt_fee_detail_json, []);
  assert.notEqual(result.services, original.services);
  assert.notEqual(result.fee_detail_json, original.fee_detail_json);
  assert.notEqual(result.fee_detail_json?.[0], original.fee_detail_json?.[0]);
});
