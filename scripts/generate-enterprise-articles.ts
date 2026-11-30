import { createHash } from 'node:crypto';
import { readFile, readdir, mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildEnterpriseArticle, ENTERPRISE_ARTICLE_PUBLISHED_AT } from '../lib/enterprise-article-copy';
import type { EnterpriseArticle, EnterpriseArticleChunk, EnterpriseArticleIndex, EnterpriseArticleManifest } from '../lib/enterprise-article-types';
import type { QccNationalChunk, QccNationalDetailRecord, QccNationalIndex, QccNationalManifest, QccNationalProvince } from '../lib/qcc-national-types';

export interface EnterpriseArticleSourceLock {
  snapshotId: string;
  exportedAt: string;
  sourceFiles: number;
  sourceRows: number;
  total: number;
  missing: number;
  invalid: number;
}

export const ENTERPRISE_ARTICLE_SOURCE_LOCK: Readonly<EnterpriseArticleSourceLock> = {
  snapshotId: 'v1-6e9fc520f240f955', exportedAt: '2026-11-16', sourceFiles: 25,
  sourceRows: 141364, total: 139194, missing: 2161, invalid: 9,
};

const indexKeys = ['id', 'rowNumber', 'name', 'province', 'city', 'district', 'subjectType', 'registrationStatus', 'sourceId', 'chunk'];
const detailKeys = [...indexKeys.filter(key => key !== 'chunk'), 'sourceFields', 'creditCode', 'codeValidity',
  'legalRepresentative', 'establishedAt', 'registeredCapital', 'organizationCode', 'registrationNo', 'taxId',
  'businessTerm', 'insuredPersons', 'insuredYear', 'nationalIndustry', 'address', 'mailingAddress',
  'businessScope', 'formerName', 'englishName', 'companySize'];
const chunkPattern = /^chunk-\d{3,}\.v1\.json$/;
const provincePattern = /^p-[0-9a-f]{12}$/;
const cityPattern = /^c-[0-9a-f]{12}$/;
const sourceIdPattern = /^qcc-source-[0-9a-f]{16}$/;

function exactKeys(value: unknown, keys: readonly string[]): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

export async function readEnterpriseJson(filename: string): Promise<unknown> {
  try { return JSON.parse(await readFile(filename, 'utf8')); }
  catch (error) { throw new Error(`企业文章资料读取失败：${filename}`, { cause: error }); }
}

function validSourceManifest(value: unknown, lock: Readonly<EnterpriseArticleSourceLock>): value is QccNationalManifest {
  if (!exactKeys(value, ['schemaVersion', 'snapshotId', 'exportedAt', 'rowCount', 'sourceFiles', 'provinces']) ||
    value.schemaVersion !== 1 || value.snapshotId !== lock.snapshotId || value.exportedAt !== lock.exportedAt ||
    value.rowCount !== lock.sourceRows || !Array.isArray(value.sourceFiles) || value.sourceFiles.length !== lock.sourceFiles ||
    !Array.isArray(value.provinces) || value.provinces.length === 0) return false;
  const seenSources = new Set<string>();
  let rows = 0;
  for (const source of value.sourceFiles) {
    if (!exactKeys(source, ['id', 'filename', 'sha256', 'rowCount']) || typeof source.id !== 'string' ||
      !sourceIdPattern.test(source.id) || typeof source.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(source.sha256) ||
      source.id !== 'qcc-source-' + source.sha256.slice(0, 16) || typeof source.filename !== 'string' ||
      !source.filename.endsWith('.xlsx') || /[\\/]/.test(source.filename) ||
      !Number.isSafeInteger(source.rowCount) || (source.rowCount as number) < 1 || seenSources.has(source.id)) return false;
    seenSources.add(source.id);
    rows += source.rowCount as number;
  }
  if (rows !== lock.sourceRows) return false;
  const seenProvinces = new Set<string>();
  let provinceRows = 0;
  for (const province of value.provinces) {
    if (!exactKeys(province, ['slug', 'name', 'count', 'cities']) || typeof province.slug !== 'string' ||
      !provincePattern.test(province.slug) || seenProvinces.has(province.slug) || typeof province.name !== 'string' ||
      !province.name || !Number.isSafeInteger(province.count) || (province.count as number) < 1 ||
      !Array.isArray(province.cities) || province.cities.length === 0) return false;
    seenProvinces.add(province.slug);
    const seenCities = new Set<string>();
    let cityRows = 0;
    for (const city of province.cities) {
      if (!exactKeys(city, ['slug', 'name', 'count', 'indexPath']) || typeof city.slug !== 'string' ||
        !cityPattern.test(city.slug) || seenCities.has(city.slug) || typeof city.name !== 'string' || !city.name ||
        !Number.isSafeInteger(city.count) || (city.count as number) < 1 ||
        city.indexPath !== `${province.slug}/${city.slug}/index.v1.json`) return false;
      seenCities.add(city.slug);
      cityRows += city.count as number;
    }
    if (cityRows !== province.count) return false;
    provinceRows += cityRows;
  }
  return provinceRows === lock.sourceRows;
}

