import assert from 'node:assert/strict';
import test from 'node:test';
import {
  enterpriseArticleHref, enterpriseArticleListHref, safeEnterpriseArticleReturnPath,
  loadEnterpriseArticleManifest, loadEnterpriseArticleIndex, loadEnterpriseArticle,
  searchEnterpriseArticles,
} from '../lib/enterprise-article-search';

const provinceSlug = 'p-aabbccddeeff';
const citySlug = 'c-112233445566';
const id = 'qcc-n-' + 'a'.repeat(20);
const source = { id: 'source-1', filename: '北京.xlsx', sha256: 'b'.repeat(64), rowCount: 2 };
const manifest = {
  schemaVersion: 1 as const, snapshotId: 'v1-article-test', sourceSnapshotId: 'v1-source-test',
  exportedAt: '2026-11-16', publishedAt: '2026-11-30', updatedAt: '2026-11-30',
  total: 1, sourceRowCount: 2, excluded: { missing: 1, invalid: 0 }, chunkSize: 100 as const,
  contentSha256: 'c'.repeat(64), sourceFiles: [source],
  provinces: [{ slug: provinceSlug, name: '北京市', count: 1,
    cities: [{ slug: citySlug, name: '北京市', count: 1,
      indexPath: provinceSlug + '/' + citySlug + '/index.v1.json' }] }],
};
const index = {
  schemaVersion: 1 as const, snapshotId: manifest.snapshotId, provinceSlug, citySlug,
  records: [{ id, name: '甲养老服务有限公司', creditCode: '91110101MA00000001',
    title: '甲养老服务有限公司：登记资料说明', summary: '依据注明日期的登记快照整理，实际服务与运营关系仍需核实。',
    sourceId: source.id, rowNumber: 3, chunk: 'chunk-001.v1.json' }],
};
const article = {
  id, name: index.records[0].name, creditCode: index.records[0].creditCode,
  province: '北京市', city: '北京市', district: '朝阳区', title: '甲养老服务有限公司：登记资料说明',
  summary: '依据注明日期的登记快照整理，实际服务与运营关系仍需核实。', authorLabel: '本站资料整理',
  publishedAt: '2026-11-30', updatedAt: '2026-11-30', evidenceAsOf: '2026-11-16',
  registrationStatus: '存续', sections: [{ heading: '登记快照', paragraphs: ['导出记录列示登记状态为存续。'] }],
  source: { sourceId: source.id, filename: source.filename, sha256: source.sha256, rowNumber: 3 },
  sourceSnapshotId: manifest.sourceSnapshotId,
};
const chunk = { schemaVersion: 1 as const, snapshotId: manifest.snapshotId, provinceSlug, citySlug, records: [article] };

function jsonFetch(files: Record<string, unknown>, requested: string[] = []): typeof fetch {
  return (async (input: RequestInfo | URL) => {
    const url = String(input);
    requested.push(url);
    return url in files ? new Response(JSON.stringify(files[url]), { status: 200 }) : new Response('missing', { status: 404 });
  }) as typeof fetch;
}

test('enterprise article query routes preserve safe city filters and reject external return paths', () => {
  const from = enterpriseArticleListHref({ province: provinceSlug, city: citySlug, q: '养老', page: 2 });
  assert.equal(safeEnterpriseArticleReturnPath(from), from);
  const href = enterpriseArticleHref(provinceSlug, citySlug, id, from);
  const url = new URL(href, 'https://local.test');
  assert.equal(url.pathname, '/quanguo/zhuti/wenzhang/detail/');
  assert.equal(url.searchParams.get('id'), id);
  assert.equal(url.searchParams.get('from'), from);
  for (const unsafe of ['https://evil.test/', '//evil.test/', '/rules/', '/quanguo/zhuti/wenzhang/?next=x',
    '/quanguo/zhuti/wenzhang/?q=x&q=y', '/quanguo/zhuti/wenzhang/?province=../private']) {
    assert.equal(safeEnterpriseArticleReturnPath(unsafe), '/quanguo/zhuti/wenzhang/');
  }
  assert.throws(() => enterpriseArticleHref('../private', citySlug, id), /参数/);
});

