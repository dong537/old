import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { MCA_CATALOG_CSV_FIELDS, MCA_CATALOG_FIELD_DEFINITIONS } from '../lib/mca-catalog-types';
import { MCA_CATALOG_SOURCE_LOCK, validateMcaCatalogOutput } from '../scripts/check-mca-catalog-output';
import { scanPublicOutput } from '../scripts/check-public-output';
import { createMcaCatalogLoader } from '../lib/mca-catalog-static';
import { buildMcaCatalogShardProjection } from '../lib/mca-catalog-shards';
import { redactMcaPublicText } from '../lib/mca-public-text';

const root = 'data/mca-catalog/';
const sourceSha = 'a'.repeat(64);
const observedManifest = JSON.parse(readFileSync('public/data/mca-observed/manifest.v1.json', 'utf8'));
const old = JSON.parse(readFileSync('public/data/mca-observed/index.v1.json', 'utf8')).records.find(
  (row: { hasDetail: boolean; listObservationCount: number }) => !row.hasDetail && row.listObservationCount > 0,
);
const csvId = 'CSV_CATALOG_TEST_1';
const snapshotId = 'catalog-' + createHash('sha256').update(sourceSha + ':' + observedManifest.snapshotId).digest('hex').slice(0, 24);
const detailPath = 'details/' + createHash('sha256').update(csvId).digest('hex') + '.v1.json';
const metadata = {
  description: '全国养老服务信息平台部分机构历史资料的版本化公开投影。',
  fieldDefinitions: structuredClone(MCA_CATALOG_FIELD_DEFINITIONS),
  coverage: {
    included: 'CSV 详情与既有观察索引的按 ID 合并投影。',
    excluded: ['全国全量机构', '当前在营状态', '来源图片资源标识及链接'],
    nationalComplete: false,
    currentStatusVerified: false,
    notes: ['缺失值不等于零，零值也不等于免费。'],
  },
  distributions: [
    { path: 'manifest.v1.json', mediaType: 'application/json', description: '本数据集清单。' },
    { path: 'index.v1.json', mediaType: 'application/json', description: '按机构 ID 编排的公开索引。' },
    { path: 'search.v1.json', mediaType: 'application/json', description: '按机构列表字段生成的轻量全国搜索索引。' },
    { path: 'pages/{page}.v1.json', mediaType: 'application/json', description: '按公开列表页码分块的机构索引。' },
    { path: 'regions/{region}.v1.json', mediaType: 'application/json', description: '按省级地区分块的机构索引。' },
    { path: 'details/{sha256(mcaId)}.v1.json', mediaType: 'application/json', description: '按机构 ID 分发的公开详情。' },
  ],
  license: { status: 'not-stated', note: '原始来源未说明聚合投影的再分发授权。' },
  changelog: [
    { snapshotId: 'catalog-8082485b1df6cabab947878a', csvExportDate: '2026-11-23', generatedAtUtc: '2026-11-23T05:11:48.673Z', csvRowCount: 3497, recordCount: 6520 },
    { snapshotId: 'catalog-53df6b12f2e8de987de35c0d', csvExportDate: '2026-11-25', generatedAtUtc: '2026-11-25T02:10:18.101Z', csvRowCount: 9436, recordCount: 11771 },
    { snapshotId: 'catalog-b2a1cec3e46a468eb37f188e', csvExportDate: '2026-11-30', generatedAtUtc: '2026-11-30T08:04:02.267Z', csvRowCount: 30789, recordCount: 31582 },
  ],
};
const oldFiles = new Map<string, string>([
  ['data/mca-observed/manifest.v1.json', JSON.stringify({
    schemaVersion: 1, scope: 'partial_observed_mca_institutions', snapshotId: observedManifest.snapshotId,
    sourcePage: 'https://yanglao.mca.gov.cn/?#/index/institutionList',
    snapshotCapturedAtUtc: '2026-11-20T00:00:00Z', generatedAtUtc: '2026-11-23T00:00:00Z',
    recordCount: 1, listObservedCount: 1, withDetailCount: 0, detailOnlyCount: 0,
    nationalComplete: false, currentStatusVerified: false,
    sourceSnapshots: [{ lane: 'synthetic', sha256: 'b'.repeat(64), capturedAtUtc: '2026-11-20T00:00:00Z' }],
  })],
  ['data/mca-observed/index.v1.json', JSON.stringify({ schemaVersion: 1, snapshotId: observedManifest.snapshotId, records: [old] })],
]);