export interface EnterpriseArticleCityBatch {
  provinceSlug: string;
  citySlug: string;
  indexPath: string;
  articles: EnterpriseArticle[];
}

/** Reads one city at a time, checking every original source row before producing any output. */
export async function planEnterpriseArticles(
  siteRoot: string,
  lock: Readonly<EnterpriseArticleSourceLock> = ENTERPRISE_ARTICLE_SOURCE_LOCK,
  visit?: (batch: EnterpriseArticleCityBatch) => Promise<void>,
): Promise<EnterpriseArticleManifest> {
  const sourceRoot = path.join(siteRoot, 'data', 'qcc-national');
  const rawManifest = await readEnterpriseJson(path.join(sourceRoot, 'manifest.v1.json'));
  if (!validSourceManifest(rawManifest, lock)) throw new Error('企业文章来源清单与已批准的完整批次不一致。');
  const manifest = rawManifest;
  const sources = new Map(manifest.sourceFiles.map(source => [source.id, source]));
  const sourceCounts = new Map(manifest.sourceFiles.map(source => [source.id, 0]));
  const seenIds = new Set<string>();
  const seenRows = new Set<string>();
  const seenCodes = new Set<string>();
  const excluded = { missing: 0, invalid: 0 };
  const provinces: QccNationalProvince[] = [];
  const hash = createHash('sha256').update(JSON.stringify({ sourceSnapshotId: manifest.snapshotId,
    exportedAt: manifest.exportedAt, publishedAt: ENTERPRISE_ARTICLE_PUBLISHED_AT, sourceFiles: manifest.sourceFiles }) + '\n');
  let total = 0;
  for (const province of manifest.provinces) {
    const targetProvince: QccNationalProvince = { slug: province.slug, name: province.name, count: 0, cities: [] };
    for (const city of province.cities) {
      const rawIndex = await readEnterpriseJson(path.join(sourceRoot, city.indexPath));
      if (!exactKeys(rawIndex, ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records']) ||
        rawIndex.schemaVersion !== 1 || rawIndex.snapshotId !== manifest.snapshotId ||
        rawIndex.provinceSlug !== province.slug || rawIndex.citySlug !== city.slug || !Array.isArray(rawIndex.records) ||
        rawIndex.records.length !== city.count) throw new Error(`文章来源城市索引无效：${city.indexPath}`);
      const index = rawIndex as unknown as QccNationalIndex;
      const indexed = new Map<string, QccNationalIndex['records'][number]>();
      for (const record of index.records) {
        const source = sources.get(record.sourceId);
        const rowKey = record.sourceId + ':' + record.rowNumber;
        if (!exactKeys(record, indexKeys) || !/^qcc-n-[0-9a-f]{20}$/.test(record.id) || !record.name ||
          record.province !== province.name || record.city !== city.name || !source ||
          !Number.isSafeInteger(record.rowNumber) || record.rowNumber < 3 || record.rowNumber > source.rowCount + 2 ||
          typeof record.chunk !== 'string' || !chunkPattern.test(record.chunk) || seenIds.has(record.id) || seenRows.has(rowKey) ||
          ['district', 'subjectType', 'registrationStatus'].some(key => {
            const value = record[key as 'district'];
            return value !== null && typeof value !== 'string';
          })) throw new Error(`文章来源索引行、定位或重复记录无效：${record.id}`);
        seenIds.add(record.id);
        seenRows.add(rowKey);
        indexed.set(record.id, record);
        sourceCounts.set(source.id, sourceCounts.get(source.id)! + 1);
      }
      const details = new Map<string, QccNationalDetailRecord>();
      const cityDirectory = path.dirname(path.join(sourceRoot, city.indexPath));
      for (const chunkName of new Set(index.records.map(record => record.chunk))) {
        const rawChunk = await readEnterpriseJson(path.join(cityDirectory, chunkName));
        if (!exactKeys(rawChunk, ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records']) ||
          rawChunk.schemaVersion !== 1 || rawChunk.snapshotId !== manifest.snapshotId ||
          rawChunk.provinceSlug !== province.slug || rawChunk.citySlug !== city.slug || !Array.isArray(rawChunk.records) ||
          rawChunk.records.length === 0) throw new Error(`文章来源详情分块无效：${city.indexPath}/${chunkName}`);
        for (const record of (rawChunk as unknown as QccNationalChunk).records) {
          const summary = indexed.get(record.id);
          if (!exactKeys(record, detailKeys) || !summary || summary.chunk !== chunkName || details.has(record.id) ||
            indexKeys.filter(key => key !== 'chunk').some(key => record[key as keyof QccNationalDetailRecord] !== summary[key as keyof typeof summary]) ||
            record.sourceFields === null || typeof record.sourceFields !== 'object' || Array.isArray(record.sourceFields)) {
            throw new Error(`文章来源详情与索引不一致：${record.id}`);
          }
          details.set(record.id, record);
        }
      }
      if (details.size !== index.records.length) throw new Error(`文章来源城市详情未完整覆盖：${city.indexPath}`);
      const articles: EnterpriseArticle[] = [];
      for (const summary of index.records) {
        const record = details.get(summary.id)!;
        if (record.codeValidity === 'missing') {
          if (record.creditCode !== null) throw new Error(`缺失信用代码标记与值不一致：${record.id}`);
          excluded.missing++;
          continue;
        }
        if (record.codeValidity !== 'valid') {
          if (!['invalid_checksum', 'invalid_length', 'invalid_charset', 'placeholder'].includes(record.codeValidity ?? '')) {
            throw new Error(`未知信用代码校验状态：${record.id}`);
          }
          excluded.invalid++;
          continue;
        }
        const article = buildEnterpriseArticle(record, { source: sources.get(record.sourceId)!,
          sourceSnapshotId: manifest.snapshotId, exportedAt: manifest.exportedAt });
        if (seenCodes.has(article.creditCode)) throw new Error(`重复统一社会信用代码，禁止生成重复文章：${article.id}`);
        seenCodes.add(article.creditCode);
        hash.update(JSON.stringify(article) + '\n');
        articles.push(article);
      }
      total += articles.length;
      targetProvince.count += articles.length;
      targetProvince.cities.push({ ...city, count: articles.length });
      if (visit) await visit({ provinceSlug: province.slug, citySlug: city.slug, indexPath: city.indexPath, articles });
    }
    provinces.push(targetProvince);
  }
  if (seenRows.size !== lock.sourceRows || total !== lock.total || excluded.missing !== lock.missing || excluded.invalid !== lock.invalid ||
    manifest.sourceFiles.some(source => sourceCounts.get(source.id) !== source.rowCount)) {
    throw new Error(`企业文章批次数量变更：来源${seenRows.size}，有效${total}，缺失${excluded.missing}，错误${excluded.invalid}。`);
  }
  const contentSha256 = hash.digest('hex');
  return { schemaVersion: 1, snapshotId: 'v1-' + contentSha256.slice(0, 16), sourceSnapshotId: manifest.snapshotId,
    exportedAt: manifest.exportedAt, publishedAt: ENTERPRISE_ARTICLE_PUBLISHED_AT, updatedAt: ENTERPRISE_ARTICLE_PUBLISHED_AT,
    sourceRowCount: manifest.rowCount, total, excluded, chunkSize: 100, contentSha256,
    sourceFiles: manifest.sourceFiles, provinces };
}

export function enterpriseArticleCityFiles(batch: EnterpriseArticleCityBatch, snapshotId: string): Map<string, string> {
  const files = new Map<string, string>();
  const directory = path.posix.dirname(batch.indexPath);
  const index: EnterpriseArticleIndex = { schemaVersion: 1, snapshotId,
    provinceSlug: batch.provinceSlug, citySlug: batch.citySlug, records: [] };
  for (let start = 0; start < batch.articles.length; start += 100) {
    const filename = 'chunk-' + String(start / 100 + 1).padStart(3, '0') + '.v1.json';
    const articles = batch.articles.slice(start, start + 100);
    const chunk: EnterpriseArticleChunk = { schemaVersion: 1, snapshotId,
      provinceSlug: batch.provinceSlug, citySlug: batch.citySlug, records: articles };
    files.set(`${directory}/${filename}`, JSON.stringify(chunk) + '\n');
    for (const article of articles) index.records.push({ id: article.id, name: article.name, creditCode: article.creditCode,
      title: article.title, summary: article.summary, sourceId: article.source.sourceId, rowNumber: article.source.rowNumber, chunk: filename });
  }
  files.set(batch.indexPath, JSON.stringify(index) + '\n');
  return files;
}

export async function listEnterpriseArticleFiles(directory: string, prefix = ''): Promise<string[]> {
  let entries;
  try { entries = await readdir(directory, { withFileTypes: true }); }
  catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return [];
    throw error;
  }
  const files: string[] = [];
  for (const entry of entries) {
    const relative = prefix + entry.name;
    if (entry.isDirectory()) files.push(...await listEnterpriseArticleFiles(path.join(directory, entry.name), relative + '/'));
    else if (entry.isFile()) files.push(relative);
    else throw new Error(`企业文章输出包含非普通文件：${relative}`);
  }
  return files;
}

export async function generateEnterpriseArticlesOutput(siteRoot: string, lock: Readonly<EnterpriseArticleSourceLock> = ENTERPRISE_ARTICLE_SOURCE_LOCK) {
  const plan = await planEnterpriseArticles(siteRoot, lock);
  const outputRoot = path.join(siteRoot, 'data', 'enterprise-articles');
  const expected = new Set(['manifest.v1.json']);
  for (const province of plan.provinces) for (const city of province.cities) {
    expected.add(city.indexPath);
    for (let at = 0; at < Math.ceil(city.count / 100); at++) expected.add(path.posix.dirname(city.indexPath) + '/chunk-' + String(at + 1).padStart(3, '0') + '.v1.json');
  }
  const extras = (await listEnterpriseArticleFiles(outputRoot)).filter(filename => !expected.has(filename));
  if (extras.length) throw new Error(`企业文章输出包含旧文件，请先核对归属：${extras.join('、')}`);
  let written = 0;
  let unchanged = 0;
  const write = async (relative: string, content: string) => {
    const filename = path.join(outputRoot, relative);
    let previous: string | null = null;
    try { previous = await readFile(filename, 'utf8'); }
    catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error; }
    if (previous === content) { unchanged++; return; }
    await mkdir(path.dirname(filename), { recursive: true });
    await writeFile(filename, content, 'utf8');
    written++;
  };
  const second = await planEnterpriseArticles(siteRoot, lock, async batch => {
    for (const [relative, content] of enterpriseArticleCityFiles(batch, plan.snapshotId)) await write(relative, content);
  });
  if (JSON.stringify(second) !== JSON.stringify(plan)) throw new Error('生成过程中源数据发生变更，企业文章清单未发布。');
  await write('manifest.v1.json', JSON.stringify(plan) + '\n');
  return { total: plan.total, written, unchanged, snapshotId: plan.snapshotId, contentSha256: plan.contentSha256 };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  generateEnterpriseArticlesOutput(path.resolve(process.argv[2] ?? 'public')).then(result => console.log(JSON.stringify(result)))
    .catch(error => { console.error(error); process.exitCode = 1; });
}
