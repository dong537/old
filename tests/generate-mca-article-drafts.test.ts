import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { MCA_CSV_COLUMNS, type McaCatalogCsvDetail } from '../lib/mca-catalog-types';
import { createSnapshotArticleDraft, persistDrafts, planArticleDrafts } from '../scripts/generate-mca-article-drafts';

const id = 'BA7E6A754BB0A66AE053E897A6C0B507';
const original = mcaCatalogLoader.getCsvDetail(id)!;
assert.ok(original);

function detail(changes: Partial<McaCatalogCsvDetail['fields']> = {}): McaCatalogCsvDetail {
  return { ...original, fields: { ...original.fields, ...changes } };
}

function csv(detailValue: McaCatalogCsvDetail, rowId = id): Buffer {
  const values: Record<string, string> = {
    org_id: rowId,
    name: detailValue.fields.name,
    updated_at: detailValue.fields.updated_at,
    status: detailValue.fields.status,
  };
  const quote = (value: string) => '"' + value.replaceAll('"', '""') + '"';
  return Buffer.from(MCA_CSV_COLUMNS.join(',') + '\n' + MCA_CSV_COLUMNS.map(key => quote(values[key] ?? '')).join(',') + '\n');
}

function manifest(bytes: Buffer) {
  return { sourceCsvSha256: createHash('sha256').update(bytes).digest('hex'), csvRowCount: 1 };
}

test('rich draft cites the dated snapshot without leaking contacts or claiming live status', () => {
  const article = createSnapshotArticleDraft(detail({
    contact: 'PRIVATE CONTACT CANARY', phone: '13800000000', address: 'PRIVATE ADDRESS 13800000000',
    services: ['机构养老', 'PRIVATE SERVICE 13800000000'], point: 'PRIVATE COORDINATE CANARY',
    risk_level: 'PRIVATE RISK CANARY', intro: 'PRIVATE INTRO CANARY',
    total_beds: 55, nursing_beds: 55, fee_month_min: 8000, fee_month_max: 15000,
  }).fields);
  const text = JSON.stringify(article);
  assert.equal(article.status, 'draft');
  assert.equal(article.institutionId, id);
  assert.equal(article.authorLabel, '');
  assert.equal(article.publishedAt, '');
  assert.equal(article.updatedAt, '');
  assert.equal(article.evidenceAsOf, original.fields.updated_at.slice(0, 10));
  assert.match(text, /55/);
  assert.match(text, /8,000/);
  assert.match(text, /15,000/);
  assert.match(text, /时区未注明|时区未提供/);
  assert.match(text, /当前在营|实时空床/);
  assert.doesNotMatch(text, /PRIVATE|13800000000/);
  assert.match(article.sources[0].url, /yanglao\.mca\.gov\.cn.*axbe0001=BA7E/);
});

test('sparse, zero and stale rows preserve unknown, source zero and collection state', () => {
  const article = createSnapshotArticleDraft(detail({
    address: null, total_beds: 0, nursing_beds: null,
    fee_month_min: 0, fee_month_max: null, services: null,
    intro: null, service_detail: null, status: 'stale',
  }).fields);
  const text = JSON.stringify(article);
  assert.match(text, /0/);
  assert.match(text, /不代表免费/);
  assert.match(text, /stale/);
  assert.match(text, /不代表机构停业/);
  assert.match(text, /\[NEED:/);
  assert.doesNotMatch(text, /月费区间.*0.*0/);
});

test('planning rejects wrong source hash or a CSV ID without a matching public detail', () => {
  const bytes = csv(original);
  const details = new Map([[id, original]]);
  assert.throws(() => planArticleDrafts(bytes, { ...manifest(bytes), sourceCsvSha256: '0'.repeat(64) }, details, new Set()), /SHA-256/);
  const wrongId = csv(original, 'UNKNOWN123');
  assert.throws(() => planArticleDrafts(wrongId, manifest(wrongId), details, new Set()), /ID|详情/);
  assert.equal(planArticleDrafts(bytes, manifest(bytes), details, new Set([id])).drafts.length, 0);
});

test('draft persistence is idempotent and never overwrites an edited file', () => {
  const root = mkdtempSync(path.join(tmpdir(), 'mca-article-drafts-'));
  const article = createSnapshotArticleDraft(original.fields);
  try {
    assert.deepEqual(persistDrafts([article], root), { written: 1, unchanged: 0 });
    assert.deepEqual(persistDrafts([article], root), { written: 0, unchanged: 1 });
    const file = path.join(root, 'mca-csv-' + id + '.json');
    assert.equal(JSON.parse(readFileSync(file, 'utf8')).institutionId, id);
    writeFileSync(file, '{"edited":true}\n');
    assert.throws(() => persistDrafts([article], root), /覆盖|冲突/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
