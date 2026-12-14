import assert from 'node:assert/strict';
import test from 'node:test';
import { createMcaCatalogIndexLoader, createMcaCatalogSearchIndexLoader } from '../lib/mca-catalog-client';
import { CatalogSnapshotMismatchError } from '../lib/mca-catalog-release';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { buildMcaCatalogShardProjection } from '../lib/mca-catalog-shards';
import type { McaCatalogIndex, McaCatalogManifest } from '../lib/mca-catalog-types';

const record = mcaCatalogLoader.getIndex().records.find(row => row.sourceKind === 'csv' && row.collectorStatus === 'ok')!;
const manifest: McaCatalogManifest = {
  ...mcaCatalogLoader.getManifest(), recordCount: 1, detailCount: 1, csvRowCount: 1, csvStaleCount: 0,
};
const index: McaCatalogIndex = { schemaVersion: 1, snapshotId: manifest.snapshotId, records: [record] };

test('同快照连续及并发读取复用已校验结果，新的快照重新读取', async () => {
  const requests: { href: string; init?: RequestInit }[] = [];
  let published = index;
  const load = createMcaCatalogIndexLoader(async (href, init) => {
    requests.push({ href: String(href), init });
    return Response.json(published);
  });
  const [first, concurrent] = await Promise.all([load(manifest), load(manifest)]);
  assert.equal(first.records[0].mcaId, record.mcaId);
  assert.equal(first, concurrent);
  assert.equal(await load(manifest), first);
  assert.equal(requests.length, 1, '重复筛选/挂载不应重取整个全国索引');
  assert.equal(new URL(requests[0].href, 'https://directory.test').searchParams.get('snapshot'), manifest.snapshotId);
  assert.equal(requests[0].init?.cache, 'no-cache', '固定路径需要遵守 HTTP 再验证');

  published = { ...index, snapshotId: 'catalog-next-release' };
  const next = await load({ ...manifest, snapshotId: published.snapshotId });
  assert.equal(next.snapshotId, published.snapshotId);
  assert.notEqual(next, first);
  assert.equal(requests.length, 2);
});

test('网络失败、HTTP错误、无效数据和版本失配不会污染缓存，重试仍校验', async () => {
  const failures: (() => Promise<Response>)[] = [
    async () => { throw new Error('network unavailable'); },
    async () => new Response('unavailable', { status: 503 }),
    async () => Response.json({ ...index, records: [] }),
    async () => Response.json({ ...index, records: [{ ...record, mcaId: 'invalid/id' }] }),
    async () => Response.json({ ...index, snapshotId: 'catalog-other-release' }),
  ];
  for (const fail of failures) {
    let requests = 0;
    const load = createMcaCatalogIndexLoader(async () => ++requests === 1 ? fail() : Response.json(index));
    await assert.rejects(load(manifest));
    const recovered = await load(manifest);
    assert.equal(recovered.snapshotId, manifest.snapshotId);
    assert.equal(recovered.records[0].mcaId, record.mcaId);
    assert.equal(requests, 2);
  }
  const mismatch = createMcaCatalogIndexLoader(async () => Response.json({ ...index, snapshotId: 'catalog-other-release' }));
  await assert.rejects(mismatch(manifest), CatalogSnapshotMismatchError);
});

test('只保留最近快照，切回已被替换的快照必须重新校验', async () => {
  let requests = 0;
  let published = index;
  const load = createMcaCatalogIndexLoader(async () => { requests++; return Response.json(published); });
  await load(manifest);
  published = { ...index, snapshotId: 'catalog-next-release' };
  await load({ ...manifest, snapshotId: published.snapshotId });
  await assert.rejects(load(manifest), CatalogSnapshotMismatchError);
  assert.equal(requests, 3);
});

test('compact search loader validates snapshot, record count, deduplicates concurrent reads, and retries failures', async () => {
  const directory = buildMcaCatalogShardProjection(index).directory;
  const searchManifest: McaCatalogManifest = {
    ...manifest,
    directory,
  };
  const tuple = [
    record.mcaId, record.detailPath, record.name, record.facilityTypeLabel, record.regionLabel,
    record.regionPath, record.address, record.listedBeds, record.nursingBeds,
    record.listedMonthlyFeeMin, record.listedMonthlyFeeMax, record.platformStarCode,
    record.evaluationCount, record.overallEvaluation, record.hasDetail, record.listObservationCount,
    record.detailObservationCount, record.conflictFields, record.serviceCategoryLabel,
    record.listObservedAtUtc, record.sourceKind, record.collectorStatus, record.csvUpdatedAtLocal,
  ];
  const payload = { schemaVersion: 1, snapshotId: searchManifest.snapshotId, records: [tuple] };
  const requests: string[] = [];
  let searchRequestInit: RequestInit | undefined;
  let failFirst = true;
  const load = createMcaCatalogSearchIndexLoader(async (input, init) => {
    requests.push(String(input));
    searchRequestInit = init;
    if (failFirst) {
      failFirst = false;
      return new Response('unavailable', { status: 503 });
    }
    return Response.json(payload);
  });

  await assert.rejects(load(searchManifest), /HTTP 503/);
  const [first, concurrent] = await Promise.all([load(searchManifest), load(searchManifest)]);
  assert.equal(first.length, 1);
  assert.equal(first, concurrent);
  assert.equal(first[0].mcaId, record.mcaId);
  assert.equal(requests.length, 2);
  assert.match(requests[1], /\/data\/mca-catalog\/search\.v1\.json\?snapshot=/);
  assert.equal(searchRequestInit?.cache, 'force-cache', 'snapshot-bound indexes can be reused across full-page searches');

  const invalid = createMcaCatalogSearchIndexLoader(async () => Response.json({
    ...payload, records: [[...tuple.slice(0, -1)]],
  }));
  await assert.rejects(invalid(searchManifest), /格式|字段/);
});
