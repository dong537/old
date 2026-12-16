import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { scanPublicOutput } from '../scripts/check-public-output';
import { validateInstitutionReferenceFiles, type InstitutionReferenceLock } from '../scripts/check-qcc-institutions-output';

const digest = (value: string) => createHash('sha256').update(value).digest('hex').slice(0, 12);
const provinceSlug = 'p-' + digest('北京市');
const citySlug = 'c-' + digest('北京市|北京市');
const sourceSha = 'a'.repeat(64);

function fixture() {
  const root = mkdtempSync(path.join(tmpdir(), 'eldercare-qcc-institution-'));
  const base = path.join(root, 'data', 'qcc-institutions');
  const city = path.join(base, provinceSlug, citySlug);
  mkdirSync(city, { recursive: true });
  const manifest = {
    schemaVersion: 1, snapshotId: 'qi-test-1', receivedAt: '2026-11-17', rowCount: 1,
    source: { title: '企查查养老机构信息表', sha256: sourceSha, asOf: null },
    provinces: [{ slug: provinceSlug, name: '北京市', count: 1,
      cities: [{ slug: citySlug, name: '北京市', count: 1,
        indexPath: provinceSlug + '/' + citySlug + '/index.v1.json' }] }],
  };
  const indexRecord = {
    id: 'qi-' + sourceSha.slice(0, 12) + '-2', sourceRow: 2,
    name: '北京市东城区银杏舍养老服务中心', region: '北京市东城区',
    address: '北京市东城区东四十三条53号', beds: 37,
    chunk: 'chunk-001.v1.json',
  };
  const { chunk: _chunk, ...summary } = indexRecord;
  const detailRecord = { ...summary, creditCode: '52110101MJ0189463E', codeStatus: 'valid', sourceFields: {
    '统一社会信用代码': '52110101MJ0189463E', '地址': '[已遮蔽]',
    '行政区划代码': '110101000000', '机构名称': summary.name, '地区': summary.region,
    '床位数': 37, '省份': '河南省', '城市': '郑州市', '区县': '-', '经度': 113.5, '纬度': null,
  } };
  const index = { schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug, citySlug,
    records: [indexRecord] };
  const chunk = { schemaVersion: 1, snapshotId: manifest.snapshotId, provinceSlug, citySlug,
    records: [detailRecord] };
  const write = () => {
    writeFileSync(path.join(base, 'manifest.v1.json'), JSON.stringify(manifest));
    writeFileSync(path.join(city, 'index.v1.json'), JSON.stringify(index));
    writeFileSync(path.join(city, 'chunk-001.v1.json'), JSON.stringify(chunk));
  };
  write();
  return { root, base, city, manifest, index, chunk, write };
}

test('全国机构线索投影只接受完整关联的来源行', async () => {
  const files = fixture();
  try { assert.equal((await scanPublicOutput(files.root)).filesScanned, 3); }
  finally { rmSync(files.root, { recursive: true, force: true }); }
});

test('全国机构线索投影拒绝未批准字段和错误代码原值', async () => {
  const files = fixture();
  try {
    Object.assign(files.chunk.records[0], { phone: '13800000000' });
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /白名单|联系信息|未经批准/);
    delete (files.chunk.records[0] as typeof files.chunk.records[0] & { phone?: string }).phone;
    files.chunk.records[0].creditCode = '000000000000000000';
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /代码|校验|占位/);
  } finally { rmSync(files.root, { recursive: true, force: true }); }
});

test('全国机构线索投影拒绝缺失分块和跨地区索引', async () => {
  const files = fixture();
  try {
    files.index.citySlug = 'c-ffffffffffff';
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /地区|城市|索引|不一致/);
    files.index.citySlug = citySlug;
    files.write();
    rmSync(path.join(files.city, 'chunk-001.v1.json'));
    await assert.rejects(scanPublicOutput(files.root), /分块|缺失/);
  } finally { rmSync(files.root, { recursive: true, force: true }); }
});

