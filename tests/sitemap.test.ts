import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { metadata as referenceDetailMetadata } from '../app/quanguo/cankao/detail/page';
import { generateSitemap } from '../scripts/generate-sitemap';
import { ensureSelfCanonical, hasNoindexRobotsMeta } from '../lib/static-indexing';

async function seedOutput(): Promise<string> {
  const dir = await mkdtemp(path.join(os.tmpdir(), 'eldercare-sitemap-'));
  const pages = [
    'index.html',
    '404.html',
    '404/index.html',
    'quanguo/index.html',
    'quanguo/gongshang/index.html',
    'quanguo/gongshang/detail/abc/index.html',
    'quanguo/duibi/index.html',
    'quanguo/mca-preview/index.html',
    'quanguo/cankao/detail/index.html',
    "quanguo/a'b/index.html",
  ];
  for (const page of pages) {
    const full = path.join(dir, page);
    await mkdir(path.dirname(full), { recursive: true });
    const noindex = page === 'quanguo/duibi/index.html' || page === 'quanguo/mca-preview/index.html' ||
      page === 'quanguo/cankao/detail/index.html';
    const previousCanonical = page === 'quanguo/index.html'
      ? '<link rel="canonical" href="https://old.example/quanguo/">'
      : '';
    await writeFile(full, `<html><head>${previousCanonical}${noindex
      ? '<meta name="robots" content="noindex, follow">' : ''}</head></html>`);
  }
  await writeFile(path.join(dir, 'sitemap-9.xml'), 'stale');
  return dir;
}

test('sitemap index splits URLs, applies basePath and drops stale chunks', async () => {
  const dir = await seedOutput();
  try {
    const result = await generateSitemap({
      outputDir: dir, origin: 'https://yanglaoxy.com', basePath: '/eldercare', maxUrlsPerFile: 2,
    });
    assert.equal(result.urlCount, 5);
    assert.equal(result.chunkCount, 3);
    assert.deepEqual(result.files, ['sitemap.xml', 'sitemap-1.xml', 'sitemap-2.xml', 'sitemap-3.xml']);

    const index = await readFile(path.join(dir, 'sitemap.xml'), 'utf8');
    assert.match(index, /<sitemapindex xmlns="http:\/\/www\.sitemaps\.org\/schemas\/sitemap\/0\.9">/);
    assert.match(index, /<loc>https:\/\/yanglaoxy\.com\/eldercare\/sitemap-1\.xml<\/loc>/);
    assert.match(index, /<loc>https:\/\/yanglaoxy\.com\/eldercare\/sitemap-3\.xml<\/loc>/);
    assert.doesNotMatch(index, /sitemap-9\.xml/);

    const allChunks = (await Promise.all([1, 2, 3].map(async (number) =>
      readFile(path.join(dir, `sitemap-${number}.xml`), 'utf8')))).join('\n');
    assert.match(allChunks, /<loc>https:\/\/yanglaoxy\.com\/eldercare\/<\/loc>/);
    assert.match(allChunks, /<loc>https:\/\/yanglaoxy\.com\/eldercare\/quanguo\/gongshang\/detail\/abc\/<\/loc>/);
    assert.match(allChunks, /<loc>https:\/\/yanglaoxy\.com\/eldercare\/quanguo\/a%27b\/<\/loc>/);
    assert.doesNotMatch(allChunks, /\/404\//);
    assert.doesNotMatch(allChunks, /\/duibi\//);
    assert.doesNotMatch(allChunks, /\/mca-preview\//);
    assert.doesNotMatch(allChunks, /\/quanguo\/cankao\/detail\//);
    assert.equal((allChunks.match(/<url>/g) ?? []).length, 5);

    const home = await readFile(path.join(dir, 'index.html'), 'utf8');
    assert.match(home, /<link rel="canonical" href="https:\/\/yanglaoxy\.com\/eldercare\/"\/>/);
    const directory = await readFile(path.join(dir, 'quanguo', 'index.html'), 'utf8');
    assert.match(directory, /href="https:\/\/yanglaoxy\.com\/eldercare\/quanguo\/"/);
    assert.equal((directory.match(/rel="canonical"/g) ?? []).length, 1);

    const repeat = await generateSitemap({
      outputDir: dir, origin: 'https://yanglaoxy.com', basePath: '/eldercare', maxUrlsPerFile: 2,
    });
    assert.deepEqual(repeat, result);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test('query-based reference detail uses noindex while keeping links followable', () => {
  assert.deepEqual(referenceDetailMetadata.robots, { index: false, follow: true });
});

test('sitemap works without a basePath and accepts a localhost origin', async () => {
  const dir = await seedOutput();
  try {
    const result = await generateSitemap({
      outputDir: dir, origin: 'http://localhost:3000', maxUrlsPerFile: 100,
    });
    assert.equal(result.chunkCount, 1);
    const chunk = await readFile(path.join(dir, 'sitemap-1.xml'), 'utf8');
    assert.match(chunk, /<loc>http:\/\/localhost:3000\/<\/loc>/);
    assert.match(chunk, /<loc>http:\/\/localhost:3000\/quanguo\/<\/loc>/);
    const index = await readFile(path.join(dir, 'sitemap.xml'), 'utf8');
    assert.match(index, /<loc>http:\/\/localhost:3000\/sitemap-1\.xml<\/loc>/);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test('sitemap rejects invalid options and an empty export', async () => {
  const dir = await seedOutput();
  try {
    await assert.rejects(generateSitemap({ outputDir: dir, basePath: 'eldercare' }), /basePath/);
    await assert.rejects(generateSitemap({ outputDir: dir, origin: 'yanglaoxy.com' }), /absolute URL/);
    await assert.rejects(generateSitemap({ outputDir: dir, maxUrlsPerFile: 50001 }), /maxUrlsPerFile/);
    const empty = path.join(dir, 'empty');
    await mkdir(empty);
    await assert.rejects(generateSitemap({ outputDir: empty }), /没有可收录/);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test('robots noindex detection ignores scripts and comments, and canonicalization is idempotent', () => {
  assert.equal(hasNoindexRobotsMeta('<script>"robots noindex"</script><p>noindex</p>'), false);
  assert.equal(hasNoindexRobotsMeta('<!-- <meta name="robots" content="noindex"> -->'), false);
  assert.equal(hasNoindexRobotsMeta('<meta name="robots" content="index, follow">'), false);
  assert.equal(hasNoindexRobotsMeta('<meta name="googlebot" content="noindex">'), true);

  const html = '<html><head><link rel="canonical" href="https://old.example/"/></head><body></body></html>';
  const canonical = ensureSelfCanonical(html, 'https://yanglaoxy.com/eldercare/');
  assert.match(canonical, /href="https:\/\/yanglaoxy\.com\/eldercare\/"/);
  assert.equal(ensureSelfCanonical(canonical, 'https://yanglaoxy.com/eldercare/'), canonical);
});
