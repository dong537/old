import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { InstitutionReferenceDirectoryContent } from '../components/InstitutionReferenceDirectoryView';
import { InstitutionReferenceDetailContent } from '../components/InstitutionReferenceDetailView';
import { sitePath } from '../lib/site-path';
import {
  findReferenceCity, findReferenceRecord, loadReferenceChunk, loadReferenceIndex,
  loadReferenceManifest, loadReferenceNationalSearchIndex, loadReferenceProvinceIndexes, referenceListHref,
  safeReferenceReturnPath, searchReferenceNationalRecords, searchReferenceProvinceRecords, searchReferenceRecords,
} from '../lib/institution-reference-search';
import type { ReferenceChunk, ReferenceIndex, ReferenceManifest } from '../lib/institution-reference-types';
import { REFERENCE_SOURCE_FIELD_NAMES } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });
const sourceFields = Object.fromEntries(REFERENCE_SOURCE_FIELD_NAMES.map(key => [key, null]));

const manifest: ReferenceManifest = {
  schemaVersion: 1, snapshotId: 'v1-test', receivedAt: '2026-11-17', rowCount: 3,
  source: { title: '养老机构信息.xlsx · 企查查来源', sha256: 'a'.repeat(64), asOf: null },
  provinces: [{ slug: 'hebei', name: '河北省', count: 3, cities: [{ slug: 'shijiazhuang', name: '石家庄市', count: 3, indexPath: 'hebei/shijiazhuang/index.v1.json' }] }],
};
const index: ReferenceIndex = {
  schemaVersion: 1, snapshotId: 'v1-test', provinceSlug: 'hebei', citySlug: 'shijiazhuang',
  records: [
    { id: 'qref-a1-2', sourceRow: 2, name: '甲养老院', region: '河北省石家庄市长安区', address: '甲路1号', beds: 0, chunk: 'chunk-001.v1.json' },
    { id: 'qref-a1-3', sourceRow: 3, name: '乙养老院', region: '河北省石家庄市桥西区', address: null, beds: 58, chunk: 'chunk-001.v1.json' },
    { id: 'qref-a1-4', sourceRow: 4, name: '甲养老院', region: '河北省石家庄市裕华区', address: '乙路2号', beds: 60, chunk: 'chunk-001.v1.json' },
  ],
};
const chunk: ReferenceChunk = {
  schemaVersion: 1, snapshotId: 'v1-test', provinceSlug: 'hebei', citySlug: 'shijiazhuang',
  records: [
    { id: 'qref-a1-2', sourceRow: 2, name: '甲养老院', region: '河北省石家庄市长安区', address: '甲路1号', beds: 0, creditCode: '52110101MJ0189463E', codeStatus: 'valid', sourceFields },
    { id: 'qref-a1-3', sourceRow: 3, name: '乙养老院', region: '河北省石家庄市桥西区', address: null, beds: 58, creditCode: null, codeStatus: 'invalid', sourceFields },
    { id: 'qref-a1-4', sourceRow: 4, name: '甲养老院', region: '河北省石家庄市裕华区', address: '乙路2号', beds: 60, creditCode: null, codeStatus: 'missing', sourceFields },
  ],
};

function jsonFetch(files: Record<string, unknown>, requested: string[], inits?: (RequestInit | undefined)[]): typeof fetch {
  return (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    requested.push(url);
    inits?.push(init);
    return url in files ? new Response(JSON.stringify(files[url]), { status: 200 }) : new Response('missing', { status: 404 });
  }) as typeof fetch;
}

