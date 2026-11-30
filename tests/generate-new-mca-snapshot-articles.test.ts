import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import type { McaCatalogCsvDetail, McaCatalogCsvFields } from '../lib/mca-catalog-types';
import {
  buildNewSnapshotArticle, planNewSnapshotArticles, persistNewSnapshotArticles,
  readExistingArticleIds,
} from '../scripts/generate-new-mca-snapshot-articles';

const id = 'TESTNEW001';
const observedAt = '2026-11-24T09:30:00';

function detail(overrides: Partial<McaCatalogCsvFields> = {}): McaCatalogCsvDetail {
  const fields = {
    org_id: id,
    name: '测试养老院',
    area: '广东省广州市',
    org_type: '养老机构',
    address: '广州市测试路 1 号',
    total_beds: 80,
    nursing_beds: 30,
    fee_month_min: 1200,
    fee_month_max: 1800,
    services: ['机构服务'],
    intro: null,
    service_detail: null,
    status: 'ok',
    updated_at: observedAt,
    contact: '联系人 A',
    phone: '13800138000',
    ...overrides,
  } as McaCatalogCsvFields;
  return { schemaVersion: 1, snapshotId: 'catalog-123456789012345678901234',
    mcaId: fields.org_id, sourceKind: 'csv', fields };
}

