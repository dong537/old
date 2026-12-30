import assert from 'node:assert/strict';
import test from 'node:test';
import { gzipSync } from 'node:zlib';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { filterHomeServices, homeServiceDetailPath, homeServiceListHref, isSuspiciousSourceAddress,
  mapHomeServiceDetail, projectHomeService, type HomeServiceRecord } from '../lib/national-home-services';
import { getNationalHomeServices } from '../lib/national-home-services-static';
import { homeServiceShard, homeServiceShardMatches, loadHomeServiceShard, summarizeHomeServiceDirectory } from '../lib/national-home-services-directory';
import { GET as getHomeServiceShardFile, generateStaticParams } from '../app/quanguo/shangmen/records/[file]/route';
import { NationalHomeServiceContent } from '../components/NationalHomeServiceDirectory';
import NationalLtciGuide from '../app/quanguo/changhuxian/page';
import { ltciGuide } from '../lib/ltci-guide';
import { sitePath } from '../lib/site-path';
import McaDetailPage from '../app/quanguo/pingtai/[id]/page';

Object.assign(globalThis, { React });

const source = {
  org_id: 'fixture-100', name: '北京示例护理机构', area: '北京市朝阳区', address: null,
  services: ['机构服务'], home_service_project: null as string | null,
  updated_at: '2026-11-22T10:00:00', status: 'ok' as const,
};

test('home services require an explicit category or project, never a zero price or name inference', () => {
  assert.equal(projectHomeService({ mcaId: source.org_id, regionPath: '北京市/朝阳区' }, source), null);
  const record = projectHomeService({ mcaId: source.org_id, regionPath: '北京市/朝阳区' }, { ...source, services: ['居家养老上门服务'], home_service_project: '生活照料服务,健康管理服务' });
  assert.ok(record);
  assert.equal(record.province, '北京市');
  assert.equal(record.city, '朝阳区');
  assert.deepEqual(record.projects, ['生活照料服务', '健康管理服务']);
  assert.deepEqual(record.evidence, ['服务类别', '上门服务项目']);
  assert.equal(record.updatedAtLocal, source.updated_at);
});

test('home service filtering retains URL state, combines criteria, and clamps pages', () => {
  const fixture: HomeServiceRecord[] = [
    { id: 'fixture-100', name: '甲养老院', province: '北京市', city: '朝阳区', area: '北京市朝阳区', address: '东路一号', categories: ['居家养老上门服务'], projects: ['生活照料服务'], evidence: ['服务类别', '上门服务项目'], updatedAtLocal: source.updated_at, collectorStatus: 'ok' },
    { id: 'fixture-101', name: '乙养老院', province: '河北省', city: '石家庄市', area: '河北省石家庄市', address: null, categories: [], projects: ['健康管理服务'], evidence: ['上门服务项目'], updatedAtLocal: source.updated_at, collectorStatus: 'stale' },
  ];
  const result = filterHomeServices(fixture, new URLSearchParams('province=北京市&city=朝阳区&item=生活照料服务&q=甲&page=999'));
  assert.equal(result.total, 1);
  assert.equal(result.page, 1);
  assert.equal(result.items[0].id, 'fixture-100');
  assert.deepEqual(result.cities, ['朝阳区']);
  assert.match(homeServiceListHref(result.selected, 2), /^\/quanguo\/shangmen\/\?/);
  assert.equal(new URL(homeServiceListHref(result.selected, 2), 'https://example.test').searchParams.get('item'), '生活照料服务');
  assert.equal(filterHomeServices(fixture, new URLSearchParams('q=不存在')).total, 0);
  const multipage = Array.from({ length: 21 }, (_, index) => ({ ...fixture[0], id: `fixture-${index}` }));
  const firstPage = filterHomeServices(multipage, new URLSearchParams());
  const lastPage = filterHomeServices(multipage, new URLSearchParams('page=999'));
  assert.equal(firstPage.items.length, 10);
  assert.equal(firstPage.pageCount, 3);
  assert.equal(lastPage.page, 3);
  assert.deepEqual(lastPage.items.map(record => record.id), ['fixture-20']);
});