function fixture(id = csvId) {
  const rowDetailPath = 'details/' + createHash('sha256').update(id).digest('hex') + '.v1.json';
  const fields: Record<string, unknown> = Object.fromEntries(MCA_CATALOG_CSV_FIELDS.map(key => [key, null]));
  Object.assign(fields, {
    org_id: id, name: '测试养老机构', org_type: '养老机构', area: '北京市 / 东城区',
    area_code: '110101', status: 'ok', updated_at: '2026-11-23T12:34:56',
    total_beds: 0, beds: 12, nursing_beds: 3, tags: ['民办'], services: ['机构服务'],
    found_date: '2021-04-13', fee_detail_json: [
      { serviceType: '机构服务', project: '单人间', priceRangeText: '100元/天' },
    ],
  });
  const csvRecord = { ...old, mcaId: id, name: '测试养老机构', detailPath: rowDetailPath, hasDetail: true,
    listObservationCount: 0, detailObservationCount: 1, listObservedAtUtc: null,
    sourceKind: 'csv', collectorStatus: 'ok', csvUpdatedAtLocal: '2026-11-23T12:34:56' };
  const oldRecord = { ...old, sourceKind: 'observed', collectorStatus: null, csvUpdatedAtLocal: null };
  const index = { schemaVersion: 1 as const, snapshotId, records: [oldRecord, csvRecord] };
  const shardProjection = buildMcaCatalogShardProjection(index);
  const manifest = { schemaVersion: 1, scope: 'partial_mca_csv_catalog', snapshotId,
    observedSnapshotId: observedManifest.snapshotId, sourceCsvSha256: sourceSha,
    csvExportDate: '2026-11-30', generatedAtUtc: '2026-11-30T12:00:00Z',
    csvRowCount: 1, csvStaleCount: 0, observedRecordCount: 1, overlapCount: 0,
    recordCount: 2, detailCount: 1 + Number(old.detailPath !== null),
    directory: shardProjection.directory, nationalComplete: false, currentStatusVerified: false,
    metadata: structuredClone(metadata) };
  const detail = { schemaVersion: 1, snapshotId, mcaId: id, sourceKind: 'csv', fields };
  const files = new Map<string, string>();
  const save = () => {
    const projection = buildMcaCatalogShardProjection(index);
    manifest.directory = projection.directory;
    files.clear();
    files.set(root + 'manifest.v1.json', JSON.stringify(manifest));
    files.set(root + 'index.v1.json', JSON.stringify(index));
    files.set(root + rowDetailPath, JSON.stringify(detail));
    files.set(root + projection.directory.searchIndex.path, JSON.stringify(projection.searchIndex));
    projection.pages.forEach((page, offset) => {
      files.set(root + projection.directory.pages[offset].path, JSON.stringify(page));
    });
    projection.regions.forEach((region, offset) => {
      files.set(root + projection.directory.regions[offset].path, JSON.stringify(region));
    });
  };
  save();
  return { files, manifest, index, detail, fields, save };
}

test('catalog release requires exact typed CSV fields and a complete ID union', () => {
  const data = fixture();
  validateMcaCatalogOutput(data.files, oldFiles);

  (data.fields as Record<string, unknown>).images_json = 'private-photo-file-id';
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /字段|图片/);
  delete (data.fields as Record<string, unknown>).images_json;

  data.fields.total_beds = -1;
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /数值|字段/);
  data.fields.total_beds = 0;

  data.index.records.pop();
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /索引|数量|缺失/);
});

test('catalog manifest requires machine-readable metadata and keeps private image identifiers out', () => {
  const data = fixture();
  assert.doesNotThrow(() => validateMcaCatalogOutput(data.files, oldFiles));

  delete (data.manifest as Record<string, unknown>).metadata;
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /元数据|metadata|清单/);

  data.manifest.metadata = structuredClone(metadata);
  const fieldDefinitions = data.manifest.metadata.fieldDefinitions as unknown[];
  fieldDefinitions.push({
    name: 'images_json', type: 'string', description: 'private', semantics: 'private',
  });
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /图片|images_json|私有|字段/);
});

test('the active release accepts the November 30 source date and rejects the retired batch date', () => {
  const data = fixture();
  assert.doesNotThrow(() => validateMcaCatalogOutput(data.files, oldFiles));
  data.manifest.csvExportDate = '2026-11-25';
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /快照|来源/);
});