test('reference detail loader requires every original column and preserves raw values without accepting nested fields', async () => {
  const uri = sitePath('/data/qcc-institutions/hebei/shijiazhuang/chunk-001.v1.json');
  const rawFields = { ...sourceFields, '统一社会信用代码': '-', '地址': '联系 13800000000 office@example.com', '床位数': 0, '经度': 113.1, '城市': '' };
  const records = chunk.records.map(record => ({ ...record, sourceFields: rawFields }));
  const load = (fields: unknown) => loadReferenceChunk(manifest, index, 'chunk-001.v1.json', new AbortController().signal,
    jsonFetch({ [uri]: { ...chunk, records: records.map((record, at) => at === 0 ? { ...record, sourceFields: fields } : record) } }, []));
  const details = await load(rawFields);
  assert.deepEqual(details.records[0].sourceFields, rawFields);
  for (const invalid of [undefined, {}, { ...rawFields, 'extra': 'no' }, { ...rawFields, '地址': {} }, { ...rawFields, '地址': true }]) {
    await assert.rejects(load(invalid), /详情|索引|格式/);
  }
});

test('reference search preserves source rows, filters region, and keeps zero beds', () => {
  const result = searchReferenceRecords(index, { province: 'hebei', city: 'shijiazhuang', q: '甲' });
  assert.deepEqual(result.items.map(item => item.sourceRow), [2, 4]);
  assert.equal(result.items[0].beds, 0);
  assert.equal(searchReferenceRecords(index, { province: 'hebei', city: 'shijiazhuang', q: '桥西' }).items[0].address, null);
  assert.deepEqual(searchReferenceRecords(index, { province: 'hebei', city: 'shijiazhuang', q: '不存在' }).items, []);
  assert.deepEqual(searchReferenceRecords(index, { province: 'hebei', city: 'shijiazhuang', page: 'abc' }).issues, ['页码无效，已返回第1页。']);
  assert.throws(() => searchReferenceRecords(index, { province: 'hunan', city: 'shijiazhuang' }), /地区/);
});

test('reference detail cleanup metadata retains observations and rejects malformed evidence', async () => {
  const uri = sitePath('/data/qcc-institutions/hebei/shijiazhuang/chunk-001.v1.json');
  const metadata = {
    mergedFrom: [{ id: 'qref-a1-8', sourceRow: 8, reason: 'duplicate', beds: 80, address: '丙路3号' }],
    officialVerified: { orgId: 'org-1', evidence: '官方资料', verdict: '核验一致', checked: '2026-12-15' },
    addressBefore: '甲养老院', addressFrom: '官方资料', addressOriginal: '甲养老院', codeFrom: '登记资料',
  };
  const load = (extra: Record<string, unknown>) => loadReferenceChunk(manifest, index, 'chunk-001.v1.json', new AbortController().signal,
    jsonFetch({ [uri]: { ...chunk, records: chunk.records.map((record, at) => at === 0 ? { ...record, ...extra } : record) } }, []));
  const loaded = await load(metadata);
  assert.deepEqual(loaded.records[0].mergedFrom, metadata.mergedFrom);
  assert.deepEqual(loaded.records[0].officialVerified, metadata.officialVerified);
  for (const invalid of [
    { unknownCleanupField: 'no' }, { mergedFrom: [{ id: 'qref-a1-8', sourceRow: 8, reason: 'duplicate', beds: -1 }] },
    { officialVerified: { ...metadata.officialVerified, checked: 123 } }, { addressStatus: 'unknown' },
  ]) await assert.rejects(load(invalid), /详情|索引|格式/);
});

test('national reference search keeps the record province and does not infer a region from its name', () => {
  const national = {
    schemaVersion: 1 as const, snapshotId: 'v1-test', records: index.records.map(record => ({
      ...record, provinceSlug: 'hebei', citySlug: 'shijiazhuang',
    })),
  };
  const result = searchReferenceNationalRecords(national, { q: '甲养老院' });
  assert.deepEqual(result.items.map(item => item.sourceRow), [2, 4]);
  assert.equal(result.items[0].provinceSlug, 'hebei');
  assert.equal(result.province, '');
});