test('全国机构线索投影要求完整原始列且保留原始字符串与数字', async () => {
  const files = fixture();
  try {
    const raw = files.chunk.records[0].sourceFields as Record<string, unknown>;
    for (const value of ['-', '', null, 0, '0', '000000000000000000', 'NOT-A-CODE']) {
      raw['统一社会信用代码'] = value;
      files.write();
      assert.equal((await scanPublicOutput(files.root)).filesScanned, 3);
    }
    delete raw['经度'];
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /字段|白名单/);
    raw['经度'] = 113.5;
    raw['额外列'] = '不得投影';
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /字段|白名单/);
    delete raw['额外列'];
    raw['经度'] = { value: 113.5 };
    files.write();
    await assert.rejects(scanPublicOutput(files.root), /字段类型/);
  } finally { rmSync(files.root, { recursive: true, force: true }); }
});

test('全国机构线索投影拒绝数字与全角联系方式而保留代码和计数', async () => {
  const files = fixture();
  try {
    const raw = files.chunk.records[0].sourceFields as Record<string, unknown>;
    for (const [key, value] of [
      ['省份', 13800138000], ['城市', '１３８００１３８０００'],
      ['区县', '（０２０）１２３４５６７８'],
      ['统一社会信用代码', 'ｏｆｆｉｃｅ＠ｅｘａｍｐｌｅ．ｃｏｍ'],
      ['行政区划代码', 'office@example.com'],
    ] as const) {
      const original = raw[key];
      raw[key] = value;
      files.write();
      await assert.rejects(scanPublicOutput(files.root), /联系信息|遮蔽/, key);
      raw[key] = original;
    }
    Object.assign(raw, {
      '统一社会信用代码': '13800138000', '行政区划代码': 13800138000,
      '床位数': 13800138000, '经度': 13800138000, '纬度': 13800138000,
    });
    files.write();
    assert.equal((await scanPublicOutput(files.root)).filesScanned, 3);
  } finally { rmSync(files.root, { recursive: true, force: true }); }
});

test('全国机构线索投影拒绝标准字段中的全角联系方式', async () => {
  const files = fixture();
  try {
    for (const value of ['１３８００１３８０００', '（０２０）１２３４５６７８', 'ｏｆｆｉｃｅ＠ｅｘａｍｐｌｅ．ｃｏｍ']) {
      files.index.records[0].address = value;
      files.chunk.records[0].address = value;
      files.write();
      await assert.rejects(scanPublicOutput(files.root), /联系信息|遮蔽/, value);
    }
  } finally { rmSync(files.root, { recursive: true, force: true }); }
});

