import { existsSync, lstatSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { mcaCatalogLoader } from './mca-catalog-static';

export type EditorialContentKind = 'knowledge' | 'news' | 'product';
export type EditorialContentStatus = 'draft' | 'published';
export type EditorialSourceType = 'official' | 'reference' | 'platform_organized';

export interface EditorialSource {
  id: string;
  title: string;
  type: EditorialSourceType;
  url: string | null;
  observedAt: string | null;
  referenceFileName: string | null;
}

export interface EditorialParagraph {
  text: string;
  sourceIds: string[];
}

export interface EditorialSection {
  heading: string;
  paragraphs: EditorialParagraph[];
}

export interface EditorialArticle {
  schemaVersion: 1;
  id: string;
  slug: string;
  kind: EditorialContentKind;
  status: EditorialContentStatus;
  title: string;
  summary: string;
  authorLabel: string | null;
  publishedAt: string | null;
  updatedAt: string | null;
  evidenceAsOf: string | null;
  region: string | null;
  institutionId: string | null;
  tags: string[];
  sections: EditorialSection[];
  sources: EditorialSource[];
}

export type EditorialArticleSummary = Pick<EditorialArticle,
  'id' | 'slug' | 'kind' | 'title' | 'summary' | 'publishedAt' | 'updatedAt' | 'region' | 'institutionId' | 'tags'>;

export interface EditorialArticlePath { slug: string }

const defaultRoot = path.join(process.cwd(), 'content', 'editorial-articles');
const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const isoDatePattern = /^\d{4}-\d{2}-\d{2}$/;
const articleFields = ['schemaVersion', 'id', 'slug', 'kind', 'status', 'title', 'summary', 'authorLabel',
  'publishedAt', 'updatedAt', 'evidenceAsOf', 'region', 'institutionId', 'tags', 'sections', 'sources'];

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function exactFields(value: Record<string, unknown>, fields: readonly string[], where: string): void {
  const actual = Object.keys(value).sort();
  const expected = [...fields].sort();
  if (actual.length !== expected.length || actual.some((key, index) => key !== expected[index])) {
    throw new Error('内容字段不匹配：' + where);
  }
}

function requiredText(value: unknown, where: string, published: boolean): asserts value is string {
  if (typeof value !== 'string' || (published && !value.trim())) throw new Error('内容文本无效：' + where);
  if (published && /\b(?:TODO|TBD|FIXME|PLACEHOLDER|LOREM IPSUM)\b|待补(?:充|全|写)?|待填写|此处填写|待核验/i.test(value)) {
    throw new Error('已发布内容仍含待审核标记：' + where);
  }
}

function nullableDate(value: unknown, where: string, published: boolean): asserts value is string | null {
  if (value === null && !published) return;
  if (typeof value !== 'string' || !isoDatePattern.test(value) ||
    Number.isNaN(Date.parse(value + 'T00:00:00Z')) || new Date(value + 'T00:00:00Z').toISOString().slice(0, 10) !== value) {
    throw new Error('内容日期无效：' + where);
  }
}

function validateArticle(value: unknown, filename: string): EditorialArticle {
  if (!object(value)) throw new Error('内容 JSON 顶层结构无效：' + filename);
  exactFields(value, articleFields, filename);
  if (value.schemaVersion !== 1 || typeof value.id !== 'string' || !slugPattern.test(value.id) ||
    typeof value.slug !== 'string' || !slugPattern.test(value.slug) ||
    !['knowledge', 'news', 'product'].includes(String(value.kind)) ||
    !['draft', 'published'].includes(String(value.status))) {
    throw new Error('内容版本、标识、分类或状态无效：' + filename);
  }

  const published = value.status === 'published';
  for (const key of ['title', 'summary'] as const) requiredText(value[key], filename + ' ' + key, published);
  if (value.authorLabel !== null) requiredText(value.authorLabel, filename + ' authorLabel', published);
  for (const key of ['publishedAt', 'updatedAt', 'evidenceAsOf'] as const) nullableDate(value[key], filename + ' ' + key, published);
  if ((value.region !== null && typeof value.region !== 'string') ||
    (value.institutionId !== null && typeof value.institutionId !== 'string')) throw new Error('内容地区或机构关联无效：' + filename);
  if (value.institutionId !== null && !mcaCatalogLoader.getRecord(value.institutionId)?.detailPath) {
    throw new Error('内容关联的机构缺少公开详情：' + filename);
  }
  if (value.kind === 'product' && published && value.institutionId === null) {
    throw new Error('已发布的机构产品文章必须关联稳定机构 ID：' + filename);
  }
  const publishedAt = value.publishedAt;
  const updatedAt = value.updatedAt;
  const evidenceAsOf = value.evidenceAsOf;
  if (published && (value.authorLabel === null || typeof publishedAt !== 'string' || typeof updatedAt !== 'string' ||
    publishedAt > updatedAt || typeof evidenceAsOf !== 'string' || evidenceAsOf > updatedAt)) {
    throw new Error('已发布内容缺少作者、资料时点或有效发布日期：' + filename);
  }
  if (!Array.isArray(value.tags) || !value.tags.every(tag => typeof tag === 'string' && tag.trim())) {
    throw new Error('内容标签无效：' + filename);
  }
  if (!Array.isArray(value.sections) || (published && value.sections.length === 0)) throw new Error('内容正文缺失：' + filename);
  if (!Array.isArray(value.sources)) throw new Error('内容来源列表无效：' + filename);

  const sourceIds = new Set<string>();
  for (const source of value.sources) {
    if (!object(source)) throw new Error('内容来源结构无效：' + filename);
    exactFields(source, ['id', 'title', 'type', 'url', 'observedAt', 'referenceFileName'], filename + ' source');
    if (typeof source.id !== 'string' || !slugPattern.test(source.id) || sourceIds.has(source.id) ||
      !['official', 'reference', 'platform_organized'].includes(String(source.type))) {
      throw new Error('内容来源标识或类型无效：' + filename);
    }
    sourceIds.add(source.id);
    requiredText(source.title, filename + ' source title', published);
    nullableDate(source.observedAt, filename + ' source observedAt', published);
    if (source.referenceFileName !== null && (typeof source.referenceFileName !== 'string' ||
      /[\\/:]|\.\./.test(source.referenceFileName) || !source.referenceFileName.trim())) {
      throw new Error('内容参考文件名无效：' + filename);
    }
    if (source.url !== null && typeof source.url !== 'string') throw new Error('内容来源链接无效：' + filename);
    if (source.url !== null) {
      let url: URL;
      try { url = new URL(source.url); } catch { throw new Error('内容来源必须使用 HTTPS 链接：' + filename); }
      if (url.protocol !== 'https:' || !url.hostname || url.username || url.password) {
        throw new Error('内容来源必须使用 HTTPS 链接：' + filename);
      }
    }
    if (published) {
      if (typeof source.url !== 'string') throw new Error('已发布内容来源必须提供 HTTPS 链接：' + filename);
      if (source.observedAt === null || source.observedAt > (value.updatedAt as string)) {
        throw new Error('已发布内容来源链接或日期无效：' + filename);
      }
    }
  }

  for (const section of value.sections) {
    if (!object(section)) throw new Error('内容小节结构无效：' + filename);
    exactFields(section, ['heading', 'paragraphs'], filename + ' section');
    requiredText(section.heading, filename + ' section heading', published);
    if (!Array.isArray(section.paragraphs) || (published && section.paragraphs.length === 0)) {
      throw new Error('内容段落缺失：' + filename);
    }
    for (const paragraph of section.paragraphs) {
      if (!object(paragraph)) throw new Error('内容段落结构无效：' + filename);
      exactFields(paragraph, ['text', 'sourceIds'], filename + ' paragraph');
      requiredText(paragraph.text, filename + ' paragraph text', published);
      if (!Array.isArray(paragraph.sourceIds) || !paragraph.sourceIds.every(id => typeof id === 'string') ||
        (published && (paragraph.sourceIds.length === 0 || paragraph.sourceIds.some(id => !sourceIds.has(id))))) {
        throw new Error('内容段落引用了无效来源：' + filename);
      }
    }
  }
  return value as unknown as EditorialArticle;
}

function loadArticles(root = defaultRoot): EditorialArticle[] {
  if (!existsSync(root)) return [];
  if (!lstatSync(root).isDirectory()) throw new Error('内容目录不是普通目录：' + root);
  const articles: EditorialArticle[] = [];
  const ids = new Set<string>();
  const slugs = new Set<string>();
  for (const entry of readdirSync(root, { withFileTypes: true }).sort((left, right) => left.name.localeCompare(right.name))) {
    if (!entry.name.endsWith('.json')) continue;
    if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('内容文件不是普通 JSON 文件：' + entry.name);
    const filename = path.join(root, entry.name);
    let value: unknown;
    try { value = JSON.parse(readFileSync(filename, 'utf8')) as unknown; }
    catch (error) { throw new Error('内容 JSON 无法读取：' + filename, { cause: error }); }
    const article = validateArticle(value, filename);
    if (ids.has(article.id) || slugs.has(article.slug)) throw new Error('内容标识或路由重复：' + article.id + '/' + article.slug);
    ids.add(article.id);
    slugs.add(article.slug);
    articles.push(article);
  }
  articles.sort((left, right) => (right.publishedAt ?? '').localeCompare(left.publishedAt ?? '') || left.id.localeCompare(right.id));
  return articles;
}

export function listPublishedEditorialArticles(root?: string): EditorialArticleSummary[] {
  return loadArticles(root).filter(article => article.status === 'published').map(({ id, slug, kind, title, summary,
    publishedAt, updatedAt, region, institutionId, tags }) =>
    ({ id, slug, kind, title, summary, publishedAt, updatedAt, region, institutionId, tags }));
}

export function listPublishedEditorialArticlesForInstitution(institutionId: string, root?: string): EditorialArticleSummary[] {
  return listPublishedEditorialArticles(root).filter(article => article.institutionId === institutionId);
}

export function getPublishedEditorialArticle(slug: string, root?: string): EditorialArticle | null {
  return loadArticles(root).find(article => article.status === 'published' && article.slug === slug) ?? null;
}

export function listPublishedEditorialArticlePaths(root?: string): EditorialArticlePath[] {
  return loadArticles(root).filter(article => article.status === 'published').map(article => ({ slug: article.slug }));
}

export function editorialArticleHref(slug: string): string {
  if (!slugPattern.test(slug)) throw new Error('内容文章路由参数无效');
  return '/zixun/wenzhang/' + slug + '/';
}