test('national reference loader checks the snapshot and every record region', async () => {
  const records = index.records.map(record => ({ ...record, provinceSlug: 'hebei', citySlug: 'shijiazhuang' }));
  const path = sitePath('/data/qcc-institutions/search.v1.json?snapshot=' + manifest.snapshotId);
  const requested: string[] = [];
  const requestInits: (RequestInit | undefined)[] = [];
  const nationalIndex = { schemaVersion: 1, snapshotId: manifest.snapshotId, records };
  const loaded = await loadReferenceNationalSearchIndex(manifest, new AbortController().signal,
    jsonFetch({ [path]: nationalIndex }, requested, requestInits));
  assert.deepEqual(requested, [path]);
  assert.equal(loaded.records.length, manifest.rowCount);
  assert.equal(requestInits[0]?.cache, 'force-cache');

  await assert.rejects(loadReferenceNationalSearchIndex(manifest, new AbortController().signal,
    jsonFetch({ [path]: { ...nationalIndex, snapshotId: 'v1-old' } }, [])), /快照/);
  await assert.rejects(loadReferenceNationalSearchIndex(manifest, new AbortController().signal,
    jsonFetch({ [path]: { ...nationalIndex, records: records.map(record => ({ ...record, provinceSlug: 'unknown' })) } }, [])), /记录无效/);
  await assert.rejects(loadReferenceNationalSearchIndex(manifest, new AbortController().signal,
    jsonFetch({ [path]: { ...nationalIndex, records: records.map(record => ({ ...record, citySlug: 'unknown' })) } }, [])), /记录无效/);
  await assert.rejects(loadReferenceNationalSearchIndex(manifest, new AbortController().signal,
    jsonFetch({ [path]: { ...nationalIndex, records: records.map((record, at) => at === 1 ? { ...record, id: records[0].id, sourceRow: records[0].sourceRow } : record) } }, [])), /记录无效/);
});

test('national reference results do not display a prompt to choose a province', () => {
  const nationalIndex = {
    schemaVersion: 1 as const, snapshotId: manifest.snapshotId,
    records: index.records.map(record => ({ ...record, provinceSlug: 'hebei', citySlug: 'shijiazhuang' })),
  };
  for (const q of ['甲', '不存在的机构']) {
    const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, {
      manifest, index: null, nationalIndex, query: { q },
    }));
    assert.match(html, /全国线索/);
    assert.doesNotMatch(html, /先选择省份|<h2[^>]*>选择省份<\/h2>/);
  }
});

test('reference URLs preserve only local bounded search state', () => {
  const from = referenceListHref({ province: 'hebei', city: 'shijiazhuang', q: '养老', page: 2 });
  assert.equal(from, '/quanguo/cankao/?province=hebei&city=shijiazhuang&q=%E5%85%BB%E8%80%81&page=2');
  assert.equal(safeReferenceReturnPath(from), from);
  assert.equal(safeReferenceReturnPath('/'), '/');
  const homepageReturn = '/?province=hebei&city=shijiazhuang&page=3';
  assert.equal(safeReferenceReturnPath(homepageReturn), '/quanguo/cankao/?province=hebei&city=shijiazhuang&page=3');
  const provinceOnly = referenceListHref({ province: 'hebei', q: '养老', page: 2 });
  assert.equal(provinceOnly, '/quanguo/cankao/?province=hebei&q=%E5%85%BB%E8%80%81&page=2');
  assert.equal(safeReferenceReturnPath(provinceOnly), provinceOnly);
  assert.equal(safeReferenceReturnPath('/quanguo/cankao/sheng/p-hebei/'), '/quanguo/cankao/sheng/p-hebei/');
  assert.equal(safeReferenceReturnPath('/quanguo/cankao/sheng/p-hebei/page/3/'), '/quanguo/cankao/sheng/p-hebei/page/3/');
  for (const bad of ['https://evil.test/', '//evil.test/', '/?next=x', '/?province=a&province=b&city=c', '/?province=a&page=1', '/?province=a&city=b&page=0', '/?province=a&city=b&page=9007199254740992', '/quanguo/cankao/?next=x', '/quanguo/cankao/?q=x&q=y', '/quanguo/cankao/?city=x', '/quanguo/cankao/?q=%0A', '/quanguo/cankao/?q=' + 'x'.repeat(1300)]) {
    assert.equal(safeReferenceReturnPath(bad), '/quanguo/cankao/');
  }
  assert.equal(safeReferenceReturnPath('/quanguo/cankao/sheng/p-hebei/page/9007199254740992/'), '/quanguo/cankao/');
});