function cleanedFixture() {
  const files = new Map<string, string>();
  const provinces = Array.from({ length: 31 }, (_, index) => {
    const name = `测试省${index + 1}`;
    const cityName = `测试市${index + 1}`;
    const p = 'p-' + digest(name);
    const c = 'c-' + digest(name + '|' + cityName);
    const sourceRow = index === 0 ? 34 : index + 1;
    const record = {
      id: 'qi-' + sourceSha.slice(0, 12) + '-' + sourceRow, sourceRow,
      name: cityName + '养老服务中心', region: name + cityName,
      address: cityName + '民生路1号', beds: 50, chunk: 'chunk-001.v1.json',
    };
    const { chunk: _chunk, ...summary } = record;
    const detail = { ...summary, creditCode: '52110101MJ0189463E', codeStatus: 'valid', sourceFields: {
      '统一社会信用代码': '52110101MJ0189463E', '地址': summary.address,
      '行政区划代码': null, '机构名称': summary.name, '地区': summary.region,
      '床位数': 50, '省份': name, '城市': cityName, '区县': null, '经度': null, '纬度': null,
    } };
    if (index === 0) Object.assign(detail, {
      mergedFrom: [
        { id: 'qi-' + sourceSha.slice(0, 12) + '-32', sourceRow: 32,
          reason: 'dedupe_round1_same_name_region_exact', detailSource: 'reports/养老线索去重计划_20261215.json' },
        { id: 'qi-' + sourceSha.slice(0, 12) + '-33', sourceRow: 33,
          reason: 'official_verified_duplicate', address: detail.address, beds: null,
          creditCode: '52110101MJ0189463E', officialOrgId: '1a1b83a46c45054a' },
      ],
      officialVerified: { orgId: '1a1b83a46c45054a', evidence: '双源印证',
        verdict: '官方地址唯一相符', checked: '2026-12-15' },
      addressFrom: 'merged_same_site_longer', addressBefore: '民生路1号',
      codeFrom: 'merged:qi-' + sourceSha.slice(0, 12) + '-33',
    });
    if (index === 1) {
      Object.assign(record, { addressStatus: 'fragment' });
      Object.assign(detail, { addressStatus: 'fragment', addressOriginal: '130503196002105846' });
    }
    const base = `data/qcc-institutions/${p}/${c}/`;
    const envelope = { schemaVersion: 1, snapshotId: 'qi-cleaned-1', provinceSlug: p, citySlug: c };
    files.set(base + 'index.v1.json', JSON.stringify({ ...envelope, records: [record] }));
    files.set(base + 'chunk-001.v1.json', JSON.stringify({ ...envelope, records: [detail] }));
    return { slug: p, name, count: 1,
      cities: [{ slug: c, name: cityName, count: 1, indexPath: `${p}/${c}/index.v1.json` }] };
  });
  files.set('data/qcc-institutions/manifest.v1.json', JSON.stringify({
    schemaVersion: 1, snapshotId: 'qi-cleaned-1', receivedAt: '2026-12-15', rowCount: 31,
    source: { title: '企查查养老机构信息表', sha256: sourceSha, asOf: null }, provinces,
  }));
  const searchRecords = provinces.flatMap(province => province.cities.flatMap(city => {
    const index = JSON.parse(files.get(`data/qcc-institutions/${city.indexPath}`)!);
    return index.records.map((record: object) => ({ ...record, provinceSlug: province.slug, citySlug: city.slug }));
  }));
  files.set('data/qcc-institutions/search.v1.json', JSON.stringify({
    schemaVersion: 1, snapshotId: 'qi-cleaned-1', records: searchRecords,
  }));
  const lock: InstitutionReferenceLock = {
    schemaVersion: 1, filename: '养老机构信息.xlsx', sha256: sourceSha, bytes: 100, rowCount: 33,
  };
  const firstBase = `data/qcc-institutions/${provinces[0].slug}/${provinces[0].cities[0].slug}/`;
  const secondBase = `data/qcc-institutions/${provinces[1].slug}/${provinces[1].cities[0].slug}/`;
  const edit = (file: string, change: (value: any) => void) => {
    const value = JSON.parse(files.get(file)!);
    change(value);
    files.set(file, JSON.stringify(value));
  };
  return { files, lock, firstBase, secondBase, edit };
}

test('清理后投影允许两轮合并资料并完整覆盖原件来源行', () => {
  const { files, lock } = cleanedFixture();
  assert.doesNotThrow(() => validateInstitutionReferenceFiles(files, lock));
  assert.doesNotThrow(() => validateInstitutionReferenceFiles(files));
});

test('合并资料允许真实空值并区分第一轮未保留的字段', () => {
  const { files, lock, firstBase, edit } = cleanedFixture();
  edit(firstBase + 'chunk-001.v1.json', value => {
    const record = value.records[0];
    delete record.addressFrom;
    delete record.addressBefore;
    delete record.codeFrom;
    Object.assign(record.mergedFrom[1], { address: null, beds: null, creditCode: null });
    assert.equal(Object.hasOwn(record.mergedFrom[0], 'address'), false);
    assert.equal(Object.hasOwn(record.mergedFrom[0], 'beds'), false);
  });
  assert.doesNotThrow(() => validateInstitutionReferenceFiles(files, lock));
});

