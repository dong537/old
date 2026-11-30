import { sitePath } from './site-path';
import type { EnterpriseArticle, EnterpriseArticleIndex, EnterpriseArticleIndexRecord, EnterpriseArticleManifest } from './enterprise-article-types';

const root = '/data/enterprise-articles/';
const listPath = '/quanguo/zhuti/wenzhang/';
const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const idPattern = /^qcc-n-[a-f0-9]{20}$/;
const indexPathPattern = /^p-[a-f0-9]{12}\/c-[a-f0-9]{12}\/index\.v1\.json$/;
const chunkPattern = /^chunk-\d{3,}\.v1\.json$/;
const codePattern = /^[0-9A-Z]{18}$/;

export interface EnterpriseArticleSearchParams { province?: string; city?: string; q?: string; page?: string | number }

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function count(value: unknown): value is number { return Number.isSafeInteger(value) && (value as number) >= 0; }
function text(value: unknown): value is string { return typeof value === 'string' && value.trim().length > 0; }
function date(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    !Number.isNaN(Date.parse(value + 'T00:00:00Z')) && new Date(value + 'T00:00:00Z').toISOString().slice(0, 10) === value;
}

async function readJson(path: string, signal: AbortSignal, fetcher: typeof fetch): Promise<unknown> {
  const response = await fetcher(sitePath(path), { signal });
  if (!response.ok) throw new Error('企业资料文章读取失败（HTTP ' + response.status + '）。');
  return response.json();
}

