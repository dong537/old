import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { generateSitemap } from '../scripts/generate-sitemap';

async function seedOutput(): Promise<string> {
  const dir = await mkdtemp(path.join(os.tmpdir(), 'eldercare-sitemap-'));
  const pages = [
    'index.html',
    '404.html',
    '404/index.html',
    'quanguo/index.html',
    'quanguo/gongshang/index.html',
    'quanguo/gongshang/detail/abc/index.html',
    "quanguo/a'b/index.html",
  ];
  for (const page of pages) {
    const full = path.join(dir, page);
    await mkdir(path.dirname(full), { recursive: true });
    await writeFile(full, '<html></html>');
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
    assert.equal((allChunks.match(/<url>/g) ?? []).length, 5);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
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
