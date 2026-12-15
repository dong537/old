import { loadInstitutionRegistryCityLinks, loadInstitutionRegistryLinksManifest } from './institution-registry-links';
import { findReferenceRecord, loadReferenceChunk, loadReferenceRecordGroup } from './institution-reference-search';
import type { ReferenceIndex, ReferenceManifest, ReferenceRecordGroup } from './institution-reference-types';

/** Resolve retained source IDs first, then only explicit redirects from the current city. */
export async function loadReferenceDetailGroup(
  manifest: ReferenceManifest, index: ReferenceIndex, id: string,
  signal: AbortSignal, fetcher: typeof fetch = fetch,
): Promise<ReferenceRecordGroup | null> {
  if (findReferenceRecord(index.records, id)) return loadReferenceRecordGroup(manifest, index, id, signal, fetcher);
  const chunkNames = [...new Set(index.records.map(record => record.chunk))];
  const chunks = await Promise.all(chunkNames.map(filename =>
    loadReferenceChunk(manifest, index, filename, signal, fetcher)));
  const record = chunks.flatMap(chunk => chunk.records)
    .find(item => item.mergedFrom?.some(alias => alias.id === id));
  if (record) return loadReferenceRecordGroup(manifest, index, record.id, signal, fetcher);

  const linksManifest = await loadInstitutionRegistryLinksManifest(manifest, signal, fetcher);
  const links = await loadInstitutionRegistryCityLinks(linksManifest, manifest, index, signal, fetcher);
  const canonical = links.links.find(link => link.redirectedFrom === id)?.referenceId;
  if (canonical) {
    const redirected = await loadReferenceRecordGroup(manifest, index, canonical, signal, fetcher);
    if (redirected) return redirected;
  }
  return null;
}