test('source address anomalies are labelled without rewriting the source value', () => {
  assert.equal(isSuspiciousSourceAddress('18847971060'), true);
  assert.equal(isSuspiciousSourceAddress(' 188 4797 1060 '), true);
  assert.equal(isSuspiciousSourceAddress('河北省保定市望都县高岭镇杨家村街口'), false);
  assert.equal(isSuspiciousSourceAddress(null), false);
});

test('lazy home-service detail uses the existing public detail file and preserves missing values', async () => {
  assert.equal(await homeServiceDetailPath('fixture-100'),
    '/data/mca-catalog/details/5e9c5ecdf5a9f2fbcc3af07d4454ff202237752342d0c22e5504af4963fa6df3.v1.json');
  const detail = mapHomeServiceDetail({
    schemaVersion: 1, snapshotId: 'catalog-test', mcaId: 'fixture-100', sourceKind: 'csv',
    fields: { org_id: 'fixture-100', service_time: '周一至周五 08:00-17:00', service_radius: '5公里',
      service_radius_explain: null, home_fee_time_min: 50, home_fee_time_max: 100 },
  }, 'fixture-100');
  assert.deepEqual(detail, {
    serviceTime: '周一至周五 08:00-17:00', serviceRange: '5公里', serviceRangeNote: null,
    feeText: '50—100 元/次',
  });
  assert.deepEqual(mapHomeServiceDetail({
    schemaVersion: 1, snapshotId: 'catalog-test', mcaId: 'fixture-100', sourceKind: 'csv',
    fields: { org_id: 'fixture-100', service_time: null, service_radius: null,
      service_radius_explain: null, home_fee_time_min: null, home_fee_time_max: null },
  }, 'fixture-100'), { serviceTime: null, serviceRange: null, serviceRangeNote: null, feeText: null });
  assert.throws(() => mapHomeServiceDetail({
    schemaVersion: 1, snapshotId: 'catalog-test', mcaId: 'other', sourceKind: 'csv', fields: {},
  }, 'fixture-100'), /详情标识/);
});

test('real home service projection is complete within the locked CSV and links unique platform IDs', () => {
  const catalog = getNationalHomeServices();
  assert.equal(catalog.records.length, 9956);
  assert.equal(new Set(catalog.records.map(record => record.id)).size, 9956);
  assert.deepEqual(catalog.provinces, ['安徽省', '北京市', '重庆市', '福建省', '甘肃省', '广东省',
    '广西壮族自治区', '贵州省', '海南省', '河北省', '河南省', '黑龙江省', '湖北省', '湖南省',
    '吉林省', '江苏省', '江西省', '辽宁省', '内蒙古自治区', '宁夏回族自治区', '青海省',
    '山东省', '山西省', '陕西省', '上海市', '四川省', '天津市', '西藏自治区',
    '新疆生产建设兵团', '新疆维吾尔自治区', '云南省', '浙江省'].sort((a, b) => a.localeCompare(b, 'zh-CN')));
  assert.equal(catalog.exportDate, '2026-11-30');
  for (const record of catalog.records) assert.ok(record.evidence.length > 0);
});

test('home service cards show source scope, projects, detail links and a recoverable empty state', () => {
  const catalog = getNationalHomeServices();
  const html = renderToStaticMarkup(React.createElement(NationalHomeServiceContent, { catalog, query: 'province=北京市' }));
  assert.match(html, /for="home-service-city">城市<\/label>/);
  assert.match(html, /服务项目/);
  assert.match(html, /资料快照日期/);
  assert.doesNotMatch(html, /来源表导出日期|CSV 文件日期/);
  assert.match(html, /机构所在地不等于上门服务范围/);
  assert.match(html, /home-service-filter/);
  assert.match(html, /当前筛选/);
  assert.match(html, /服务时间、范围与费用/);
  assert.ok(html.includes('#mca-public-service'));
  assert.doesNotMatch(html, /立即预约|免费上门|可信度 [ABCD]|长护险定点（居家护理）/);
  const empty = renderToStaticMarkup(React.createElement(NationalHomeServiceContent, { catalog, query: 'q=确定不存在的名称123456789' }));
  assert.match(empty, /没有符合条件的记录/);
  assert.ok(empty.includes(`href="${sitePath('/quanguo/shangmen/')}"`));
});