test('reference directory reuses loaded data across keyword changes and passes the current URL query to results', () => {
  const source = readFileSync(new URL('../components/InstitutionReferenceDirectoryView.tsx', import.meta.url), 'utf8');
  assert.match(source, /const dataKey = locationKey \+ .*national-search.*region-data/);
  assert.match(source, /query=\{query\}/);
  assert.doesNotMatch(source, /queryKey = locationKey \+ .*query\.q/);
});

test('province loader reads only that province and rejects missing or mismatched city indexes', async () => {
  const tangshan: ReferenceIndex = {
    ...index, citySlug: 'tangshan', records: [
      { id: 'qref-a1-5', sourceRow: 5, name: '唐山养老院', region: '河北省唐山市路北区', address: '丙路3号', beds: 80, chunk: 'chunk-001.v1.json' },
    ],
  };
  const provinceManifest: ReferenceManifest = {
    ...manifest, rowCount: 5, provinces: [
      { ...manifest.provinces[0], count: 4, cities: [...manifest.provinces[0].cities,
        { slug: 'tangshan', name: '唐山市', count: 1, indexPath: 'hebei/tangshan/index.v1.json' }] },
      { slug: 'hunan', name: '湖南省', count: 1, cities: [{ slug: 'changsha', name: '长沙市', count: 1, indexPath: 'hunan/changsha/index.v1.json' }] },
    ],
  };
  const first = sitePath('/data/qcc-institutions/hebei/shijiazhuang/index.v1.json');
  const second = sitePath('/data/qcc-institutions/hebei/tangshan/index.v1.json');
  const requested: string[] = [];
  const indexes = await loadReferenceProvinceIndexes(provinceManifest, 'hebei', new AbortController().signal,
    jsonFetch({ [first]: index, [second]: tangshan }, requested));
  assert.deepEqual(requested, [first, second]);
  assert.deepEqual(searchReferenceProvinceRecords(provinceManifest, indexes, { province: 'hebei' }).items.map(item => item.sourceRow), [2, 3, 4, 5]);
  assert.equal(searchReferenceProvinceRecords(provinceManifest, indexes, { province: 'hebei', q: '唐山' }).items[0].citySlug, 'tangshan');
  assert.throws(() => searchReferenceProvinceRecords(provinceManifest, [index], { province: 'hebei' }), /省份/);
  assert.throws(() => searchReferenceProvinceRecords(provinceManifest, [index, { ...tangshan, records: [{ ...tangshan.records[0], sourceRow: 2 }] }], { province: 'hebei' }), /重复/);
  await assert.rejects(loadReferenceProvinceIndexes(provinceManifest, 'hebei', new AbortController().signal,
    jsonFetch({ [first]: index }, [])), /HTTP 404/);
  await assert.rejects(loadReferenceProvinceIndexes(provinceManifest, 'other', new AbortController().signal,
    jsonFetch({}, [])), /省份/);
});

test('province loader starts every city request together and retains manifest order', async () => {
  const cities = Array.from({ length: 8 }, (_, at) => ({
    slug: 'city-' + at, name: '城市' + at, count: 1, indexPath: 'hebei/city-' + at + '/index.v1.json',
  }));
  const provinceManifest: ReferenceManifest = {
    ...manifest, rowCount: cities.length,
    provinces: [{ ...manifest.provinces[0], count: cities.length, cities }],
  };
  const pending: { path: string; resolve: (response: Response) => void }[] = [];
  const fetcher = ((input: RequestInfo | URL) => new Promise<Response>(resolve => {
    pending.push({ path: String(input), resolve });
  })) as typeof fetch;
  const loading = loadReferenceProvinceIndexes(provinceManifest, 'hebei', new AbortController().signal, fetcher);
  const requestedBeforeResponse = pending.length;
  for (const request of pending.toReversed()) {
    const city = cities.find(item => request.path.endsWith(item.indexPath))!;
    const at = cities.indexOf(city);
    request.resolve(new Response(JSON.stringify({
      ...index, citySlug: city.slug,
      records: [{ ...index.records[0], id: 'qref-a1-' + (at + 2), sourceRow: at + 2 }],
    })));
  }
  assert.equal(requestedBeforeResponse, cities.length, 'all city requests should start before any response');
  const indexes = await loading;
  assert.deepEqual(indexes.map(item => item.citySlug), cities.map(city => city.slug));
});

