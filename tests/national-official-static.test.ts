import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { loadNationalOfficialCatalog } from '../lib/national-official-static';
import { officialDetailMetadata } from '../lib/national-official-presentation';

test('official detail metadata uses readable source-specific Chinese copy', () => {
  assert.deepEqual(officialDetailMetadata('测试养老院', '北京市'), {
    title: '测试养老院 - 官方来源详情',
    description: '北京市官方历史资料，展示原文记录的信息、资料时点与官方来源。请结合资料日期核对当前情况。',
  });
});

async function fixture(run: (root: string, outside: string) => Promise<void>) {
  const temporary = await mkdtemp(path.join(tmpdir(), 'eldercare-official-static-'));
  const root = path.join(temporary, 'public');
  const outside = path.join(temporary, 'outside');
  const city = path.join(root, 'beijing', 'beijing');
  await mkdir(city, { recursive: true });
  await mkdir(outside);
  const sourceId = 'bj-test';
  const records = [0, 1].map(row => ({
    id: sourceId + '-' + (row + 1), sourceId, rowNumber: row + 1,
    name: '同名养老院', address: '地址' + (row + 1), beds: row === 0 ? 0 : null,
    chunk: 'chunk-001.v1.json',
  }));
  const manifest = {
    schemaVersion: 1, snapshotId: 'v1-test', archivedAt: '2026-12-14', rowCount: 2,
    sources: [{ id: sourceId, province: '北京市', city: '北京市', scope: '历史名单',
      title: '官方历史名单', url: 'https://example.gov.cn/list', publishedAt: '2026-02-10',
      asOf: '2025-12-31', sha256: 'a'.repeat(64), rowCount: 2 }],
    provinces: [{ slug: 'beijing', name: '北京市', count: 2,
      cities: [{ slug: 'beijing', name: '北京市', count: 2, indexPath: 'beijing/beijing/index.v1.json' }] }],
  };
  const index = { schemaVersion: 1, snapshotId: manifest.snapshotId,
    provinceSlug: 'beijing', citySlug: 'beijing', records };
  const chunk = { ...index, records: records.map(({ chunk: _chunk, ...record }) => ({
    ...record, residentCount: null, staffCount: null, services: null,
    facts: [{ key: 'starLevel', value: '三星级' }],
  })) };
  await Promise.all([
    writeFile(path.join(root, 'manifest.v1.json'), JSON.stringify(manifest)),
    writeFile(path.join(city, 'index.v1.json'), JSON.stringify(index)),
    writeFile(path.join(city, 'chunk-001.v1.json'), JSON.stringify(chunk)),
  ]);
  try {
    await run(root, outside);
  } finally {
    await rm(temporary, { recursive: true, force: true });
  }
}

test('static official catalog preserves row identity, zero, missing values and source dates', async () => {
  await fixture(async root => {
    const catalog = await loadNationalOfficialCatalog(root);
    assert.equal(catalog.records.size, 2);
    const first = catalog.records.get('bj-test-1');
    const second = catalog.records.get('bj-test-2');
    assert.ok(first && second);
    assert.equal(first.record.beds, 0);
    assert.equal(second.record.beds, null);
    assert.equal(first.record.name, second.record.name);
    assert.equal(first.provinceSlug, 'beijing');
    assert.equal(first.cityName, '北京市');
    assert.deepEqual(first.record.facts, [{ key: 'starLevel', value: '三星级' }]);
    assert.equal(catalog.manifest.sources[0].asOf, '2025-12-31');
    assert.equal(catalog.manifest.sources[0].publishedAt, '2026-02-10');
  });
});

test('static official catalog rejects missing fact arrays and mixed snapshots', async () => {
  await fixture(async root => {
    const filename = path.join(root, 'beijing', 'beijing', 'chunk-001.v1.json');
    const chunk = JSON.parse(await readFile(filename, 'utf8'));
    delete chunk.records[0].facts;
    await writeFile(filename, JSON.stringify(chunk));
    await assert.rejects(loadNationalOfficialCatalog(root), /详情/);
    chunk.records[0].facts = [];
    chunk.snapshotId = 'v1-other';
    await writeFile(filename, JSON.stringify(chunk));
    await assert.rejects(loadNationalOfficialCatalog(root), /快照/);
  });
});

test('static official catalog rejects a directory junction outside the public projection', async () => {
  await fixture(async (root, outside) => {
    const province = path.join(root, 'beijing');
    await rm(province, { recursive: true });
    await symlink(outside, province, process.platform === 'win32' ? 'junction' : 'dir');
    await mkdir(path.join(outside, 'beijing'));
    await writeFile(path.join(outside, 'beijing', 'index.v1.json'), '{}');
    await assert.rejects(loadNationalOfficialCatalog(root), /超出公开目录/);
  });
});
