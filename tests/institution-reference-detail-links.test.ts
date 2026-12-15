import assert from 'node:assert/strict';
import test from 'node:test';
import { loadReferenceDetailGroup } from '../lib/institution-reference-detail';
import { searchReferenceNationalRecords, searchReferenceRecords } from '../lib/institution-reference-search';
import type { InstitutionRegistryCityLinks, InstitutionRegistryLinksManifest } from '../lib/institution-registry-types';
import type { ReferenceChunk, ReferenceIndex, ReferenceManifest, ReferenceNationalSearchIndex } from '../lib/institution-reference-types';
import { REFERENCE_SOURCE_FIELD_NAMES } from '../lib/institution-reference-types';
import { sitePath } from '../lib/site-path';

const provinceSlug = 'p-aaaaaaaaaaaa';
const citySlug = 'c-bbbbbbbbbbbb';
const snapshotId = 'v1-test';

const manifest: ReferenceManifest = {
  schemaVersion: 1,
  snapshotId,
  receivedAt: '2026-12-15',
  rowCount: 3,
  source: { title: 'Fixture', sha256: 'a'.repeat(64), asOf: null },
  provinces: [{
    slug: provinceSlug,
    name: 'Example Province',
    count: 3,
    cities: [{ slug: citySlug, name: 'Example City', count: 3, indexPath: `${provinceSlug}/${citySlug}/index.v1.json` }],
  }],
};

const index: ReferenceIndex = {
  schemaVersion: 1,
  snapshotId,
  provinceSlug,
  citySlug,
  records: [
    { id: 'qi-aaaaaaaaaaaa-2', sourceRow: 2, name: 'Alpha Care', region: 'Example Province Example City Zone A', address: null, beds: 0, chunk: 'chunk-001.v1.json' },
    { id: 'qi-aaaaaaaaaaaa-3', sourceRow: 3, name: 'Alpha  Care', region: 'Example Province Example City Zone A', address: 'Road 3', beds: 50, chunk: 'chunk-001.v1.json' },
    { id: 'qi-aaaaaaaaaaaa-4', sourceRow: 4, name: 'Alpha Care', region: 'Example Province Example City Zone B', address: 'Road 4', beds: 80, chunk: 'chunk-001.v1.json' },
  ],
};

function jsonFetch(files: Record<string, unknown>, requested: string[] = []): typeof fetch {
  return (async (input: RequestInfo | URL) => {
    const url = String(input);
    requested.push(url);
    return url in files
      ? new Response(JSON.stringify(files[url]), { status: 200 })
      : new Response('missing', { status: 404 });
  }) as typeof fetch;
}

test('directory detail IDs use the complete record and preserve distinct regions', () => {
  const result = searchReferenceRecords(index, { province: provinceSlug, city: citySlug, q: 'Alpha Care' });
  assert.equal(result.total, 3);
  assert.deepEqual(result.items.map(item => item.detailId), ['qi-aaaaaaaaaaaa-3', 'qi-aaaaaaaaaaaa-3', 'qi-aaaaaaaaaaaa-4']);
  assert.deepEqual(result.items.map(item => item.id), ['qi-aaaaaaaaaaaa-2', 'qi-aaaaaaaaaaaa-3', 'qi-aaaaaaaaaaaa-4']);

  const national: ReferenceNationalSearchIndex = {
    schemaVersion: 1,
    snapshotId,
    records: index.records.map(record => ({ ...record, provinceSlug, citySlug })),
  };
  assert.deepEqual(searchReferenceNationalRecords(national, { q: 'Road 3' }).items.map(item => item.detailId), ['qi-aaaaaaaaaaaa-3']);
});

test('deleted IDs resolve only through redirectedFrom evidence for the current city', async () => {
  const aliasId = 'qi-aaaaaaaaaaaa-1';
  const canonicalId = 'qi-aaaaaaaaaaaa-3';
  const sourceFields = Object.fromEntries(REFERENCE_SOURCE_FIELD_NAMES.map(field => [field, null]));
  const chunk: ReferenceChunk = {
    schemaVersion: 1,
    snapshotId,
    provinceSlug,
    citySlug,
    records: index.records.map(({ chunk: _chunk, ...record }) => ({
      ...record,
      creditCode: null,
      codeStatus: 'missing' as const,
      sourceFields,
    })),
  };
  const linkManifest: InstitutionRegistryLinksManifest = {
    schemaVersion: 1,
    snapshotId: 'v1-links',
    referenceSnapshotId: snapshotId,
    nationalSnapshotId: 'v1-national',
    guangdongSnapshotId: 'v1-guangdong',
    referenceRowCount: 3,
    eligibleReferenceCount: 1,
    uniqueCodeHitCount: 1,
    linkedReferenceCount: 1,
    crossProvinceHitCount: 0,
    ambiguousReferenceCount: 0,
    regionCount: 1,
  };
  const cityLinks: InstitutionRegistryCityLinks = {
    schemaVersion: 1,
    snapshotId: linkManifest.snapshotId,
    referenceSnapshotId: snapshotId,
    provinceSlug,
    citySlug,
    links: [{
      referenceId: canonicalId,
      redirectedFrom: aliasId,
      target: {
        kind: 'nationalRegistry',
        id: 'qcc-n-' + 'c'.repeat(20),
        provinceSlug: 'p-cccccccccccc',
        citySlug: 'c-dddddddddddd',
        province: 'Example Province',
        city: 'Registry City',
        name: 'Registry Subject',
      },
    }],
  };
  const files = {
    [sitePath(`/data/qcc-institutions/${provinceSlug}/${citySlug}/chunk-001.v1.json`)]: chunk,
    [sitePath('/data/qcc-institution-registry-links/manifest.v1.json')]: linkManifest,
    [sitePath('/data/qcc-national/manifest.v1.json')]: { schemaVersion: 1, snapshotId: 'v1-national' },
    [sitePath(`/data/qcc-institution-registry-links/${provinceSlug}/${citySlug}/links.v1.json`)]: cityLinks,
  };
  const signal = new AbortController().signal;
  const fetcher = jsonFetch(files);

  const group = await loadReferenceDetailGroup(manifest, index, aliasId, signal, fetcher);
  assert.ok(group);
  assert.equal(group.primary.id, canonicalId);
  assert.deepEqual(group.sourceRows, [2, 3]);
  assert.equal(await loadReferenceDetailGroup(manifest, index, 'qi-aaaaaaaaaaaa-9', signal, fetcher), null);
});