test('new institution gets a dated, source-cited snapshot explanation', () => {
  const article = buildNewSnapshotArticle(detail(), observedAt, '2026-11-25');
  assert.equal(article.institutionId, id);
  assert.equal(article.slug, 'csv-snapshot-review');
  assert.equal(article.status, 'published');
  assert.equal(article.authorLabel, '本站资料整理');
  assert.equal(article.evidenceAsOf, '2026-11-24');
  assert.equal(article.publishedAt, '2026-11-25');
  assert.match(article.title, /历史快照资料说明/);
  assert.equal(article.sources.length, 1);
  assert.match(article.sources[0].url, /^https:\/\/yanglao\.mca\.gov\.cn\/\?#/);
  assert.ok(article.sections.flatMap(section => section.paragraphs)
    .every(paragraph => paragraph.sourceIds.length === 1 && paragraph.sourceIds[0] === 'mca-csv'));
  const prose = article.sections.flatMap(section => section.paragraphs.map(paragraph => paragraph.text)).join('\n');
  assert.match(prose, /80 张/);
  assert.match(prose, /1,200 元至 1,800 元/);
  assert.match(prose, /不是实时空床/);
  assert.doesNotMatch(prose, /13800138000|联系人 A|实地探访|专家审核/);
});

test('missing fields stay unknown and zero values are not interpreted as free', () => {
  const sparse = buildNewSnapshotArticle(detail({ total_beds: null, nursing_beds: null,
    fee_month_min: null, fee_month_max: null, services: null, address: null }), observedAt, '2026-11-25');
  const sparseText = sparse.sections.flatMap(section => section.paragraphs.map(paragraph => paragraph.text)).join('\n');
  assert.match(sparseText, /未列示总床位/);
  assert.match(sparseText, /未列示月费区间/);
  assert.doesNotMatch(sparseText, /总床位 0 张/);
  assert.equal(sparse.status, 'draft');
  assert.equal(sparse.publishedAt, '');

  const zero = buildNewSnapshotArticle(detail({ total_beds: 0, fee_month_min: 0,
    fee_month_max: null }), observedAt, '2026-11-25');
  const zeroText = zero.sections.flatMap(section => section.paragraphs.map(paragraph => paragraph.text)).join('\n');
  assert.match(zeroText, /原值为 0/);
  assert.match(zeroText, /不代表免费/);
  assert.equal(zero.status, 'draft');
});

test('publishes only snapshots with at least two substantive detail dimensions', () => {
  const one = buildNewSnapshotArticle(detail({ fee_month_min: null, fee_month_max: null,
    services: ['机构服务'], service_time: '短期，长期', home_service_project: null }),
  observedAt, '2026-11-25');
  assert.equal(one.status, 'draft');
  assert.match(one.title, /资料待审/);

  const two = buildNewSnapshotArticle(detail({ fee_month_min: null, fee_month_max: null,
    services: ['机构服务', '日托服务'] }), observedAt, '2026-11-25');
  assert.equal(two.status, 'published');

  const timeAndProject = buildNewSnapshotArticle(detail({ total_beds: null,
    nursing_beds: null, fee_month_min: null, fee_month_max: null,
    services: ['机构服务'], service_time: '周一至周五 08:00-17:00',
    home_service_project: '生活照料服务' }), observedAt, '2026-11-25');
  assert.equal(timeAndProject.status, 'published');
});

test('uses short service time, project labels and source-description topics without copying claims', () => {
  const rawIntroduction = '本院设有餐厅和活动室，提供助餐安排。宣传称具有领先的医疗能力，详情请拨打 13800138000。';
  const article = buildNewSnapshotArticle(detail({
    service_time: '24小时',
    home_service_project: '生活照料服务,探访关爱服务',
    intro: rawIntroduction,
  }), observedAt, '2026-11-25');
  const prose = article.sections.flatMap(section => section.paragraphs.map(paragraph => paragraph.text)).join('\n');
  assert.match(prose, /服务时间.*24小时/);
  assert.match(prose, /生活照料服务.*探访关爱服务/);
  assert.match(prose, /来源文字.*餐厅.*活动室/);
  assert.doesNotMatch(prose, /领先的医疗能力|13800138000/);
});

test('existing institution articles are skipped; mismatched source and dates fail', () => {
  const row = { mcaId: id, csvUpdatedAtLocal: observedAt, detail: detail() };
  assert.equal(planNewSnapshotArticles([row], new Set([id]), '2026-11-25').length, 0);
  assert.equal(planNewSnapshotArticles([row], new Set(), '2026-11-25').length, 1);
  assert.throws(() => planNewSnapshotArticles([{ ...row, csvUpdatedAtLocal: '2026-11-23T00:00:00' }],
    new Set(), '2026-11-25'), /采集时间/);
  assert.throws(() => buildNewSnapshotArticle(detail(), observedAt, '2026-11-23'), /发布日期/);
  assert.throws(() => planNewSnapshotArticles([row, row], new Set(), '2026-11-25'), /重复/);
});

test('accepts documented short and underscore nationwide platform IDs', () => {
  for (const shortId of ['aq177', 'aq1000', 'ch123', 'ch1234', 'Abc4', '123_45', '1'.repeat(31)]) {
    const source = detail({ org_id: shortId });
    assert.equal(buildNewSnapshotArticle(source, observedAt, '2026-11-25').institutionId, shortId);
  }
  for (const invalidId of ['a/../b', 'abc', 'a'.repeat(33), 'abcd\n']) {
    assert.throws(() => buildNewSnapshotArticle(detail({ org_id: invalidId }),
      observedAt, '2026-11-25'), /机构 ID/);
  }
});

test('same-name institutions retain distinct article titles', () => {
  const secondId = 'TESTNEW002';
  const second = detail({ org_id: secondId });
  const articles = planNewSnapshotArticles([
    { mcaId: id, csvUpdatedAtLocal: observedAt, detail: detail() },
    { mcaId: secondId, csvUpdatedAtLocal: observedAt, detail: second },
  ], new Set(), '2026-11-25');
  assert.equal(articles.length, 2);
  assert.notEqual(articles[0].title, articles[1].title);
  assert.equal(new Set(articles.map(article => article.title)).size, 2);
});

test('writes only new files and refuses overwriting on rerun', () => {
  const root = mkdtempSync(path.join(os.tmpdir(), 'new-mca-articles-'));
  try {
    const article = buildNewSnapshotArticle(detail(), observedAt, '2026-11-25');
    assert.equal(readExistingArticleIds(root).size, 0);
    assert.equal(persistNewSnapshotArticles([article], root), 1);
    const filename = path.join(root, 'mca-csv-' + id + '.json');
    assert.deepEqual(JSON.parse(readFileSync(filename, 'utf8')), article);
    assert.deepEqual([...readExistingArticleIds(root)], [id]);
    assert.equal(planNewSnapshotArticles([{ mcaId: id, csvUpdatedAtLocal: observedAt,
      detail: detail() }], readExistingArticleIds(root), '2026-11-25').length, 0);
    assert.throws(() => persistNewSnapshotArticles([article], root), /覆盖/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
