import type { ReferenceDetailRecord, ReferenceIndex, ReferenceManifest } from './institution-reference-types';
import type { InstitutionRegistryTarget } from './institution-registry-types';
import { loadInstitutionRegistryCityLinks, loadInstitutionRegistryLinksManifest } from './institution-registry-links';
import { findNationalRecord, loadNationalChunk, loadNationalCityIndex, loadNationalManifest } from './qcc-national-search';
import { findQccRecord, loadQccChunk, loadQccIndex } from './qcc-search';
import type { QccDetailRecord } from './qcc-types';

export interface ReferenceRegistrySnapshot {
  target: InstitutionRegistryTarget;
  record: QccDetailRecord;
  snapshotId: string;
  exportedAt: string;
  sourceFile?: { id: string; filename: string };
  referenceIds: string[];
  sourceRows: number[];
}

/** Read explicit snapshot links only. A matching code never merges source subjects. */
export async function loadReferenceRegistrySnapshots(
  manifest: ReferenceManifest, index: ReferenceIndex, records: readonly ReferenceDetailRecord[],
  signal: AbortSignal, fetcher: typeof fetch = fetch,
  onTargetError?: (target: InstitutionRegistryTarget, error: Error) => void,
): Promise<ReferenceRegistrySnapshot[]> {
  // Snapshot verification and target loading share requests during this read only.
  const responses = new Map<string, Promise<Response>>();
  const snapshotFetcher: typeof fetch = (input, init) => {
    const path = String(input);
    let response = responses.get(path);
    if (!response) {
      response = fetcher(input, init);
      responses.set(path, response);
    }
    return response.then(value => value.clone());
  };
  const linksManifest = await loadInstitutionRegistryLinksManifest(manifest, signal, snapshotFetcher);
  const cityLinks = await loadInstitutionRegistryCityLinks(linksManifest, manifest, index, signal, snapshotFetcher);
  const recordsById = new Map(records.map(record => [record.id, record]));
  type ReferenceEvidence = { id: string; sourceRow: number; creditCode: string | null; codeRetained: boolean };
  const recordsByAlias = new Map<string, ReferenceEvidence>();
  for (const record of records) {
    for (const observation of record.mergedFrom ?? []) {
      recordsByAlias.set(observation.id, {
        id: observation.id, sourceRow: observation.sourceRow,
        creditCode: observation.creditCode ?? null,
        codeRetained: Object.hasOwn(observation, 'creditCode'),
      });
    }
  }
  const findReference = (id: string): ReferenceEvidence | undefined => {
    const record = recordsById.get(id);
    return record ? {
      id: record.id, sourceRow: record.sourceRow,
      creditCode: record.codeStatus === 'valid' ? record.creditCode : null, codeRetained: true,
    } : recordsByAlias.get(id);
  };
  const links = cityLinks.links.filter(link => findReference(link.referenceId) !== undefined ||
    (link.redirectedFrom !== undefined && findReference(link.redirectedFrom) !== undefined));
  if (links.length === 0) return [];

  const uniqueTargets = new Map(links.map(link => [link.target.kind + ':' + link.target.id, link.target]));

  const targets = [...uniqueTargets.values()];
  const results = await Promise.allSettled(targets.map(async target => {
    let record: QccDetailRecord;
    let snapshotId: string;
    let exportedAt: string;
    let sourceFile: ReferenceRegistrySnapshot['sourceFile'];

    if (target.kind === 'nationalRegistry') {
      const targetManifest = await loadNationalManifest(signal, snapshotFetcher);
      if (targetManifest.snapshotId !== linksManifest.nationalSnapshotId) throw new Error('关联工商登记快照版本不一致。');
      const targetIndex = await loadNationalCityIndex(targetManifest, target.provinceSlug!, target.citySlug!, signal, snapshotFetcher);
      const indexed = findNationalRecord(targetIndex.records, target.id);
      if (!indexed) throw new Error('关联工商登记记录不在城市索引中。');
      const chunk = await loadNationalChunk(targetManifest, targetIndex, indexed.chunk, signal, snapshotFetcher);
      const found = chunk.records.find(item => item.id === target.id);
      if (!found || found.name !== target.name || found.city !== target.city) {
        throw new Error('关联工商登记记录与关联目标不一致。');
      }
      record = found;
      snapshotId = targetManifest.snapshotId;
      exportedAt = targetManifest.exportedAt;
      const file = targetManifest.sourceFiles.find(item => item.id === found.sourceId);
      if (!file) throw new Error('关联工商登记来源文件不在快照清单中。');
      sourceFile = { id: file.id, filename: file.filename };
    } else {
      const targetIndex = await loadQccIndex(signal, snapshotFetcher);
      if (targetIndex.snapshotId !== linksManifest.guangdongSnapshotId) throw new Error('广东工商登记快照版本不一致。');
      const indexed = findQccRecord(targetIndex.records, target.id);
      if (!indexed) throw new Error('关联广东工商登记记录不在城市索引中。');
      const chunk = await loadQccChunk(indexed.chunk, targetIndex.snapshotId, signal, snapshotFetcher);
      const found = chunk.records.find(item => item.id === target.id);
      if (!found || found.name !== target.name || found.city !== target.city) {
        throw new Error('关联广东工商登记记录与关联目标不一致。');
      }
      record = found;
      snapshotId = targetIndex.snapshotId;
      exportedAt = targetIndex.exportedAt;
    }

    const targetLinks = links.filter(link => link.target.kind === target.kind && link.target.id === target.id);
    const associated = [...new Map(targetLinks.flatMap(link =>
      [link.referenceId, ...(link.redirectedFrom ? [link.redirectedFrom] : [])].flatMap(id => {
        const reference = findReference(id);
        return reference ? [[reference.id, reference] as const] : [];
      }),
    )).values()];
    const retainedCodes = associated.filter(reference => reference.codeRetained);
    if (typeof record.creditCode !== 'string' || record.creditCode.length === 0 || retainedCodes.length === 0 ||
      retainedCodes.some(reference => reference.creditCode !== record.creditCode)) {
      throw new Error('关联工商登记信用代码与来源线索不一致。');
    }
    return {
      target, record, snapshotId, exportedAt, sourceFile,
      referenceIds: associated.map(reference => reference.id),
      sourceRows: associated.map(reference => reference.sourceRow),
    };
  }));
  if (signal.aborted) throw signal.reason ?? new DOMException('请求已取消。', 'AbortError');
  const items: ReferenceRegistrySnapshot[] = [];
  const errors: Error[] = [];
  results.forEach((result, at) => {
    if (result.status === 'fulfilled') {
      items.push(result.value);
    } else {
      const error = result.reason instanceof Error ? result.reason : new Error(String(result.reason));
      errors.push(error);
      onTargetError?.(targets[at], error);
    }
  });
  if (errors.length > 0 && (items.length === 0 || !onTargetError)) throw errors[0];
  return items;
}