test('reference area selection keeps a keyword entered before choosing a province', () => {
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, {
    manifest, index: null, query: { q: '养老' },
  }));
  const selectionForm = html.match(/<form\b[^>]*aria-label="选择线索省份和可选城市"[^>]*>[\s\S]*?<\/form>/)?.[0];
  assert.ok(selectionForm);
  assert.ok(selectionForm.includes('action="' + sitePath('/quanguo/cankao/') + '"'));
  assert.match(selectionForm, /<input type="hidden" name="q" value="养老"\/>/);
  assert.match(html, /aria-label="检索养老机构来源线索"/);
  assert.doesNotMatch(html, /id="reference-source-notes"|<h2[^>]*>选择省份<\/h2>/);
  assert.match(selectionForm, /<option value=""[^>]*>全部地区<\/option>/);
});

test('province-only selection searches every city and opens each record in its city', () => {
  const tangshan: ReferenceIndex = {
    ...index, citySlug: 'tangshan', records: [
      { id: 'qref-a1-5', sourceRow: 5, name: '唐山养老院', region: '河北省唐山市路北区', address: '丙路3号', beds: 80, chunk: 'chunk-001.v1.json' },
    ],
  };
  const provinceManifest: ReferenceManifest = {
    ...manifest, rowCount: 4, provinces: [{ ...manifest.provinces[0], count: 4, cities: [
      ...manifest.provinces[0].cities, { slug: 'tangshan', name: '唐山市', count: 1, indexPath: 'hebei/tangshan/index.v1.json' },
    ] }],
  };
  const props = { manifest: provinceManifest, index: null, provinceIndexes: [index, tangshan], query: { province: 'hebei', q: '养老' } };
  const html = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, props));
  assert.match(html, /城市或原表地区分组（可选）/);
  assert.match(html, /匹配 <b>4<\/b> 条来源线索/);
  assert.match(html, /city=shijiazhuang/);
  assert.match(html, /city=tangshan/);
  assert.match(html, /from=%2Fquanguo%2Fcankao%2F%3Fprovince%3Dhebei/);
});

test('reference manifest whitelists index and chunk locations and rejects mixed snapshots', async () => {
  const previous = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const paths = {
      '/eldercare/data/qcc-institutions/manifest.v1.json': manifest,
      '/eldercare/data/qcc-institutions/hebei/shijiazhuang/index.v1.json': index,
      '/eldercare/data/qcc-institutions/hebei/shijiazhuang/chunk-001.v1.json': chunk,
    };
    const requested: string[] = [];
    const fetcher = jsonFetch(paths, requested);
    const loaded = await loadReferenceManifest(new AbortController().signal, fetcher);
    assert.equal(findReferenceCity(loaded, 'hebei', 'shijiazhuang')?.city.count, 3);
    assert.equal(findReferenceCity(loaded, '../private', 'shijiazhuang'), null);
    const selected = await loadReferenceIndex(loaded, 'hebei', 'shijiazhuang', new AbortController().signal, fetcher);
    assert.equal(findReferenceRecord(selected.records, 'qref-a1-3')?.address, null);
    const details = await loadReferenceChunk(loaded, selected, 'chunk-001.v1.json', new AbortController().signal, fetcher);
    assert.equal(details.records[0].beds, 0);
    assert.deepEqual(requested, Object.keys(paths));
    await assert.rejects(loadReferenceIndex(loaded, '../private', 'x', new AbortController().signal, fetcher), /地区/);
    await assert.rejects(loadReferenceChunk(loaded, selected, '../../private', new AbortController().signal, fetcher), /分块/);
    await assert.rejects(loadReferenceIndex(loaded, 'hebei', 'shijiazhuang', new AbortController().signal, jsonFetch({ [Object.keys(paths)[1]]: { ...index, snapshotId: 'wrong' } }, [])), /快照/);
    await assert.rejects(loadReferenceChunk(loaded, selected, 'chunk-001.v1.json', new AbortController().signal, jsonFetch({ [Object.keys(paths)[2]]: { ...chunk, citySlug: 'wrong' } }, [])), /地区/);
    await assert.rejects(loadReferenceChunk(loaded, selected, 'chunk-001.v1.json', new AbortController().signal, jsonFetch({ [Object.keys(paths)[2]]: { ...chunk, records: chunk.records.map((record, at) => at === 0 ? { ...record, beds: 1 } : record) } }, [])), /索引/);
    for (const creditCode of ['000000000000000000', '52110101MJ0189463X']) {
      await assert.rejects(loadReferenceChunk(loaded, selected, 'chunk-001.v1.json', new AbortController().signal, jsonFetch({ [Object.keys(paths)[2]]: { ...chunk, records: chunk.records.map((record, at) => at === 0 ? { ...record, creditCode } : record) } }, [])), /索引/);
    }
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH; else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previous;
  }
});