export async function loadEnterpriseArticleManifest(signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<EnterpriseArticleManifest> {
  const raw = await readJson(root + 'manifest.v1.json', signal, fetcher);
  if (!object(raw) || raw.schemaVersion !== 1 || !text(raw.snapshotId) || !text(raw.sourceSnapshotId) ||
    !date(raw.exportedAt) || !date(raw.publishedAt) || !date(raw.updatedAt) || raw.exportedAt > raw.updatedAt || raw.publishedAt > raw.updatedAt ||
    !count(raw.sourceRowCount) || !count(raw.total) || !object(raw.excluded) || !count(raw.excluded.missing) || !count(raw.excluded.invalid) ||
    raw.total + raw.excluded.missing + raw.excluded.invalid !== raw.sourceRowCount || raw.chunkSize !== 100 ||
    typeof raw.contentSha256 !== 'string' || !/^[a-f0-9]{64}$/.test(raw.contentSha256) ||
    !Array.isArray(raw.sourceFiles) || !Array.isArray(raw.provinces) || raw.sourceFiles.length === 0 || raw.provinces.length === 0) {
    throw new Error('企业资料文章清单格式无效。');
  }
  const sources = raw.sourceFiles;
  const provinces = raw.provinces;
  if (!sources.every(source => object(source) && text(source.id) && text(source.filename) &&
    source.filename.endsWith('.xlsx') && !/[\\/]/.test(source.filename) && typeof source.sha256 === 'string' &&
    /^[a-f0-9]{64}$/.test(source.sha256) && count(source.rowCount)) ||
    new Set(sources.map(source => source.id)).size !== sources.length ||
    sources.reduce((sum, source) => sum + source.rowCount, 0) !== raw.sourceRowCount ||
    !provinces.every(province => object(province) && text(province.slug) && slugPattern.test(province.slug) && text(province.name) && count(province.count) &&
      Array.isArray(province.cities) && province.cities.every(city => object(city) && text(city.slug) && slugPattern.test(city.slug) &&
        text(city.name) && count(city.count) && typeof city.indexPath === 'string' && indexPathPattern.test(city.indexPath) &&
        city.indexPath === province.slug + '/' + city.slug + '/index.v1.json') &&
      new Set(province.cities.map(city => city.slug)).size === province.cities.length &&
      province.cities.reduce((sum, city) => sum + city.count, 0) === province.count) ||
    new Set(provinces.map(province => province.slug)).size !== provinces.length ||
    provinces.reduce((sum, province) => sum + province.count, 0) !== raw.total) {
    throw new Error('企业资料文章清单来源或地区计数不一致。');
  }
  return raw as unknown as EnterpriseArticleManifest;
}

export function findEnterpriseArticleCity(manifest: EnterpriseArticleManifest, provinceSlug: string, citySlug: string) {
  if (!slugPattern.test(provinceSlug) || !slugPattern.test(citySlug)) return null;
  const province = manifest.provinces.find(item => item.slug === provinceSlug);
  const city = province?.cities.find(item => item.slug === citySlug);
  return province && city ? { province, city } : null;
}

function validIndexRecord(raw: unknown, manifest: EnterpriseArticleManifest): raw is EnterpriseArticleIndexRecord {
  if (!object(raw) || typeof raw.id !== 'string' || !idPattern.test(raw.id) || !text(raw.name) || !text(raw.title) || !text(raw.summary) ||
    typeof raw.creditCode !== 'string' || !codePattern.test(raw.creditCode) || !text(raw.sourceId) ||
    !Number.isSafeInteger(raw.rowNumber) || (raw.rowNumber as number) < 3 || typeof raw.chunk !== 'string' || !chunkPattern.test(raw.chunk)) return false;
  const source = manifest.sourceFiles.find(item => item.id === raw.sourceId);
  return Boolean(source && (raw.rowNumber as number) <= source.rowCount + 2);
}

export async function loadEnterpriseArticleIndex(manifest: EnterpriseArticleManifest, provinceSlug: string, citySlug: string,
  signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<EnterpriseArticleIndex> {
  const location = findEnterpriseArticleCity(manifest, provinceSlug, citySlug);
  if (!location || !indexPathPattern.test(location.city.indexPath)) throw new Error('企业资料文章地区参数无效。');
  const raw = await readJson(root + location.city.indexPath, signal, fetcher);
  if (!object(raw) || raw.schemaVersion !== 1 || !Array.isArray(raw.records)) throw new Error('企业资料文章索引格式无效。');
  if (raw.snapshotId !== manifest.snapshotId) throw new Error('企业资料文章索引快照不一致。');
  if (raw.provinceSlug !== provinceSlug || raw.citySlug !== citySlug) throw new Error('企业资料文章索引地区不一致。');
  if (raw.records.length !== location.city.count || !raw.records.every(record => validIndexRecord(record, manifest)) ||
    new Set(raw.records.map(record => record.id)).size !== raw.records.length) throw new Error('企业资料文章索引记录不一致。');
  return raw as unknown as EnterpriseArticleIndex;
}

function validArticle(raw: unknown, manifest: EnterpriseArticleManifest, index: EnterpriseArticleIndex): raw is EnterpriseArticle {
  if (!object(raw) || !text(raw.id) || !text(raw.name) || !text(raw.creditCode) || !text(raw.title) || !text(raw.summary) ||
    !text(raw.province) || !text(raw.city) || !(raw.district === null || typeof raw.district === 'string') ||
    !(raw.registrationStatus === null || typeof raw.registrationStatus === 'string') || raw.authorLabel !== '本站资料整理' ||
    !date(raw.publishedAt) || !date(raw.updatedAt) || !date(raw.evidenceAsOf) ||
    raw.publishedAt > raw.updatedAt || raw.evidenceAsOf > raw.updatedAt || raw.sourceSnapshotId !== manifest.sourceSnapshotId ||
    raw.publishedAt !== manifest.publishedAt || raw.updatedAt !== manifest.updatedAt || raw.evidenceAsOf !== manifest.exportedAt ||
    !Array.isArray(raw.sections) || raw.sections.length === 0 || !raw.sections.every(section => object(section) &&
      text(section.heading) && Array.isArray(section.paragraphs) && section.paragraphs.length > 0 && section.paragraphs.every(text)) ||
    !object(raw.source)) return false;
  const located = index.records.find(record => record.id === raw.id);
  const articleSource = raw.source;
  const source = manifest.sourceFiles.find(item => item.id === articleSource.sourceId);
  const location = findEnterpriseArticleCity(manifest, index.provinceSlug, index.citySlug);
  return Boolean(located && source && location && raw.name === located.name && raw.creditCode === located.creditCode &&
    raw.title === located.title && raw.summary === located.summary && raw.province === location.province.name && raw.city === location.city.name &&
    articleSource.sourceId === located.sourceId && articleSource.rowNumber === located.rowNumber && articleSource.filename === source.filename && articleSource.sha256 === source.sha256);
}

export async function loadEnterpriseArticle(manifest: EnterpriseArticleManifest, index: EnterpriseArticleIndex, id: string,
  signal: AbortSignal, fetcher: typeof fetch = fetch): Promise<EnterpriseArticle | null> {
  if (!idPattern.test(id)) return null;
  const location = findEnterpriseArticleCity(manifest, index.provinceSlug, index.citySlug);
  if (!location || index.snapshotId !== manifest.snapshotId) throw new Error('企业资料文章索引与快照不一致。');
  const located = index.records.find(record => record.id === id);
  if (!located) return null;
  if (!chunkPattern.test(located.chunk)) throw new Error('企业资料文章分块路径无效。');
  const prefix = location.city.indexPath.slice(0, -'index.v1.json'.length);
  const raw = await readJson(root + prefix + located.chunk, signal, fetcher);
  if (!object(raw) || raw.schemaVersion !== 1 || raw.snapshotId !== manifest.snapshotId ||
    raw.provinceSlug !== index.provinceSlug || raw.citySlug !== index.citySlug || !Array.isArray(raw.records) ||
    raw.records.length === 0 || raw.records.length > manifest.chunkSize ||
    !raw.records.every(record => validArticle(record, manifest, index)) ||
    new Set(raw.records.map(record => record.id)).size !== raw.records.length ||
    raw.records.some(record => index.records.find(item => item.id === record.id)?.chunk !== located.chunk)) {
    throw new Error('企业资料文章分块与来源或索引不一致。');
  }
  const article = raw.records.find(record => record.id === id) as EnterpriseArticle | undefined;
  if (!article) throw new Error('企业资料文章分块缺少索引记录。');
  return article;
}

export function enterpriseArticleListHref(params: EnterpriseArticleSearchParams = {}): string {
  const query = new URLSearchParams();
  if (params.province && slugPattern.test(params.province)) query.set('province', params.province);
  if (params.city && params.province && slugPattern.test(params.city)) query.set('city', params.city);
  if (params.q) query.set('q', [...params.q.trim()].slice(0, 80).join(''));
  if (Number.isSafeInteger(Number(params.page)) && Number(params.page) > 1) query.set('page', String(params.page));
  return listPath + (query.size ? '?' + query : '');
}

export function safeEnterpriseArticleReturnPath(from: string | null): string {
  if (!from || from.length > 768 || !/^\/quanguo\/zhuti\/wenzhang\/(?:\?[^#\r\n]*)?$/.test(from)) return listPath;
  const query = from.slice(listPath.length);
  if (!query) return listPath;
  const params = new URLSearchParams(query.slice(1));
  const seen = new Set<string>();
  for (const [key, value] of params) {
    if (!['province', 'city', 'q', 'page'].includes(key) || seen.has(key) ||
      ((key === 'province' || key === 'city') && !slugPattern.test(value)) ||
      (key === 'q' && [...value].length > 80) ||
      (key === 'page' && (!/^[1-9]\d*$/.test(value) || !Number.isSafeInteger(Number(value))))) return listPath;
    seen.add(key);
  }
  return from;
}

export function enterpriseArticleHref(province: string, city: string, id: string, from?: string): string {
  if (!slugPattern.test(province) || !slugPattern.test(city) || !idPattern.test(id)) throw new Error('企业资料文章路由参数无效。');
  const query = new URLSearchParams({ province, city, id });
  if (from) query.set('from', safeEnterpriseArticleReturnPath(from));
  return listPath + 'detail/?' + query;
}

export function searchEnterpriseArticles(index: EnterpriseArticleIndex, params: Pick<EnterpriseArticleSearchParams, 'q' | 'page'>) {
  const issues: string[] = [];
  const q = [...(params.q ?? '').trim().replace(/\s+/gu, ' ')].slice(0, 80).join('');
  const terms = q.toLocaleLowerCase('zh-CN').split(' ').filter(Boolean);
  const records = index.records.filter(record => terms.every(term => record.name.toLocaleLowerCase('zh-CN').includes(term)));
  const pageCount = Math.max(1, Math.ceil(records.length / 20));
  const requested = String(params.page ?? '1');
  let page = /^[1-9]\d*$/.test(requested) && Number.isSafeInteger(Number(requested)) ? Number(requested) : 1;
  if (page !== Number(requested)) issues.push('页码无效，已返回第 1 页。');
  if (page > pageCount) { page = pageCount; issues.push('页码超出结果范围，已显示第 ' + pageCount + ' 页。'); }
  return { items: records.slice((page - 1) * 20, page * 20), total: records.length, page, pageCount, q, issues };
}
