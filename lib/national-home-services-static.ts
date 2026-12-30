import { readFileSync } from 'node:fs';
import path from 'node:path';
import { mcaCatalogLoader } from './mca-catalog-static';
import { projectHomeService, type NationalHomeServiceCatalog } from './national-home-services';
import { summarizeHomeServiceDirectory, type HomeServiceDirectorySummary } from './national-home-services-directory';

let cache: NationalHomeServiceCatalog | undefined;
let summary: HomeServiceDirectorySummary | undefined;

/** 构建期读取锁定 CSV 的已校验投影；文件缺失或来源不一致时直接阻止构建。 */
export function getNationalHomeServices(): NationalHomeServiceCatalog {
  if (cache) return cache;
  const manifest = mcaCatalogLoader.getManifest();
  // Keep development preview from reading tens of thousands of public detail files on each cold reload.
  // The optional local cache is generated with the same projection and never substitutes another snapshot.
  if (process.env.NODE_ENV === 'development') {
    try {
      const saved = JSON.parse(readFileSync(path.join(process.cwd(), '.next', 'cache', 'national-home-services-preview.json'), 'utf8')) as NationalHomeServiceCatalog;
      if (saved.snapshotId === manifest.snapshotId && saved.exportDate === manifest.csvExportDate
        && Array.isArray(saved.provinces) && Array.isArray(saved.records) && saved.records.length > 0) {
        cache = saved;
        return cache;
      }
    } catch { /* cold or invalid cache: use the original validated projection */ }
  }
  const records = mcaCatalogLoader.getIndex().records.flatMap(index => {
    if (index.sourceKind !== 'csv') return [];
    const detail = mcaCatalogLoader.getCsvDetail(index.mcaId);
    if (!detail) throw new Error('上门服务来源详情缺失：' + index.mcaId);
    const projected = projectHomeService(index, detail.fields);
    return projected ? [projected] : [];
  }).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN') || a.id.localeCompare(b.id));
  cache = {
    snapshotId: manifest.snapshotId, exportDate: manifest.csvExportDate,
    provinces: [...new Set(records.map(record => record.province))].sort((a, b) => a.localeCompare(b, 'zh-CN')),
    records,
  };
  return cache;
}

export function getHomeServiceDirectorySummary(): HomeServiceDirectorySummary {
  return summary ??= summarizeHomeServiceDirectory(getNationalHomeServices());
}