test('city choices stay collapsed until a province is selected', () => {
  const record = getNationalHomeServices().records.find(item => item.province === '北京市');
  assert.ok(record);
  const html = renderToStaticMarkup(React.createElement(NationalHomeServiceContent, {
    catalog: { snapshotId: 'test', exportDate: '2026-11-30', provinces: ['北京市'], records: [record] }, query: '',
  }));
  const cityRow = html.match(/<select[^>]*id="home-service-city"[^>]*>([\s\S]*?)<\/select>/)?.[1] ?? '';
  assert.match(cityRow, /先选省份/);
  assert.doesNotMatch(cityRow, /朝阳区|海淀区|门头沟区/);
});

test('home service page exposes the current service routes', async () => {
  const Page = (await import('../app/quanguo/shangmen/page')).default;
  const html = renderToStaticMarkup(React.createElement(Page));
  assert.match(html, /当前位置：/);
  assert.match(html, /上门养老服务/);
  assert.match(html, /directory-page-heading/);
  assert.match(html, /9,956/);
  assert.equal((html.match(/<article class="home-service-record">/g) ?? []).length, 10);
  assert.doesNotMatch(html, /directory-hero/);
  for (const route of ['/quanguo/pingtai/', '/quanguo/shangmen/', '/quanguo/changhuxian/', '/guangzhou/shangmen/', '/quanguo/shequ/']) {
    assert.ok(html.includes(`href="${route}"`) || html.includes(`href="${route.slice(0, -1)}"`) ||
      html.includes(`href="${sitePath(route)}"`) || html.includes(`href="${sitePath(route).replace(/\/$/, '')}"`), route);
  }
  assert.doesNotMatch(html, /href="[^"]*(?:zhucan|meal)/);
});

test('exported home service shards preserve full search, regional search and pagination', async t => {
  const catalog = getNationalHomeServices();
  const summary = summarizeHomeServiceDirectory(catalog);
  const files = new Set(generateStaticParams().map(({ file }) => file));
  const request = (file: string) => new Request(`https://example.test/quanguo/shangmen/records/${file}`);
  const get = (file: string) => getHomeServiceShardFile(request(file), { params: Promise.resolve({ file }) });
  assert.equal((await get('page-9999.v1.json')).status, 404);
  assert.equal(homeServiceShard(summary, filterHomeServices(catalog.records, new URLSearchParams()).selected, null), null);

  let fetchCalls = 0;
  t.mock.method(globalThis, 'fetch', async (url: string) => {
    fetchCalls++;
    const file = new URL(url, 'https://example.test').pathname.split('/').pop()!;
    assert.ok(files.has(file));
    if (fetchCalls === 1) return new Response(null, { status: 503 });
    return get(file);
  });

  for (const [index, raw] of ['page=99999', 'province=北京市&q=养老', 'q=养老&item=生活照料服务'].entries()) {
    const params = new URLSearchParams(raw);
    const { selected, total, page, pageCount, items } = filterHomeServices(catalog.records, params);
    const shard = homeServiceShard(summary, selected, params.get('page'));
    assert.ok(shard);
    if (index === 0) await assert.rejects(loadHomeServiceShard(shard, summary.snapshotId), /读取失败/);
    const rows = await loadHomeServiceShard(shard, summary.snapshotId);
    assert.deepEqual(homeServiceShardMatches(rows, shard, summary.total, selected, params.get('page')), { total, page, pageCount, items });
  }
  assert.equal(fetchCalls, 4);
  const nationwide = Buffer.from(await (await get('national.v1.json')).arrayBuffer());
  assert.ok(gzipSync(nationwide).byteLength < 800_000);
});

