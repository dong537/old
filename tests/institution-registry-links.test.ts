import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { loadReferenceIndex, loadReferenceManifest } from '../lib/institution-reference-search';
import { institutionRegistryCandidateHref, loadInstitutionRegistryCityLinks, loadInstitutionRegistryLinksManifest } from '../lib/institution-registry-links';
import { sitePath } from '../lib/site-path';
import type { ReferenceIndex, ReferenceManifest } from '../lib/institution-reference-types';
import type { InstitutionRegistryCityLinks, InstitutionRegistryLinksManifest, InstitutionRegistryTarget } from '../lib/institution-registry-types';

const p = 'p-aaaaaaaaaaaa';
const c = 'c-bbbbbbbbbbbb';
const refId = 'qi-aaaaaaaaaaaa-2';
const target: InstitutionRegistryTarget = {
  kind: 'nationalRegistry', id: 'qcc-n-cccccccccccccccccccc', provinceSlug: 'p-dddddddddddd',
  citySlug: 'c-eeeeeeeeeeee', province: '广东省', city: '广州', name: '不同名称的登记主体',
};
const referenceManifest: ReferenceManifest = {
  schemaVersion: 1, snapshotId: 'v1-reference', receivedAt: '2026-11-17', rowCount: 1,
  source: { title: '来源线索', sha256: 'a'.repeat(64), asOf: null },
  provinces: [{ slug: p, name: '广东省', count: 1, cities: [
    { slug: c, name: '广州市', count: 1, indexPath: `${p}/${c}/index.v1.json` },
  ] }],
};
const referenceIndex: ReferenceIndex = {
  schemaVersion: 1, snapshotId: 'v1-reference', provinceSlug: p, citySlug: c,
  records: [{ id: refId, sourceRow: 2, name: '甲养老院', region: '广东省广州市',
    address: null, beds: 0, chunk: 'chunk-001.v1.json' }],
};
const manifest: InstitutionRegistryLinksManifest = {
  schemaVersion: 1, snapshotId: 'v1-links', referenceSnapshotId: 'v1-reference',
  nationalSnapshotId: 'v1-national', guangdongSnapshotId: 'v1-guangdong',
  referenceRowCount: 1, eligibleReferenceCount: 1, uniqueCodeHitCount: 1,
  linkedReferenceCount: 1, crossProvinceHitCount: 0, ambiguousReferenceCount: 0, regionCount: 1,
};
const cityLinks: InstitutionRegistryCityLinks = {
  schemaVersion: 1, snapshotId: 'v1-links', referenceSnapshotId: 'v1-reference',
  provinceSlug: p, citySlug: c, links: [{ referenceId: refId, target }],
};
const manifestPath = '/data/qcc-institution-registry-links/manifest.v1.json';
const cityPath = `/data/qcc-institution-registry-links/${p}/${c}/links.v1.json`;

function jsonFetch(files: Record<string, unknown>, requested: string[]): typeof fetch {
  return (async (input: RequestInfo | URL) => {
    const url = String(input);
    requested.push(url);
    return url in files ? new Response(JSON.stringify(files[url]), { status: 200 }) : new Response('missing', { status: 404 });
  }) as typeof fetch;
}

test('registry candidate loader verifies link and national snapshots and keeps site base path', async () => {
  const previous = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const requested: string[] = [];
    const files = {
      ['/eldercare' + manifestPath]: manifest,
      '/eldercare/data/qcc-national/manifest.v1.json': { schemaVersion: 1, snapshotId: 'v1-national' },
      ['/eldercare' + cityPath]: cityLinks,
    };
    const fetcher = jsonFetch(files, requested);
    const loaded = await loadInstitutionRegistryLinksManifest(referenceManifest, new AbortController().signal, fetcher);
    const city = await loadInstitutionRegistryCityLinks(loaded, referenceManifest, referenceIndex, new AbortController().signal, fetcher);
    assert.deepEqual(requested, Object.keys(files));
    assert.deepEqual(city.links[0].target, target);
    assert.equal(institutionRegistryCandidateHref(target),
      '/eldercare/quanguo/zhuti/detail/?province=p-dddddddddddd&city=c-eeeeeeeeeeee&id=qcc-n-cccccccccccccccccccc');
    assert.equal(institutionRegistryCandidateHref({ kind: 'guangdongRegistry', id: 'gd-qcc-' + 'f'.repeat(20),
      provinceSlug: null, citySlug: null, province: '广东省', city: '广州', name: '另一个主体' }),
    '/eldercare/guangdong/zhuti/detail/?id=gd-qcc-ffffffffffffffffffff');
  } finally {
    if (previous === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
    else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previous;
  }
});

