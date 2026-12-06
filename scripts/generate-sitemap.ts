import { existsSync } from 'node:fs';
import { readdir, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';

export type SitemapOptions = {
  outputDir: string;
  origin?: string;
  basePath?: string;
  maxUrlsPerFile?: number;
};

export type SitemapResult = {
  urlCount: number;
  chunkCount: number;
  files: string[];
};

const DEFAULT_ORIGIN = 'https://yanglaoxy.com';
const DEFAULT_MAX_URLS = 20000;
const XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n';
const URLSET_OPEN = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">';
const INDEX_OPEN = '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">';

function normalizeBasePath(basePath: string): string {
  if (!basePath || basePath === '/') return '';
  if (!basePath.startsWith('/') || basePath.endsWith('/') || !/^\/[a-z0-9-]+$/i.test(basePath)) {
    throw new Error('Sitemap basePath must be empty or a single path segment like /eldercare.');
  }
  return basePath;
}

function normalizeOrigin(origin: string): string {
  let parsed: URL;
  try { parsed = new URL(origin); } catch { throw new Error('Sitemap origin must be an absolute URL.'); }
  if (!['http:', 'https:'].includes(parsed.protocol) || parsed.pathname !== '/' ||
    parsed.search || parsed.hash || parsed.username || parsed.password) {
    throw new Error('Sitemap origin must be a bare http(s) origin.');
  }
  return parsed.origin;
}

function encodeSegment(segment: string): string {
  return encodeURIComponent(segment).replace(/[!'()*]/g, (char) =>
    `%${char.charCodeAt(0).toString(16).toUpperCase()}`);
}

function escapeXml(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&apos;');
}

function urlFromHtml(relativePath: string, basePath: string): string | null {
  if (relativePath === '404.html' || relativePath === '404/index.html') return null;
  const directory = relativePath === 'index.html' ? '' : relativePath.endsWith('/index.html')
    ? relativePath.slice(0, -'/index.html'.length) : null;
  if (directory === null) return null;
  const segments = directory.split('/').filter(Boolean).map(encodeSegment);
  const suffix = segments.length ? `${segments.join('/')}/` : '';
  return `${basePath}/${suffix}`;
}

async function collectUrls(outputDir: string, basePath: string): Promise<string[]> {
  const urls: string[] = [];
  async function walk(directory: string): Promise<void> {
    const entries = await readdir(directory, { withFileTypes: true });
    entries.sort((left, right) => left.name < right.name ? -1 : left.name > right.name ? 1 : 0);
    for (const entry of entries) {
      const full = path.join(directory, entry.name);
      if (entry.isSymbolicLink()) throw new Error('Sitemap 输入含符号链接：' + full);
      if (entry.isDirectory()) { await walk(full); continue; }
      if (!entry.isFile() || !entry.name.endsWith('.html')) continue;
      const relative = path.relative(outputDir, full).split(path.sep).join('/');
      const url = urlFromHtml(relative, basePath);
      if (url) urls.push(url);
    }
  }
  await walk(outputDir);
  return [...new Set(urls)].sort((left, right) => left < right ? -1 : left > right ? 1 : 0);
}

async function removeStaleSitemaps(outputDir: string): Promise<void> {
  for (const name of await readdir(outputDir)) {
    if (name === 'sitemap.xml' || /^sitemap-\d+\.xml$/.test(name)) {
      await rm(path.join(outputDir, name));
    }
  }
}

export async function generateSitemap(options: SitemapOptions): Promise<SitemapResult> {
  const origin = normalizeOrigin(options.origin ?? DEFAULT_ORIGIN);
  const basePath = normalizeBasePath(options.basePath ?? '');
  const maxUrlsPerFile = options.maxUrlsPerFile ?? DEFAULT_MAX_URLS;
  if (!Number.isSafeInteger(maxUrlsPerFile) || maxUrlsPerFile < 1 || maxUrlsPerFile > 50000) {
    throw new Error('Sitemap maxUrlsPerFile must be between 1 and 50000.');
  }
  if (!existsSync(options.outputDir)) throw new Error('Sitemap 输出目录不存在：' + options.outputDir);

  const urls = await collectUrls(options.outputDir, basePath);
  if (urls.length === 0) throw new Error('静态导出没有可收录的 HTML 页面，拒绝生成空 sitemap。');
  await removeStaleSitemaps(options.outputDir);

  const chunkCount = Math.ceil(urls.length / maxUrlsPerFile);
  const files: string[] = [];
  for (let index = 0; index < chunkCount; index += 1) {
    const name = `sitemap-${index + 1}.xml`;
    const entries = urls.slice(index * maxUrlsPerFile, (index + 1) * maxUrlsPerFile)
      .map((url) => `  <url><loc>${escapeXml(origin + url)}</loc></url>`).join('\n');
    await writeFile(path.join(options.outputDir, name),
      `${XML_HEADER}${URLSET_OPEN}\n${entries}\n</urlset>\n`);
    files.push(name);
  }

  const references = files.map((name) =>
    `  <sitemap><loc>${escapeXml(origin + basePath + '/' + name)}</loc></sitemap>`).join('\n');
  await writeFile(path.join(options.outputDir, 'sitemap.xml'),
    `${XML_HEADER}${INDEX_OPEN}\n${references}\n</sitemapindex>\n`);
  files.unshift('sitemap.xml');

  return { urlCount: urls.length, chunkCount, files };
}

async function main(): Promise<void> {
  const outputDir = process.env.ELDERCARE_EXPORT_DIR ?? 'out';
  if (outputDir !== 'out' && (!/^out-ui-[a-z0-9]+(?:-[a-z0-9]+)*$/.test(outputDir)
    || path.isAbsolute(outputDir) || outputDir.includes('/')
    || outputDir.includes(path.win32.sep))) {
    throw new Error('ELDERCARE_EXPORT_DIR must be a directory name like out-ui-20261124 (no path separators).');
  }
  const rawMax = process.env.SITEMAP_MAX_URLS;
  const maxUrlsPerFile = rawMax === undefined ? undefined : Number(rawMax);
  const result = await generateSitemap({
    outputDir,
    origin: process.env.SITEMAP_ORIGIN ?? DEFAULT_ORIGIN,
    basePath: process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH ?? '',
    maxUrlsPerFile,
  });
  console.log(`Sitemap 已生成：${result.urlCount} 个 URL，${result.chunkCount} 个分片（${result.files.join(', ')}）。`);
}

if (path.basename(process.argv[1] ?? '') === 'generate-sitemap.ts') {
  main().catch((error: unknown) => { console.error(error instanceof Error ? error.message : String(error)); process.exitCode = 1; });
}
