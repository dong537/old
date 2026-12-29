import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { routeEditorialArticles } from '../scripts/route-editorial-articles';

test('routes uploaded content into category folders without requiring a schema or published status', () => {
  const root = mkdtempSync(path.join(tmpdir(), 'editorial-route-'));
  try {
    const inbox = path.join(root, 'inbox');
    const articles = path.join(root, 'articles');
    mkdirSync(inbox, { recursive: true });
    writeFileSync(path.join(inbox, 'merchant.json'), JSON.stringify({ kind: 'product', status: 'draft', title: '机构文章' }), 'utf8');
    writeFileSync(path.join(inbox, 'science.json'), JSON.stringify({ title: '照护科普知识', body: '简单内容。' }), 'utf8');
    writeFileSync(path.join(inbox, 'consultation.md'), '# 行业资讯\n\n行业趋势内容。', 'utf8');

    const routed = routeEditorialArticles({ inboxRoot: inbox, articleRoot: articles, write: true });
    assert.equal(routed.length, 3);
    assert.equal(readFileSync(path.join(articles, 'merchant', 'merchant.json'), 'utf8').includes('机构文章'), true);
    assert.equal(readFileSync(path.join(articles, 'science', 'science.json'), 'utf8').includes('照护科普知识'), true);
    assert.equal(readFileSync(path.join(articles, 'consultation', 'consultation.md'), 'utf8').includes('行业资讯'), true);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('keeps a second upload when the same target filename already exists', () => {
  const root = mkdtempSync(path.join(tmpdir(), 'editorial-route-collision-'));
  try {
    const inbox = path.join(root, 'inbox');
    const articles = path.join(root, 'articles');
    mkdirSync(inbox, { recursive: true });
    mkdirSync(path.join(articles, 'science'), { recursive: true });
    writeFileSync(path.join(articles, 'science', 'care.json'), 'existing', 'utf8');
    writeFileSync(path.join(inbox, 'care.json'), JSON.stringify({ kind: 'knowledge', title: '新文章' }), 'utf8');

    const routed = routeEditorialArticles({ inboxRoot: inbox, articleRoot: articles, write: true });
    assert.equal(routed.length, 1);
    assert.notEqual(routed[0].destination, path.join(articles, 'science', 'care.json'));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
