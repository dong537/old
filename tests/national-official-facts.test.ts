import assert from 'node:assert/strict';
import test from 'node:test';
import { formatNationalOfficialFacts, NATIONAL_OFFICIAL_FACT_REGISTRY, validNationalOfficialFacts } from '../lib/national-official-facts';

test('official facts preserve zero counts, original text and complete credit identifiers', () => {
  assert.equal(Object.keys(NATIONAL_OFFICIAL_FACT_REGISTRY).length, 31);
  assert.equal(validNationalOfficialFacts([]), true);
  assert.equal(validNationalOfficialFacts([
    { key: 'ordinaryBeds', value: 0 },
    { key: 'creditCode', value: 'A13800000000ABCDEF' },
    { key: 'district', value: '南开区' },
    { key: 'statisticsAt', value: '2025-04-10 00:00:00' },
    { key: 'medicalFacilityType', value: '内设医疗机构' },
    { key: 'grade', value: '未评级' },
    { key: 'sourceSerial', value: '10' },
    { key: 'sourceEntryType', value: '未编号院区' },
  ]), true);
});

test('official facts reject unknown, duplicate, empty, extra or mismatched values', () => {
  for (const value of [
    null, undefined, {},
    [{ key: 'unknown', value: '未知' }],
    [{ key: 'toString', value: '未知' }],
    [{ key: 'district', value: '区县', source: 'unreviewed' }],
    [{ key: 'district', value: '' }],
    [{ key: 'district', value: '  ' }],
    [{ key: 'district', value: 1 }],
    [{ key: 'district', value: null }],
    [{ key: 'district', value: '甲区' }, { key: 'district', value: '乙区' }],
    [{ key: 'ordinaryBeds', value: '0' }],
    [{ key: 'nursingBeds', value: -1 }],
    [{ key: 'fullCareBeds', value: 0.5 }],
    [{ key: 'dayCareBeds', value: Number.MAX_SAFE_INTEGER + 1 }],
    [{ key: 'creditCode', value: 'a13800000000abcdef1' }],
    [{ key: 'creditCode', value: '123456789' }],
    Array.from({ length: 27 }, () => ({ key: 'district', value: '甲区' })),
  ]) assert.equal(validNationalOfficialFacts(value), false, JSON.stringify(value));
});

test('official fact text rejects mobile numbers, landlines and email including fullwidth input', () => {
  for (const value of ['电话 +86 138-0000-0000', '电话 023-12345678', '电话 （０２３）１２３４５６７８', 'help@example.com']) {
    assert.equal(validNationalOfficialFacts([{ key: 'serviceRange', value }]), false, value);
  }
  assert.equal(validNationalOfficialFacts([{ key: 'ordinaryBeds', value: 13800000000 }]), false);
});

test('fact formatting adds count units and discloses unspecified area and capital units', () => {
  assert.deepEqual(formatNationalOfficialFacts([
    { key: 'ordinaryBeds', value: 0 },
    { key: 'buildingArea', value: '1200' },
    { key: 'landArea', value: '10亩' },
    { key: 'registeredCapital', value: '50万元' },
    { key: 'creditCode', value: 'A13800000000ABCDEF' },
  ]), [
    { key: 'ordinaryBeds', label: '普通床位', value: '0 张' },
    { key: 'buildingArea', label: '建筑面积', value: '1200（原文未注明单位）' },
    { key: 'landArea', label: '占地面积', value: '10亩' },
    { key: 'registeredCapital', label: '注册资金', value: '50万元' },
    { key: 'creditCode', label: '统一社会信用代码', value: 'A13800000000ABCDEF' },
  ]);
  assert.equal(formatNationalOfficialFacts([{ key: 'registeredCapital', value: '50' }])[0].value,
    '50（原文未注明单位）');
});

test('official facts preserve statistical time and medical facility type as distinct labels', () => {
  assert.deepEqual(formatNationalOfficialFacts([
    { key: 'statisticsAt', value: '2025-04-10 00:00:00' },
    { key: 'medicalFacilityType', value: '内设医疗机构' },
    { key: 'grade', value: '未评级' },
  ]), [
    { key: 'statisticsAt', label: '统计时间', value: '2025-04-10 00:00:00' },
    { key: 'medicalFacilityType', label: '内设医疗机构类型', value: '内设医疗机构' },
    { key: 'grade', label: '原表等级', value: '未评级' },
  ]);
});

test('official facts display original source numbering without exposing physical row positions', () => {
  assert.deepEqual(formatNationalOfficialFacts([
    { key: 'sourceSerial', value: '10' },
    { key: 'sourceEntryType', value: '未编号院区' },
  ]), [
    { key: 'sourceSerial', label: '原表序号', value: '10' },
    { key: 'sourceEntryType', label: '原表记录标记', value: '未编号院区' },
  ]);
});

test('official facts labels preserve the meaning of source area and organization fields', () => {
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.district.label, '原表区域');
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.administrativeCode.label, '原表区划代码');
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.operationMode.label, '运营方式');
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.organizer.label, '兴办主体');
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.institutionNature.label, '性质（原表）');
  assert.equal(NATIONAL_OFFICIAL_FACT_REGISTRY.establishedAt.label, '成立/开办时间');
  assert.equal(Object.hasOwn(NATIONAL_OFFICIAL_FACT_REGISTRY, 'operatorCategory'), false);
  assert.deepEqual(formatNationalOfficialFacts([
    { key: 'institutionNature', value: '民办非企业单位' },
    { key: 'establishedAt', value: '2024-12-1' },
  ]), [
    { key: 'institutionNature', label: '性质（原表）', value: '民办非企业单位' },
    { key: 'establishedAt', label: '成立/开办时间', value: '2024-12-1' },
  ]);
});
