import { createHash } from 'node:crypto';
import type { McaCatalogCsvDetail, McaCatalogCsvFields } from '../lib/mca-catalog-types';

interface ReviewedProseLock {
  mcaId: string;
  field: keyof McaCatalogCsvFields;
  textSha256: string;
  allowedOrdinaryPhrase: '登记机关' | '实缴资本';
}

/** 本批逐字段审阅；正文变化后必须重新核对，不扩展为整字段或整文件豁免。 */
const reviewedProseLocks: readonly ReviewedProseLock[] = [
  { mcaId: '1202434023692701696xk_', field: 'intro',
    textSha256: '393826c7f2faff8efb7013f6b9333411da46f7b9f4a846bc33ce18177ab96b23', allowedOrdinaryPhrase: '实缴资本' },
  { mcaId: '1256207956774318080', field: 'intro',
    textSha256: '6783c801489c209e454c21e625e32e9025163560e0f3b61b511b6a9455951950', allowedOrdinaryPhrase: '实缴资本' },
  { mcaId: '3c4676917bba48ceb7b31072d69a1fde', field: 'intro',
    textSha256: 'b83a725f3bd82474a52453b959e73b66ae52cf7ca6595d890b720134591eb1b1', allowedOrdinaryPhrase: '实缴资本' },
  { mcaId: 'fa1baf2eb663415ead2a03e1702c282a', field: 'intro',
    textSha256: '9f19e1ed03e22e71ae804eba27b36b59216a3b22a485e3eac512d14975780f63', allowedOrdinaryPhrase: '实缴资本' },
  { mcaId: '1221754927413669888', field: 'service_detail',
    textSha256: 'f6a6fea41b68f8b9e5b28e8249ad56f0d93c33e90d0e61c24115f27e619b2bc5', allowedOrdinaryPhrase: '登记机关' },
  { mcaId: '1221754927413669888', field: 'service_radius_explain',
    textSha256: 'f6a6fea41b68f8b9e5b28e8249ad56f0d93c33e90d0e61c24115f27e619b2bc5', allowedOrdinaryPhrase: '登记机关' },
  { mcaId: '39245B44DEF441A7ADCF16AAC350D572', field: 'service_detail',
    textSha256: '991a2737e1f85c80c9bd49191f036cf4c9f2bdb4d9ab0fdf95200273d34ca760', allowedOrdinaryPhrase: '登记机关' },
  { mcaId: '52c24c99214646ff8a65f734ab099031', field: 'service_radius',
    textSha256: '0b6e2ebce53908dffe22449f3ed712963c785db9b83ad6b8014cab47b8f1b399', allowedOrdinaryPhrase: '登记机关' },
  { mcaId: 'ba22bfa791ae4bd4beb1244fde7c74b4', field: 'service_radius',
    textSha256: '65376faa77499c545e047d074eb22bce93d1766f8e66ac5e13075bf2701286a0', allowedOrdinaryPhrase: '登记机关' },
];

interface ReviewedProse {
  field: keyof McaCatalogCsvFields;
  text: string;
  allowedOrdinaryPhrase: ReviewedProseLock['allowedOrdinaryPhrase'];
}

/** 调用方必须先完成整批 typed/source/ID 校验；这里继续绑定字段正文的精确哈希。 */
export function reviewedMcaCatalogProse(detail: McaCatalogCsvDetail): ReviewedProse[] {
  if (detail.schemaVersion !== 1 || detail.sourceKind !== 'csv' || detail.fields.org_id !== detail.mcaId) return [];
  const result: ReviewedProse[] = [];
  // 沿用既有介绍正文中的普通词边界，其余工商标记仍会被扫描。
  if (detail.fields.intro?.includes('登记机关')) {
    result.push({ field: 'intro', text: detail.fields.intro, allowedOrdinaryPhrase: '登记机关' });
  }
  for (const lock of reviewedProseLocks) {
    if (lock.mcaId !== detail.mcaId) continue;
    const text = detail.fields[lock.field];
    if (typeof text !== 'string' || !text.includes(lock.allowedOrdinaryPhrase) ||
      createHash('sha256').update(text, 'utf8').digest('hex') !== lock.textSha256) continue;
    result.push({ field: lock.field, text, allowedOrdinaryPhrase: lock.allowedOrdinaryPhrase });
  }
  return result;
}

/** JSON 仅移除被允许的普通词，保留同一字段里的所有其他标记供后续扫描。 */
export function catalogPrivateMarkerScanText(detail: McaCatalogCsvDetail): string {
  const fields = { ...detail.fields };
  for (const prose of reviewedMcaCatalogProse(detail)) {
    const value = fields[prose.field];
    if (typeof value === 'string') Object.assign(fields, { [prose.field]: value.replaceAll(prose.allowedOrdinaryPhrase, '') });
  }
  return JSON.stringify({ ...detail, fields });
}
