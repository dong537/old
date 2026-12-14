import { readFile, realpath } from 'node:fs/promises';
import path from 'node:path';
import { loadOfficialChunk, loadOfficialIndex, loadOfficialManifest } from './national-official-search';
import type { NationalOfficialDetailRecord, NationalOfficialManifest } from './national-official-types';
import { logicalPathname } from './site-path';

export interface StaticOfficialRecord {
  record: NationalOfficialDetailRecord;
  provinceSlug: string;
  citySlug: string;
  cityName: string;
}

export interface StaticOfficialCatalog {
  manifest: NationalOfficialManifest;
  records: ReadonlyMap<string, StaticOfficialRecord>;
}

/** 构建期只读取公开投影，复用浏览器端的快照、地区和逐行身份校验。 */
export async function loadNationalOfficialCatalog(
  publicRoot = path.join(process.cwd(), 'public', 'data', 'national-official'),
): Promise<StaticOfficialCatalog> {
  const resolvedRoot = await realpath(publicRoot);
  const fetcher: typeof fetch = async input => {
    if (typeof input !== 'string') throw new Error('官方静态资料只接受本地公开路径。');
    const route = logicalPathname(input);
    const match = /^\/data\/national-official\/(manifest\.v1\.json|[a-z0-9]+(?:-[a-z0-9]+)*\/[a-z0-9]+(?:-[a-z0-9]+)*\/(?:index|chunk-\d{3,})\.v1\.json)$/.exec(route);
    if (!match) throw new Error('官方静态资料路径无效。');
    const filename = await realpath(path.join(resolvedRoot, match[1]));
    if (!filename.startsWith(resolvedRoot + path.sep)) throw new Error('官方静态资料路径超出公开目录。');
    return new Response(await readFile(filename, 'utf8'), { headers: { 'Content-Type': 'application/json' } });
  };
  const signal = new AbortController().signal;
  const manifest = await loadOfficialManifest(signal, fetcher);
  const records = new Map<string, StaticOfficialRecord>();
  await Promise.all(manifest.provinces.flatMap(province => province.cities.map(async city => {
    const index = await loadOfficialIndex(manifest, province.slug, city.slug, signal, fetcher);
    const chunks = await Promise.all([...new Set(index.records.map(record => record.chunk))].map(filename =>
      loadOfficialChunk(manifest, index, filename, signal, fetcher)));
    for (const chunk of chunks) {
      for (const record of chunk.records) {
        if (records.has(record.id)) throw new Error('官方静态资料包含重复记录标识：' + record.id);
        records.set(record.id, { record, provinceSlug: province.slug, citySlug: city.slug, cityName: city.name });
      }
    }
  })));
  if (records.size !== manifest.rowCount) throw new Error('官方静态资料记录数与清单不一致。');
  return { manifest, records };
}

let catalog: Promise<StaticOfficialCatalog> | undefined;

export function getNationalOfficialCatalog(): Promise<StaticOfficialCatalog> {
  catalog ??= loadNationalOfficialCatalog();
  return catalog;
}
