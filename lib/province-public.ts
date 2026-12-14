import snapshot from '../public/data/guangdong-source-records.v1.json';
import type { ProvinceCatalog } from './province-types';
import history from '../public/data/guangdong-official-history.v1.json';
import type { ProvinceOfficialHistoryCatalog } from './province-history-types';
import referenceManifest from '../public/data/qcc-institutions/manifest.v1.json';
import { isProvinceOfficialHistoryCatalog } from './province-history';

if (!isProvinceOfficialHistoryCatalog(history, {
  sourceSnapshotId: snapshot.snapshotId,
  referenceSnapshotId: referenceManifest.snapshotId,
})) throw new Error('广东官方历史资料与当前公开来源快照不一致。');

// Static public projection only; the private research archive never enters this module.
export const provinceCatalog = snapshot as ProvinceCatalog;
export const provinceOfficialHistory = history as ProvinceOfficialHistoryCatalog;