test('static loader accepts the active nationwide batch and rejects the retired export date', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-catalog-active-manifest-'));
  try {
    const manifest = { ...JSON.parse(readFileSync('public/data/mca-catalog/manifest.v1.json', 'utf8')),
      csvExportDate: '2026-11-30' };
    writeFileSync(path.join(dir, 'manifest.v1.json'), JSON.stringify(manifest));
    assert.equal(createMcaCatalogLoader(dir).getManifest().csvExportDate, '2026-11-30');
    manifest.csvExportDate = '2026-11-25';
    writeFileSync(path.join(dir, 'manifest.v1.json'), JSON.stringify(manifest));
    assert.throws(() => createMcaCatalogLoader(dir).getManifest(), /清单/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('unresolved nationwide regions retain their source text and do not acquire a guessed region path', () => {
  const data = fixture();
  data.fields.area = '无法归属的地区原文';
  data.index.records[1].regionLabel = '无法归属的地区原文';
  data.index.records[1].regionPath = null;
  data.save();
  assert.doesNotThrow(() => validateMcaCatalogOutput(data.files, oldFiles));
  data.fields.status = 'failed';
  data.index.records[1].collectorStatus = 'failed';
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /状态/);
});

test('nationwide catalog IDs preserve actual short, long numeric and underscore identities only', () => {
  for (const id of ['1234', '12345', '123456', 'ch123', '1234567890123456789012345678901', 'source_20261130_1234567']) {
    const data = fixture(id);
    assert.doesNotThrow(() => validateMcaCatalogOutput(data.files, oldFiles), id);
  }
  for (const id of ['abc', 'CSV-CATALOG-TEST', 'a'.repeat(33), '../bad', '机构1234']) {
    const data = fixture(id);
    assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /身份/);
  }
});

test('static loader can read actual short nationwide IDs while preserving all historical observed IDs', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-catalog-short-id-'));
  try {
    const data = fixture('ch123');
    const observed = JSON.parse(readFileSync('public/data/mca-observed/index.v1.json', 'utf8'));
    const csvRecord = data.index.records[1];
    const records = [...observed.records.map((record: Record<string, unknown>) =>
      ({ ...record, sourceKind: 'observed', collectorStatus: null, csvUpdatedAtLocal: null })), csvRecord];
    const index = { ...data.index, records };
    const projection = buildMcaCatalogShardProjection(index);
    const manifest = { ...data.manifest, observedRecordCount: observed.records.length,
      recordCount: records.length,
      detailCount: observed.records.filter((record: { hasDetail: boolean }) => record.hasDetail).length + 1,
      directory: projection.directory };
    mkdirSync(path.join(dir, 'details'));
    writeFileSync(path.join(dir, 'manifest.v1.json'), JSON.stringify(manifest));
    writeFileSync(path.join(dir, 'index.v1.json'), JSON.stringify(index));
    writeFileSync(path.join(dir, csvRecord.detailPath), JSON.stringify(data.detail));
    const loader = createMcaCatalogLoader(dir);
    assert.equal(loader.getRecord('ch123')?.mcaId, 'ch123');
    assert.equal(loader.getCsvDetail('ch123')?.fields.org_id, 'ch123');
    assert.equal(loader.getIndex().records.length, observed.records.length + 1);
    for (const id of ['CSV-CATALOG-TEST', '../ch123', 'a'.repeat(33), 'abc']) assert.equal(loader.getRecord(id), null);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('catalog release checks snapshot, source lock, status and missing detail', () => {
  const data = fixture();
  const lock = { sourceCsvSha256: sourceSha, csvRowCount: 1, csvStaleCount: 0 };
  validateMcaCatalogOutput(data.files, oldFiles, lock);

  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles,
    { ...lock, sourceCsvSha256: 'b'.repeat(64) }), /来源|SHA|哈希/);

  data.detail.snapshotId = 'catalog-wrong';
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /快照|snapshot/);
  data.detail.snapshotId = snapshotId;

  data.fields.status = 'active';
  data.save();
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /状态|字段/);
  data.fields.status = 'ok';

  data.save();
  data.files.delete(root + detailPath);
  assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), /详情|缺失|数量/);
});