test('obsolete home service shard requests can be aborted', async t => {
  const catalog = getNationalHomeServices();
  const summary = summarizeHomeServiceDirectory(catalog);
  const shard = homeServiceShard(summary, { q: '', province: '', city: '', item: '' }, '30');
  assert.ok(shard);
  let fetchCalls = 0;
  t.mock.method(globalThis, 'fetch', (_url: string | URL | Request, init?: RequestInit) => {
    fetchCalls++;
    return new Promise<Response>((_resolve, reject) => {
      const signal = init?.signal;
      if (!signal) {
        reject(new Error('预期分片请求附带取消信号。'));
        return;
      }
      signal.addEventListener('abort', () => reject(new DOMException('请求已取消。', 'AbortError')), { once: true });
    });
  });

  const controller = new AbortController();
  const request = loadHomeServiceShard(shard, summary.snapshotId, controller.signal);
  controller.abort();
  await assert.rejects(request, { name: 'AbortError' });
  assert.equal(fetchCalls, 1);
});

test('an aborted shard request never poisons the next request for the same shard', async t => {
  const catalog = getNationalHomeServices();
  const summary = summarizeHomeServiceDirectory(catalog);
  const shard = homeServiceShard(summary, { q: '', province: '', city: '', item: '' }, '30');
  assert.ok(shard);
  let fetchCalls = 0;
  t.mock.method(globalThis, 'fetch', (url: string | URL | Request, init?: RequestInit) => {
    fetchCalls++;
    if (fetchCalls === 1) {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('请求已取消。', 'AbortError')), { once: true });
      });
    }
    return Promise.resolve(new Response(JSON.stringify({
      schemaVersion: 1,
      snapshotId: summary.snapshotId,
      file: shard.file,
      records: catalog.records.slice(shard.start ?? 0, (shard.start ?? 0) + shard.count).map(record => [
        record.id, record.name, record.province, record.city, record.area, record.address,
        record.categories, record.projects, record.updatedAtLocal, record.collectorStatus,
      ]),
    }), { headers: { 'content-type': 'application/json' } }));
  });

  const controller = new AbortController();
  const aborted = loadHomeServiceShard(shard, summary.snapshotId, controller.signal);
  controller.abort();
  await assert.rejects(aborted, { name: 'AbortError' });
  const rows = await loadHomeServiceShard(shard, summary.snapshotId);
  assert.equal(rows.length, shard.count);
  assert.equal(fetchCalls, 2);
});

test('a category-only home service link lands on a section that exists in its real detail', async () => {
  const catalog = getNationalHomeServices();
  const record = catalog.records.find(item => item.id === '0605175104f397e2d5b5e3c1c972a501');
  assert.ok(record);
  const html = renderToStaticMarkup(React.createElement(NationalHomeServiceContent, {
    catalog: { ...catalog, records: [record] }, query: '',
  }));
  const target = html.match(/href="([^"]+#mca-public-[^"]+)"/);
  assert.ok(target);
  const hash = new URL(target[1].replaceAll('&amp;', '&'), 'https://example.test').hash.slice(1);
  const detail = renderToStaticMarkup(await McaDetailPage({ params: Promise.resolve({ id: record.id }) }));
  assert.ok(detail.includes(`id="${hash}"`), `详情缺少目标区域：${hash}`);
});

test('unknown URL filters remain selected and visibly explain that no snapshot records match', () => {
  const html = renderToStaticMarkup(React.createElement(NationalHomeServiceContent, {
    catalog: getNationalHomeServices(), query: 'province=未知省份&city=未知城市&item=未知项目',
  }));
  for (const value of ['未知省份', '未知城市', '未知项目']) {
    assert.ok(html.includes(`value="${value}"`));
    assert.ok(html.includes(value));
  }
  assert.match(html, /当前资料无对应记录/);
});

test('national LTCI guide retains dist FAQ and two care paths without nationwide entitlement claims', () => {
  const html = renderToStaticMarkup(React.createElement(NationalLtciGuide));
  assert.match(html, /<details/);
  assert.match(html, /机构护理/);
  assert.match(html, /居家护理/);
  assert.match(html, /不同地区/);
  assert.match(html, /目前可查的详细办理资料：广州/);
  assert.ok(html.includes(`href="${sitePath('/guangzhou/changhuxian/')}"`));
  assert.ok(html.includes(`href="${sitePath('/quanguo/shangmen/')}"`));
  for (const item of ltciGuide.sources) assert.ok(html.includes(item.url));
  assert.doesNotMatch(html, /FAQPage|全部定点机构|2028|立即申请|\d+\s*[%％元]/);
});