test('清理后投影拒绝遗漏、重复、越界和伪造的合并来源行', () => {
  for (const change of [
    (record: any) => record.mergedFrom.shift(),
    (record: any) => record.mergedFrom.push({ ...record.mergedFrom[0] }),
    (record: any) => Object.assign(record.mergedFrom[0], { sourceRow: 2, id: 'qi-' + sourceSha.slice(0, 12) + '-2' }),
    (record: any) => Object.assign(record.mergedFrom[0], { sourceRow: 35, id: 'qi-' + sourceSha.slice(0, 12) + '-35' }),
    (record: any) => { record.mergedFrom[0].id = 'qi-' + sourceSha.slice(0, 12) + '-33'; },
  ]) {
    const { files, lock, firstBase, edit } = cleanedFixture();
    edit(firstBase + 'chunk-001.v1.json', value => change(value.records[0]));
    assert.throws(() => validateInstitutionReferenceFiles(files, lock), /来源行|ID/);
  }
});

test('清理后投影严格检查新增元数据的类型、白名单与联系信息', () => {
  for (const [change, error] of [
    [(record: any) => { record.mergedFrom[0].phone = '13800000000'; }, /白名单/],
    [(record: any) => { record.mergedFrom[0].detailSource = 'https://example.com/file.json'; }, /来源文件无效/],
    [(record: any) => { record.mergedFrom[0].address = null; }, /白名单/],
    [(record: any) => { record.mergedFrom[1].beds = -1; }, /计数无效/],
    [(record: any) => { delete record.mergedFrom[1].beds; }, /白名单/],
    [(record: any) => { record.mergedFrom[1].creditCode = '000000000000000000'; }, /信用代码校验失败/],
    [(record: any) => { record.mergedFrom[1].officialOrgId = 'unrelated'; }, /官方关联不一致/],
    [(record: any) => { record.officialVerified.checked = '2026-02-31'; }, /日期无效/],
    [(record: any) => { record.officialVerified.phone = '13800000000'; }, /白名单/],
    [(record: any) => { record.officialVerified.evidence = '（０２０）１２３４５６７８'; }, /联系信息/],
    [(record: any) => { record.addressBefore = '１３８００１３８０００'; }, /联系信息/],
    [(record: any) => { delete record.addressBefore; }, /地址补充来源与原值不一致/],
    [(record: any) => { record.addressFrom = 'unreviewed'; }, /地址补充来源无效/],
    [(record: any) => { record.codeFrom = 'merged:unknown'; }, /信用代码补充来源关联无效/],
  ] as const) {
    const { files, lock, firstBase, edit } = cleanedFixture();
    edit(firstBase + 'chunk-001.v1.json', value => change(value.records[0]));
    assert.throws(() => validateInstitutionReferenceFiles(files, lock), error);
  }
});

test('清理后投影的地址状态必须在索引、搜索和详情中一致且保留原始地址', () => {
  for (const [file, change] of [
    ['index.v1.json', (record: any) => { record.addressStatus = 'unknown'; }],
    ['index.v1.json', (record: any) => { delete record.addressStatus; }],
    ['chunk-001.v1.json', (record: any) => { record.addressStatus = 'misaligned'; }],
    ['chunk-001.v1.json', (record: any) => { delete record.addressOriginal; }],
    ['chunk-001.v1.json', (record: any) => { record.addressOriginal = 115; }],
    ['chunk-001.v1.json', (record: any) => { record.addressOriginal = 'office@example.com'; }],
  ] as const) {
    const { files, lock, secondBase, edit } = cleanedFixture();
    edit(secondBase + file, value => change(value.records[0]));
    assert.throws(() => validateInstitutionReferenceFiles(files, lock), /地址|索引|无效|联系信息|不一致/);
  }
  const { files, lock, edit } = cleanedFixture();
  edit('data/qcc-institutions/search.v1.json', value => { value.records[1].addressStatus = 'misaligned'; });
  assert.throws(() => validateInstitutionReferenceFiles(files, lock), /搜索索引|不一致/);
});