test('public scan delegates approved catalog paths to strict validation and rejects extra files', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-catalog-scan-'));
  const catalog = path.join(dir, 'data', 'mca-catalog');
  try {
    mkdirSync(catalog, { recursive: true });
    writeFileSync(path.join(catalog, 'manifest.v1.json'), '{}');
    await assert.rejects(scanPublicOutput(dir), /MCA目录投影缺失|MCA目录投影.*字段/);
    writeFileSync(path.join(catalog, 'unreviewed.json'), '{}');
    await assert.rejects(scanPublicOutput(dir), /MCA数据|MCA目录投影.*路径/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('published catalog projects every locked CSV row into one typed detail', () => {
  const files = new Map<string, string>();
  const observed = new Map<string, string>();
  function walk(folder: string, result: Map<string, string>): void {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const absolute = path.join(folder, entry.name);
      if (entry.isDirectory()) walk(absolute, result);
      else if (entry.isFile()) result.set(path.relative('public', absolute).split(path.sep).join('/'), readFileSync(absolute, 'utf8'));
    }
  }
  walk('public/data/mca-catalog', files);
  walk('public/data/mca-observed', observed);
  validateMcaCatalogOutput(files, observed, MCA_CATALOG_SOURCE_LOCK);
  const manifest = JSON.parse(files.get(root + 'manifest.v1.json')!);
  assert.equal(manifest.csvExportDate, '2026-11-30');
  assert.equal(manifest.csvRowCount, 30789);
  assert.equal(manifest.recordCount, 31582);
  assert.equal(manifest.detailCount, 30814);
});

test('public scan permits source prose about registration authority only in the reviewed introduction', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-catalog-intro-'));
  const data = fixture();
  const write = () => {
    for (const [relative, value] of [...oldFiles, ...data.files]) {
      const file = path.join(dir, relative);
      mkdirSync(path.dirname(file), { recursive: true });
      writeFileSync(file, value);
    }
  };
  try {
    data.fields.intro = '机构由登记机关备案。' + String.fromCharCode(11);
    data.save(); write();
    assert.equal((await scanPublicOutput(dir)).filesScanned, 8);

    data.fields.intro = '机构由登记机关备案。';
    data.save(); write();
    const page = path.join(dir, 'quanguo', 'pingtai', csvId, 'index.html');
    mkdirSync(path.dirname(page), { recursive: true });
    writeFileSync(page, '<p>机构由登记机关备案。</p><script>"机构由登记机关备案。"</script>');
    assert.equal((await scanPublicOutput(dir)).filesScanned, 9);
    writeFileSync(page, '<p>机构由登记机关备案。</p><div>另一处登记机关字段</div>');
    await assert.rejects(scanPublicOutput(dir), /介绍以外|私有/);
    writeFileSync(page, '<p>机构由登记机关备案。</p>');

    data.fields.service_detail = '登记机关：不应豁免';
    data.save(); write();
    await assert.rejects(scanPublicOutput(dir), /私有/);
    data.fields.service_detail = null;

    data.fields.intro = 'companyCreditCode';
    data.save(); write();
    await assert.rejects(scanPublicOutput(dir), /私有/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('public scan recognizes a reviewed introduction split across Next flight chunks', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-catalog-flight-intro-'));
  const shortId = 'Abc4';
  const data = fixture(shortId);
  const intro = '机构全称：测试养老机构 登记机关：当地民政部门 业务范围：养老服务。';
  data.fields.intro = intro;
  data.save();
  const page = path.join(dir, 'quanguo', 'pingtai', shortId, 'index.html');
  const flight = JSON.stringify({ children: intro });
  const splitAt = flight.indexOf('登记机关') - 8;
  const chunk = (value: string) => '<script>self.__next_f.push([1,' + JSON.stringify(value) + '])</script>';
  const write = (extra = '') => {
    for (const [relative, value] of [...oldFiles, ...data.files]) {
      const file = path.join(dir, relative);
      mkdirSync(path.dirname(file), { recursive: true });
      writeFileSync(file, value);
    }
    mkdirSync(path.dirname(page), { recursive: true });
    writeFileSync(page, '<p>' + intro + '</p>' + chunk(flight.slice(0, splitAt)) +
      chunk(flight.slice(splitAt)) + extra);
  };
  try {
    write();
    assert.equal((await scanPublicOutput(dir)).filesScanned, 9);
    write(chunk(JSON.stringify({ children: '另一处登记机关字段不可借用介绍豁免' })));
    await assert.rejects(scanPublicOutput(dir), /介绍以外|私有/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

const reviewedSourceProse = [
  ['1202434023692701696xk_', 'intro'],
  ['1256207956774318080', 'intro'],
  ['3c4676917bba48ceb7b31072d69a1fde', 'intro'],
  ['fa1baf2eb663415ead2a03e1702c282a', 'intro'],
  ['1221754927413669888', 'service_detail'],
  ['1221754927413669888', 'service_radius_explain'],
  ['39245B44DEF441A7ADCF16AAC350D572', 'service_detail'],
  ['52c24c99214646ff8a65f734ab099031', 'service_radius'],
  ['ba22bfa791ae4bd4beb1244fde7c74b4', 'service_radius'],
] as const;

function sourceProse(id: string, field: string): string {
  const file = createHash('sha256').update(id).digest('hex') + '.v1.json';
  const detail = JSON.parse(readFileSync('public/' + root + 'details/' + file, 'utf8'));
  assert.equal(typeof detail.fields[field], 'string');
  return redactMcaPublicText(detail.fields[field]);
}

function writeScanFixture(dir: string, data: ReturnType<typeof fixture>): void {
  data.save();
  for (const [relative, value] of [...oldFiles, ...data.files]) {
    const file = path.join(dir, relative);
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(file, value);
  }
}

test('public scan accepts only the nine individually reviewed source paragraphs', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-reviewed-prose-'));
  try {
    for (const [id, field] of reviewedSourceProse) {
      const data = fixture(id);
      data.fields[field] = sourceProse(id, field);
      writeScanFixture(dir, data);
      assert.equal((await scanPublicOutput(dir)).filesScanned, 8);
      for (const file of data.files.keys()) rmSync(path.join(dir, file));
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('reviewed ordinary words cannot authorize another ID, field, changed text or private payload', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-reviewed-prose-boundary-'));
  const id = reviewedSourceProse[0][0];
  const prose = sourceProse(id, 'intro');
  try {
    for (const [recordId, field, value] of [
      [csvId, 'intro', prose], [id, 'service_detail', prose], [id, 'intro', prose + '。'],
      [id, 'intro', prose + ' companyCreditCode'], [id, 'intro', prose + ' paidInCapital'],
      [id, 'intro', prose + ' Bearer scanner_private_token_123456789'],
    ]) {
      const data = fixture(recordId);
      data.fields[field] = value;
      writeScanFixture(dir, data);
      await assert.rejects(scanPublicOutput(dir), /私有|凭据/);
      for (const file of data.files.keys()) rmSync(path.join(dir, file));
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('rendered source prose is checked across Flight chunks and all remaining private markers', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'mca-reviewed-prose-flight-'));
  const id = reviewedSourceProse[0][0];
  const prose = sourceProse(id, 'intro');
  const data = fixture(id);
  data.fields.intro = prose;
  const page = path.join(dir, 'quanguo', 'pingtai', id, 'index.html');
  const serialized = JSON.stringify({ children: prose });
  const split = serialized.indexOf('实缴资本') + 2;
  const chunk = (value: string) => '<script>self.__next_f.push([1,' + JSON.stringify(value) + '])</script>';
  const render = (extra = '') => {
    writeScanFixture(dir, data);
    mkdirSync(path.dirname(page), { recursive: true });
    writeFileSync(page, '<p>' + prose + '</p>' + chunk(serialized.slice(0, split)) + chunk(serialized.slice(split)) + extra);
  };
  try {
    render();
    assert.equal((await scanPublicOutput(dir)).filesScanned, 9);
    for (const extra of ['<p>另一处登记机关字段</p>', '<p>另一处实缴资本字段</p>',
      '<p>enterpriseType</p>', '<p>Bearer scanner_private_token_123456789</p>',
      chunk('{"children":"companyCredit') + chunk('Code"}')]) {
      render(extra);
      await assert.rejects(scanPublicOutput(dir), /私有|凭据/);
    }
    data.fields.intro = null;
    writeScanFixture(dir, data);
    writeFileSync(page, '<h1>测试养老机构</h1>' + chunk('{"children":"companyCredit') + chunk('Code"}'));
    await assert.rejects(scanPublicOutput(dir), /私有/);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test('typed catalog checker rejects remaining personal document values without echoing them', () => {
  const personalDocument = '11010519491231002X';
  const data = fixture();
  for (const field of ['intro', 'service_detail', 'contact']) {
    data.fields[field] = '身份证：' + personalDocument;
    data.save();
    assert.throws(() => validateMcaCatalogOutput(data.files, oldFiles), (error: unknown) => {
      assert.ok(error instanceof Error);
      assert.doesNotMatch(error.message, new RegExp(personalDocument));
      return /证件|身份/.test(error.message);
    });
    data.fields[field] = null;
  }
});