test('reference directory and detail state the source limits and missing fields', () => {
  const list = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, { manifest, index, query: { province: 'hebei', city: 'shijiazhuang', q: '甲' } }));
  assert.match(list, /来源线索/);
  assert.match(list, /匹配 <b>2<\/b> 条/);
  assert.match(list, /0 张/);
  assert.match(list, /资料时点未知/);
  assert.match(list, /原表地址字段（未核实）：甲路1号/);
  assert.match(list, /地址和位置数据未经核实，不能用于导航/);
  assert.match(list, /查看线索与来源/);
  assert.ok(list.indexOf('aria-label="选择线索省份和可选城市"') < list.indexOf('查看线索与来源'));
  assert.doesNotMatch(list, /工作表行号|原始 XLSX/);
  assert.doesNotMatch(list, /全部 11 个原列名|非联系字段原值|工作表行号/);
  assert.doesNotMatch(list, /详情保留原表全部字段|全部 11 个原表字段及原值/);
  assert.doesNotMatch(list, /先核对原表/);
  const missingAddressList = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, { manifest, index, query: { province: 'hebei', city: 'shijiazhuang', q: '乙' } }));
  assert.match(missingAddressList, /原表地址字段（未核实）：暂无可公开地址/);
  assert.match(missingAddressList, /资料空白、含联系方式或以机构名称占位/);
  const detail = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, { manifest, record: chunk.records[1], provinceName: '河北省', cityName: '石家庄市', from: referenceListHref({ province: 'hebei', city: 'shijiazhuang', q: '乙' }) }));
  const homepageReturnDetail = renderToStaticMarkup(React.createElement(InstitutionReferenceDetailContent, { manifest, record: chunk.records[1], provinceName: '河北省', cityName: '石家庄市', from: '/' }));
  assert.match(homepageReturnDetail, /href="\/">← 返回首页/);
  assert.match(detail, /aria-label="本页目录"/);
  for (const section of ['overview', 'fields', 'care', 'sources', 'checklist']) {
    assert.ok(detail.includes('id="' + section + '"'), section + ' must have a matching section');
    assert.ok(detail.includes('href="#' + section + '"'), section + ' must be reachable from the archive TOC');
  }
  const readingOrder = ['overview', 'fields', 'care', 'sources', 'checklist'];
  for (let at = 1; at < readingOrder.length; at++) {
    assert.ok(detail.indexOf('<section id="' + readingOrder[at - 1] + '"') < detail.indexOf('<section id="' + readingOrder[at] + '"'),
      readingOrder[at] + ' should follow ' + readingOrder[at - 1]);
  }
  assert.ok(detail.indexOf('<section id="overview"') < detail.indexOf('<section aria-label="床位与费用摘要"'));
  assert.ok(detail.indexOf('<section aria-label="床位与费用摘要"') < detail.indexOf('<section id="fields"'));
  assert.ok(detail.indexOf('<section id="care"') < detail.indexOf('核对这条机构线索'));
  assert.match(detail, /机构线索 · 资料时点未知/);
  assert.doesNotMatch(detail, /id="(?:official|registry)"|href="#(?:official|registry)"/);
  assert.doesNotMatch(detail, /机构已认证|提交资料|阅读本站文章/);
  assert.match(detail, /核对这条机构线索/);
  assert.doesNotMatch(detail, /在线预约暂未开放|预约探访/);
  assert.match(detail, /真实资料来源/);
  assert.match(detail, /原表地址字段（未核实）.*本来源未提供/);
  assert.doesNotMatch(detail, /id="reviews"|href="#reviews"|id="services"|href="#services"/);
  assert.match(detail, /来源表未涵盖此项/);
  assert.doesNotMatch(detail, /地图导航/);
  assert.match(detail, /统一社会信用代码.*原表代码未通过校验/);
  assert.match(detail, /href="[^"]*province=hebei[^"]*city=shijiazhuang[^"]*q=[^"]*"[^>]*>[^<]*返回线索目录/);
  assert.doesNotMatch(detail, /52110101MJ0189463E|可立即预约|当前空床 58/);
});

