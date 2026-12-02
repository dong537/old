import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import type { McaCatalogCsvDetail } from '../lib/mca-catalog-types';
import { createSnapshotArticleDraft } from '../scripts/generate-mca-article-drafts';
import { planSnapshotPublication, prepareSnapshotArticle, writePreview } from '../scripts/prepare-mca-snapshot-articles';

const id = 'BA7E6A754BB0A66AE053E897A6C0B507';
const detail: McaCatalogCsvDetail = (() => {
  const value = mcaCatalogLoader.getCsvDetail(id);
  if (!value) throw new Error('缺少文章测试用的 CSV 机构详情');
  return value;
})();
const options = { byline: '本站资料整理', publishedAt: '2026-11-24', exportDate: '2026-11-23' };

function changed(fields: Partial<McaCatalogCsvDetail['fields']>): McaCatalogCsvDetail {
  return { ...detail, fields: { ...detail.fields, ...fields } };
}

test('source-only candidate removes editorial NEED without inventing current facts', () => {
  const source = changed({ total_beds: 0, nursing_beds: null, fee_month_min: 0, fee_month_max: null,
    intro: null, service_detail: null, service_team: null, status: 'stale' });
  const draft = createSnapshotArticleDraft(source.fields);
  const candidate = prepareSnapshotArticle(draft, source, options);
  const body = JSON.stringify(candidate);
  assert.equal(candidate.status, 'published');
  assert.equal(candidate.authorLabel, options.byline);
  assert.equal(candidate.publishedAt, options.publishedAt);
  assert.equal(candidate.updatedAt, options.publishedAt);
  assert.equal(candidate.evidenceAsOf, source.fields.updated_at.slice(0, 10));
  assert.doesNotMatch(body, /\[NEED:|资料待审|待审稿/);
  assert.match(body, /历史快照|采集快照/);
  assert.match(body, /不代表免费/);
  assert.match(body, /不代表机构停业/);
  assert.match(body, /当前在营/);
  assert.match(body, /本次快照未列示机构介绍或服务说明/);
  assert.doesNotMatch(body, /原页另有机构自述/);
  for (const section of candidate.sections) for (const paragraph of section.paragraphs) {
    assert.deepEqual(paragraph.sourceIds, ['mca-csv']);
  }
  assert.equal(draft.status, 'draft');
  assert.match(JSON.stringify(draft), /\[NEED:/);
});

test('publication preview requires real byline, valid date, and unchanged source-bound draft', () => {
  const draft = createSnapshotArticleDraft(detail.fields);
  assert.throws(() => prepareSnapshotArticle(draft, detail, { ...options, byline: ' ' }), /署名/);
  assert.throws(() => prepareSnapshotArticle(draft, detail, { ...options, publishedAt: '2026-02-30' }), /日期/);
  assert.throws(() => prepareSnapshotArticle(draft, detail, { ...options, publishedAt: '2020-01-01' }), /早于|日期/);
  assert.throws(() => prepareSnapshotArticle({ ...draft, title: '已编辑稿' }, detail, options), /不一致|已编辑/);
});

test('source-only candidate excludes unverified self-description and labels distinct price units', () => {
  const source = changed({
    intro: '机构自述提及医养结合资质和专门护理团队，未经本站核实不能在资料说明中直接引用。',
    service_detail: null,
    building_area: 1250,
    fee_bed_min: 0, fee_bed_max: 1300,
    cx_beds: 3, cx_fee_day_min: 200, cx_fee_day_max: null,
    rt_beds: 2, rt_fee_day_min: 100, rt_fee_day_max: 150,
    home_fee_time_min: 80, home_fee_time_max: null,
  });
  const draft = createSnapshotArticleDraft(source.fields);
  const candidate = prepareSnapshotArticle(draft, source, options);
  const body = JSON.stringify(candidate);
  assert.doesNotMatch(body, /医养结合资质和专门护理团队/);
  assert.match(body, /机构自述.*未独立核实/);
  assert.match(body, /1,250.*平方米/);
  assert.match(body, /床位费.*元\/月/);
  assert.match(body, /喘息服务.*元\/天/);
  assert.match(body, /日托服务.*元\/天/);
  assert.match(body, /上门服务.*元\/次/);
  assert.match(body, /原值为 0.*不代表免费/);
});

test('same-name candidates receive region or ID disambiguation while sparse rows stay counted', () => {
  const first = changed({ name: '百福养老院', area: '广东省/广州市', intro: null, service_detail: null,
    total_beds: null, fee_month_min: null, fee_month_max: null });
  const secondId = 'AD3777D91F431D21E053E897A6C077E1';
  const second: McaCatalogCsvDetail = { ...first, mcaId: secondId,
    fields: { ...first.fields, org_id: secondId, area: '湖南省/长沙市' } };
  const plan = planSnapshotPublication([
    createSnapshotArticleDraft(first.fields), createSnapshotArticleDraft(second.fields),
  ], new Map([[first.mcaId, first], [second.mcaId, second]]), options);
  assert.equal(plan.candidates.length, 2);
  assert.equal(plan.sparseCount, 2);
  assert.equal(plan.duplicateTitleCount, 1);
  assert.notEqual(plan.candidates[0].title, plan.candidates[1].title);
  assert.match(plan.candidates[0].title + plan.candidates[1].title, /广东省|湖南省/);
});

test('isolated preview writes outside content and preserves draft bytes', () => {
  const root = mkdtempSync(path.join(tmpdir(), 'mca-publication-preview-'));
  const outputRoot = path.join(root, 'output');
  const draft = createSnapshotArticleDraft(detail.fields);
  const original = JSON.stringify(draft, null, 2) + '\n';
  const draftFile = path.join(root, 'draft.json');
  const previewFile = path.join(outputRoot, 'preview.json');
  try {
    writeFileSync(draftFile, original);
    const candidate = prepareSnapshotArticle(draft, detail, options);
    writePreview([candidate], previewFile, outputRoot);
    assert.ok(existsSync(previewFile));
    assert.equal(readFileSync(draftFile, 'utf8'), original);
    assert.equal(JSON.parse(readFileSync(previewFile, 'utf8')).length, 1);
    assert.throws(() => writePreview([candidate], draftFile, outputRoot), /output|预览目录/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
