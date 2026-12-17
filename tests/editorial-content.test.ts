import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {
  editorialArticleHref,
  getPublishedEditorialArticle,
  listPublishedEditorialArticlesForInstitution,
  listPublishedEditorialArticlePaths,
  listPublishedEditorialArticles,
} from '../lib/editorial-content';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';

function article(overrides: Record<string, unknown> = {}) {
  return {
    schemaVersion: 1,
    id: 'care-guide',
    slug: 'care-guide',
    kind: 'knowledge',
    status: 'draft',
    title: '给父母选养老机构',
    summary: '根据来源资料整理的草稿。',
    authorLabel: null,
    publishedAt: null,
    updatedAt: null,
    evidenceAsOf: null,
    region: null,
    institutionId: null,
    tags: ['机构选择'],
    sections: [{ heading: '核对需求', paragraphs: [{ text: '结合老人实际需要了解服务。', sourceIds: ['guide'] }] }],
    sources: [{ id: 'guide', title: '用户提供的科普资料', type: 'reference', url: null, observedAt: null, referenceFileName: 'guide.pdf' }],
    ...overrides,
  };
}

function withArticles(records: unknown[], check: (root: string) => void): void {
  const root = mkdtempSync(path.join(tmpdir(), 'editorial-content-'));
  try {
    records.forEach((record, index) => writeFileSync(path.join(root, `article-${index}.json`), JSON.stringify(record), 'utf8'));
    check(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test('draft files stay private and do not create public article routes', () => {
  withArticles([article()], root => {
    assert.deepEqual(listPublishedEditorialArticles(root), []);
    assert.deepEqual(listPublishedEditorialArticlePaths(root), []);
    assert.equal(getPublishedEditorialArticle('care-guide', root), null);
  });
});

test('the article collection reloads edited files and rejects drive-relative source paths', () => {
  withArticles([article()], root => {
    assert.deepEqual(listPublishedEditorialArticlePaths(root), []);
    const published = article({
      status: 'published',
      authorLabel: '本站资料整理',
      publishedAt: '2026-12-17',
      updatedAt: '2026-12-17',
      evidenceAsOf: '2026-12-10',
      sources: [{ id: 'guide', title: '政府公开指南', type: 'official', url: 'https://example.gov.cn/guide', observedAt: '2026-12-10', referenceFileName: null }],
    });
    writeFileSync(path.join(root, 'article-0.json'), JSON.stringify(published), 'utf8');
    assert.deepEqual(listPublishedEditorialArticlePaths(root), [{ slug: 'care-guide' }]);
  });
  withArticles([article({
    sources: [{ id: 'guide', title: '用户提供的科普资料', type: 'reference', url: null, observedAt: null, referenceFileName: 'C:guide.pdf' }],
  })], root => assert.throws(() => listPublishedEditorialArticles(root), /参考文件名/));
});

test('published articles require complete source citations and get stable URLs', () => {
  const published = article({
    status: 'published',
    authorLabel: '本站资料整理',
    publishedAt: '2026-12-17',
    updatedAt: '2026-12-17',
    evidenceAsOf: '2026-12-10',
    sources: [{ id: 'guide', title: '政府公开指南', type: 'official', url: 'https://example.gov.cn/guide', observedAt: '2026-12-10', referenceFileName: null }],
  });
  withArticles([published], root => {
    assert.equal(listPublishedEditorialArticles(root)[0].title, '给父母选养老机构');
    assert.deepEqual(listPublishedEditorialArticlePaths(root), [{ slug: 'care-guide' }]);
    assert.equal(getPublishedEditorialArticle('care-guide', root)?.status, 'published');
  });
  assert.equal(editorialArticleHref('care-guide'), '/zixun/wenzhang/care-guide/');
});

test('institution article lists use the explicit stable institution ID', () => {
  const institutionId = mcaCatalogLoader.getIndex().records.find(record => record.detailPath)?.mcaId;
  assert.ok(institutionId);
  const published = article({
    status: 'published',
    authorLabel: '本站资料整理',
    publishedAt: '2026-12-17',
    updatedAt: '2026-12-17',
    evidenceAsOf: '2026-12-10',
    institutionId,
    sources: [{ id: 'guide', title: '政府公开指南', type: 'official', url: 'https://example.gov.cn/guide', observedAt: '2026-12-10', referenceFileName: null }],
  });
  withArticles([published, article({ id: 'another-article', slug: 'another-article' })], root => {
    assert.deepEqual(listPublishedEditorialArticlesForInstitution(institutionId, root).map(item => item.slug), ['care-guide']);
    assert.deepEqual(listPublishedEditorialArticlesForInstitution('different-id', root), []);
  });
});

test('invalid published citations and duplicate routes block the article collection', () => {
  const published = article({
    status: 'published', authorLabel: '本站资料整理',
    publishedAt: '2026-12-17', updatedAt: '2026-12-17', evidenceAsOf: '2026-12-10',
    sources: [{ id: 'guide', title: '缺少链接', type: 'reference', url: null, observedAt: '2026-12-10', referenceFileName: 'guide.pdf' }],
  });
  withArticles([published], root => assert.throws(() => listPublishedEditorialArticles(root), /HTTPS/));
  withArticles([article(), article({ title: '重复路由' })], root => assert.throws(() => listPublishedEditorialArticles(root), /重复/));
});

test('article URL builder rejects unsafe slugs', () => {
  assert.throws(() => editorialArticleHref('../private'), /路由/);
});