test('reference empty and invalid-location states offer a way back', () => {
  const empty = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, { manifest, index, query: { province: 'hebei', city: 'shijiazhuang', q: '没有的名称' } }));
  assert.match(empty, /没有找到线索/);
  assert.match(empty, /查看当前地区全部线索/);
  const invalid = renderToStaticMarkup(React.createElement(InstitutionReferenceDirectoryContent, { manifest, index: null, query: { province: 'bad', city: 'bad' } }));
  assert.match(invalid, /地区参数无效/);
  assert.match(invalid, /清除条件/);
});

test('real source snapshot loads through public manifest, index, and detail contracts', async () => {
  const prefix = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH ?? '';
  const root = join(process.cwd(), 'public', 'data', 'qcc-institutions');
  const fetcher = (async (input: RequestInfo | URL) => {
    const url = String(input);
    const start = prefix + '/data/qcc-institutions/';
    if (!url.startsWith(start)) return new Response('unexpected path', { status: 404 });
    try {
      return new Response(readFileSync(join(root, url.slice(start.length))), { status: 200 });
    } catch {
      return new Response('missing', { status: 404 });
    }
  }) as typeof fetch;
  const signal = new AbortController().signal;
  const actual = await loadReferenceManifest(signal, fetcher);
  assert.equal(actual.rowCount, actual.provinces.reduce((sum, province) => sum + province.count, 0));
  assert.equal(actual.provinces.length, 31);
  const sampled = [actual.provinces[0], actual.provinces[Math.floor(actual.provinces.length / 2)], actual.provinces.at(-1)!];
  for (const province of sampled) {
    const city = province.cities[Math.floor(province.cities.length / 2)];
    const selected = await loadReferenceIndex(actual, province.slug, city.slug, signal, fetcher);
    assert.equal(selected.records.length, city.count);
    const indexed = selected.records[Math.floor(selected.records.length / 2)];
    const detail = await loadReferenceChunk(actual, selected, indexed.chunk, signal, fetcher);
    assert.equal(detail.records.find(record => record.id === indexed.id)?.sourceRow, indexed.sourceRow);
  }
  let provinceRows = 0;
  let detailRows = 0;
  for (const province of actual.provinces) {
    const indexes = await loadReferenceProvinceIndexes(actual, province.slug, signal, fetcher);
    const result = searchReferenceProvinceRecords(actual, indexes, { province: province.slug });
    assert.equal(result.total, province.count, province.name);
    assert.ok(result.items.every(item => province.cities.some(city => city.slug === item.citySlug)), province.name);
    provinceRows += result.total;
    for (const cityIndex of indexes) {
      for (const filename of new Set(cityIndex.records.map(record => record.chunk))) {
        const details = await loadReferenceChunk(actual, cityIndex, filename, signal, fetcher);
        detailRows += details.records.length;
      }
    }
  }
  assert.equal(provinceRows, actual.rowCount);
  assert.equal(detailRows, actual.rowCount);
});