test('registry candidate loader rejects stale snapshots, wrong province, orphan IDs and unsafe routes', async () => {
  const signal = new AbortController().signal;
  const sourceFiles = {
    [sitePath('/data/qcc-national/manifest.v1.json')]: { schemaVersion: 1, snapshotId: 'v1-national' },
    [sitePath('/data/qcc/index.v1.json')]: { schemaVersion: 1, snapshotId: 'v1-guangdong' },
  };
  const loadManifest = (value: unknown) => loadInstitutionRegistryLinksManifest(referenceManifest, signal,
    jsonFetch({ ...sourceFiles, [sitePath(manifestPath)]: value }, []));
  await assert.rejects(loadManifest({ ...manifest, nationalSnapshotId: 'v1-stale' }), /快照/);
  await assert.rejects(loadManifest({ ...manifest, linkedReferenceCount: 0 }), /格式/);
  await assert.rejects(loadManifest({ ...manifest, extra: 'phone' }), /格式/);
  const loadCity = (value: unknown) => loadInstitutionRegistryCityLinks(manifest, referenceManifest, referenceIndex, signal,
    jsonFetch({ [sitePath(cityPath)]: value }, []));
  await assert.rejects(loadCity({ ...cityLinks, snapshotId: 'v1-stale' }), /快照/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: 'qi-aaaaaaaaaaaa-3', target }] }), /引用/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, target: { ...target, province: '重庆市' } }] }), /目标/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, target: { ...target, citySlug: '../escape' } }] }), /目标/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, target: { ...target, phone: '13800000000' } }] }), /目标/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, target }, { referenceId: refId, target }] }), /引用/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, redirectedFrom: refId, target }] }), /引用/);
  await assert.rejects(loadCity({ ...cityLinks, links: [{ referenceId: refId, redirectedFrom: '../invalid', target }] }), /引用/);
  await assert.rejects(loadCity({ ...cityLinks, links: [] , extra: true }), /格式/);
  await assert.rejects(loadInstitutionRegistryCityLinks(manifest, referenceManifest, referenceIndex, signal, jsonFetch({}, [])), /HTTP/);
});

test('registry links retain snapshot checks after row cleanup and accept explicit redirected IDs', async () => {
  const signal = new AbortController().signal;
  const sourceFiles = {
    [sitePath(manifestPath)]: { ...manifest, referenceRowCount: 2 },
    [sitePath('/data/qcc-national/manifest.v1.json')]: { schemaVersion: 1, snapshotId: 'v1-national' },
    [sitePath('/data/qcc/index.v1.json')]: { schemaVersion: 1, snapshotId: 'v1-guangdong' },
  };
  const loaded = await loadInstitutionRegistryLinksManifest(referenceManifest, signal, jsonFetch(sourceFiles, []));
  const redirected = { ...cityLinks, links: [{ referenceId: refId, redirectedFrom: 'qi-aaaaaaaaaaaa-3', target }] };
  assert.deepEqual(await loadInstitutionRegistryCityLinks(loaded, referenceManifest, referenceIndex, signal,
    jsonFetch({ [sitePath(cityPath)]: redirected }, [])), redirected);
  const pairedManifest = { ...loaded, linkedReferenceCount: 2 };
  for (const links of [
    [cityLinks.links[0], redirected.links[0]],
    [redirected.links[0], cityLinks.links[0]],
  ]) {
    const paired = { ...cityLinks, links };
    assert.deepEqual(await loadInstitutionRegistryCityLinks(pairedManifest, referenceManifest, referenceIndex, signal,
      jsonFetch({ [sitePath(cityPath)]: paired }, [])), paired);
  }
  await assert.rejects(loadInstitutionRegistryCityLinks(pairedManifest, referenceManifest, referenceIndex, signal,
    jsonFetch({ [sitePath(cityPath)]: { ...cityLinks, links: [cityLinks.links[0],
      { ...redirected.links[0], target: { ...target, id: 'qcc-n-' + 'f'.repeat(20) } }] } }, [])), /冲突/);
  await assert.rejects(loadInstitutionRegistryLinksManifest({ ...referenceManifest, rowCount: 3 }, signal,
    jsonFetch(sourceFiles, [])), /计数/);
});

test('real registry projection validates every surviving link after row cleanup', async () => {
  const prefix = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH ?? '';
  const publicRoot = join(process.cwd(), 'public');
  const fetcher = (async (input: RequestInfo | URL) => {
    const url = String(input);
    if (!url.startsWith(prefix + '/data/')) return new Response('unexpected path', { status: 404 });
    try {
      return new Response(readFileSync(join(publicRoot, url.slice(prefix.length + 1))), { status: 200 });
    } catch {
      return new Response('missing', { status: 404 });
    }
  }) as typeof fetch;
  const signal = new AbortController().signal;
  const reference = await loadReferenceManifest(signal, fetcher);
  const linksManifest = await loadInstitutionRegistryLinksManifest(reference, signal, fetcher);
  let regions = 0;
  let linked = 0;
  for (const province of reference.provinces) {
    for (const city of province.cities) {
      const index = await loadReferenceIndex(reference, province.slug, city.slug, signal, fetcher);
      const links = await loadInstitutionRegistryCityLinks(linksManifest, reference, index, signal, fetcher);
      regions++;
      linked += links.links.length;
      for (const item of links.links) assert.ok(institutionRegistryCandidateHref(item.target).startsWith(prefix + '/'));
    }
  }
  assert.equal(regions, linksManifest.regionCount);
  assert.ok(linked > 0 && linked <= linksManifest.linkedReferenceCount);
  assert.equal(linksManifest.uniqueCodeHitCount, linksManifest.linkedReferenceCount + linksManifest.crossProvinceHitCount);
});
