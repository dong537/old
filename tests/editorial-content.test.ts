import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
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

function withRoot(check: (root: string) => void): void {
  const root = mkdtempSync(path.join(tmpdir(), 'editorial-content-'));
  try { check(root); } finally { rmSync(root, { recursive: true, force: true }); }
}

test('direct uploads without a status remain publishable while explicit drafts stay private', () => {
  withRoot(root => {
    writeFileSync(path.join(root, 'quick-note.json'), JSON.stringify({
      title: '直接上传的文章', body: '没有来源字段也可以展示。', institutionId: 'unverified-institution',
    }), 'utf8');
    const articles = listPublishedEditorialArticles(root);
    assert.equal(articles.length, 1);
    assert.equal(articles[0].title, '直接上传的文章');
    assert.equal(articles[0].kind, 'news');
    assert.equal(getPublishedEditorialArticle('quick-note', root)?.status, 'published');
    assert.deepEqual(listPublishedEditorialArticlePaths(root), [{ slug: 'quick-note' }]);
    assert.deepEqual(listPublishedEditorialArticlesForInstitution('unverified-institution', root).map(article => article.slug), ['quick-note']);
  });
});

test('an explicit draft is omitted from public listings and static routes', () => {
  withRoot(root => {
    writeFileSync(path.join(root, 'draft.json'), JSON.stringify({
      status: 'draft', title: '待复核文章', body: '这篇内容尚未发布。',
    }), 'utf8');
    assert.deepEqual(listPublishedEditorialArticles(root), []);
    assert.equal(getPublishedEditorialArticle('draft', root), null);
    assert.deepEqual(listPublishedEditorialArticlePaths(root), []);
  });
});

test('category folders determine type and accept Markdown or loosely shaped JSON', () => {
  withRoot(root => {
    mkdirSync(path.join(root, 'science'));
    mkdirSync(path.join(root, 'merchant'));
    writeFileSync(path.join(root, 'science', 'care-guide.md'), '# 照护科普\n\n第一段内容。\n\n## 第二节\n补充内容。', 'utf8');
    writeFileSync(path.join(root, 'merchant', 'care-home.json'), JSON.stringify({
      title: '养老机构介绍', sections: [{ heading: '服务', paragraphs: ['提供日常照护。'] }],
    }), 'utf8');
    const articles = listPublishedEditorialArticles(root);
    assert.equal(articles.find(article => article.slug === 'care-guide')?.kind, 'knowledge');
    assert.equal(articles.find(article => article.slug === 'care-home')?.kind, 'product');
    assert.equal(getPublishedEditorialArticle('care-guide', root)?.sections[1].heading, '第二节');
  });
});

test('malformed JSON is displayed as plain text and unsafe filenames get stable route slugs', () => {
  withRoot(root => {
    writeFileSync(path.join(root, '直接上传.txt'), '养老服务行业资讯\n\n正文内容。', 'utf8');
    const articles = listPublishedEditorialArticles(root);
    assert.equal(articles.length, 1);
    assert.equal(articles[0].kind, 'news');
    assert.match(articles[0].slug, /^article-[a-f0-9]{12}$/);
    assert.equal(getPublishedEditorialArticle(articles[0].slug, root)?.sections[0].paragraphs[0].text, '养老服务行业资讯');
  });
});

test('README files are instructions and do not create public articles', () => {
  withRoot(root => {
    writeFileSync(path.join(root, 'README.md'), '# 文章文件目录\n\n这里是投稿说明。', 'utf8');
    writeFileSync(path.join(root, 'care-guide.md'), '# 照护指南\n\n正文内容。', 'utf8');
    const articles = listPublishedEditorialArticles(root);
    assert.deepEqual(articles.map(article => article.slug), ['care-guide']);
  });
});

test('duplicate article paths are assigned distinct routes instead of blocking uploads', () => {
  withRoot(root => {
    mkdirSync(path.join(root, 'science'));
    writeFileSync(path.join(root, 'care.json'), JSON.stringify({ id: 'same', slug: 'same', title: '第一篇' }), 'utf8');
    writeFileSync(path.join(root, 'science', 'same.json'), JSON.stringify({ id: 'same', slug: 'same', title: '第二篇' }), 'utf8');
    const articles = listPublishedEditorialArticles(root);
    assert.equal(articles.length, 2);
    assert.notEqual(articles[0].slug, articles[1].slug);
  });
});

test('article URL builder rejects unsafe slugs', () => {
  assert.equal(editorialArticleHref('care-guide'), '/zixun/wenzhang/care-guide/');
  assert.throws(() => editorialArticleHref('../private'), /路由/);
});