test('enterprise article loader reads only selected city and chunk, with base path', async () => {
  const previous = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const requested: string[] = [];
    const root = '/eldercare/data/enterprise-articles/';
    const fetcher = jsonFetch({ [root + 'manifest.v1.json']: manifest,
      [root + provinceSlug + '/' + citySlug + '/index.v1.json']: index,
      [root + provinceSlug + '/' + citySlug + '/chunk-001.v1.json']: chunk }, requested);
    const signal = new AbortController().signal;
    const loaded = await loadEnterpriseArticleManifest(signal, fetcher);
    assert.deepEqual(requested, [root + 'manifest.v1.json']);
    const city = await loadEnterpriseArticleIndex(loaded, provinceSlug, citySlug, signal, fetcher);
    assert.equal((await loadEnterpriseArticle(loaded, city, id, signal, fetcher))?.title, article.title);
    assert.equal(requested.length, 3);
    assert.equal(await loadEnterpriseArticle(loaded, city, 'qcc-n-' + 'f'.repeat(20), signal, fetcher), null);
    assert.equal(requested.length, 3);
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
    else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previous;
  }
});

test('enterprise article loader rejects mismatched provenance, unsafe paths and oversized chunks', async () => {
  const base = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH === '/eldercare' ? '/eldercare' : '';
  const root = base + '/data/enterprise-articles/' + provinceSlug + '/' + citySlug + '/';
  const signal = new AbortController().signal;
  await assert.rejects(loadEnterpriseArticleIndex(manifest, '../private', citySlug, signal, jsonFetch({})), /地区/);
  await assert.rejects(loadEnterpriseArticleIndex(manifest, provinceSlug, citySlug, signal,
    jsonFetch({ [root + 'index.v1.json']: { ...index, snapshotId: 'wrong' } })), /快照/);
  for (const bad of [{ ...article, sourceSnapshotId: 'wrong' }, { ...article, name: '乙公司' },
    { ...article, source: { ...article.source, sha256: 'd'.repeat(64) } }]) {
    await assert.rejects(loadEnterpriseArticle(manifest, index, id, signal,
      jsonFetch({ [root + 'chunk-001.v1.json']: { ...chunk, records: [bad] } })), /不一致/);
  }
  await assert.rejects(loadEnterpriseArticle(manifest, index, id, signal,
    jsonFetch({ [root + 'chunk-001.v1.json']: { ...chunk, records: Array(101).fill(article) } })), /分块/);
  await assert.rejects(loadEnterpriseArticle(manifest, index, id, signal, jsonFetch({})), /HTTP 404/);
});

test('enterprise article city search uses real names and clamps pagination', () => {
  const many = { ...index, records: Array.from({ length: 21 }, (_, i) => ({ ...index.records[0],
    id: 'qcc-n-' + i.toString(16).padStart(20, '0'), name: i === 20 ? '福康养老服务公司' : '登记主体' + i })) };
  assert.equal(searchEnterpriseArticles(many, { q: '福康 养老' }).total, 1);
  assert.equal(searchEnterpriseArticles(many, { page: 99 }).page, 2);
  assert.equal(searchEnterpriseArticles(many, { q: '没有结果' }).pageCount, 1);
});

test('two XLSX header rows leave the last source record at rowCount plus two', async () => {
  const base = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH === '/eldercare' ? '/eldercare' : '';
  const path = base + '/data/enterprise-articles/' + provinceSlug + '/' + citySlug + '/index.v1.json';
  const lastRow = { ...index, records: [{ ...index.records[0], rowNumber: source.rowCount + 2 }] };
  const result = await loadEnterpriseArticleIndex(manifest, provinceSlug, citySlug, new AbortController().signal, jsonFetch({ [path]: lastRow }));
  assert.equal(result.records[0].rowNumber, 4);
  await assert.rejects(loadEnterpriseArticleIndex(manifest, provinceSlug, citySlug, new AbortController().signal,
    jsonFetch({ [path]: { ...lastRow, records: [{ ...lastRow.records[0], rowNumber: 2 }] } })), /索引记录不一致/);
  await assert.rejects(loadEnterpriseArticleIndex(manifest, provinceSlug, citySlug, new AbortController().signal,
    jsonFetch({ [path]: { ...lastRow, records: [{ ...lastRow.records[0], rowNumber: 5 }] } })), /索引记录不一致/);
});
