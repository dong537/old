import { createHash } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';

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

export const editorialArticleDirectoryByKind: Record<EditorialContentKind, string> = {
  product: 'merchant',
  knowledge: 'science',
  news: 'consultation',
};

export const editorialArticleKindByDirectory: Record<string, EditorialContentKind> = Object.fromEntries(
  Object.entries(editorialArticleDirectoryByKind).map(([kind, directory]) => [directory, kind]),
) as Record<string, EditorialContentKind>;

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function text(value: unknown): string {
  if (typeof value === 'string') return value.trim();
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  return '';
}

function nullableText(value: unknown): string | null {
  const result = text(value);
  return result || null;
}

function safeSlug(value: string, fallback: string): string {
  const cleaned = value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 100).replace(/-+$/g, '');
  return slugPattern.test(cleaned) ? cleaned : fallback;
}

export function inferEditorialArticleKind(value: unknown, fallbackText = ''): EditorialContentKind {
  const data = record(value);
  const explicitKind = text(data.kind);
  if (explicitKind === 'knowledge' || explicitKind === 'science') return 'knowledge';
  if (explicitKind === 'news' || explicitKind === 'consultation') return 'news';
  if (explicitKind === 'product' || explicitKind === 'merchant') return 'product';

  const content = [data.kind, data.title, data.summary, data.description, data.body, data.content, data.text, fallbackText]
    .map(text).join('\n');
  const declaredKind = content.match(/(?:kind|栏目|分类|类型)\s*[:：=]\s*(product|merchant|knowledge|science|news|consultation|商家|机构|科普|咨询|资讯)/iu)?.[1]?.toLowerCase();
  if (declaredKind === 'product' || declaredKind === 'merchant' || declaredKind === '商家' || declaredKind === '机构') return 'product';
  if (declaredKind === 'knowledge' || declaredKind === 'science' || declaredKind === '科普') return 'knowledge';
  if (declaredKind === 'news' || declaredKind === 'consultation' || declaredKind === '咨询' || declaredKind === '资讯') return 'news';
  if (/商家|机构介绍|养老院|养老机构|护理院|服务机构|机构服务|入住咨询|商户|机构收费/u.test(content)) return 'product';
  if (/科普|知识|照护指南|护理指南|怎么做|如何照护|康复方法|营养知识/u.test(content)) return 'knowledge';
  return 'news';
}

function plainTextSections(body: string): EditorialSection[] {
  const sections: EditorialSection[] = [];
  let heading = '正文';
  let paragraphs: EditorialParagraph[] = [];
  const flush = () => {
    if (paragraphs.length) sections.push({ heading, paragraphs });
    paragraphs = [];
  };

  for (const line of body.replace(/\r\n?/g, '\n').split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const markdownHeading = trimmed.match(/^#{1,6}\s+(.+)$/u);
    if (markdownHeading) {
      flush();
      heading = markdownHeading[1].trim();
    } else {
      paragraphs.push({ text: trimmed.replace(/^[-*+]\s+/u, ''), sourceIds: [] });
    }
  }
  flush();
  return sections;
}

function normalizeSections(value: unknown, body: string): EditorialSection[] {
  if (!Array.isArray(value)) return plainTextSections(body);
  const sections: EditorialSection[] = [];
  for (const rawSection of value) {
    const section = record(rawSection);
    const rawParagraphs = Array.isArray(section.paragraphs) ? section.paragraphs : [];
    const paragraphs = rawParagraphs.map(rawParagraph => {
      const paragraph = record(rawParagraph);
      const paragraphText = text(typeof rawParagraph === 'string' ? rawParagraph : paragraph.text);
      const sourceIds = Array.isArray(paragraph.sourceIds) ? paragraph.sourceIds.map(text).filter(Boolean) : [];
      return { text: paragraphText, sourceIds };
    }).filter(paragraph => paragraph.text);
    if (paragraphs.length) sections.push({ heading: text(section.heading) || '正文', paragraphs });
  }
  return sections.length ? sections : plainTextSections(body);
}

function normalizeSources(value: unknown): EditorialSource[] {
  if (!Array.isArray(value)) return [];
  return value.map((rawSource, index) => {
    const source = record(rawSource);
    const sourceType = text(source.type);
    const type: EditorialSourceType = sourceType === 'official' || sourceType === 'platform_organized'
      ? sourceType : 'reference';
    return {
      id: safeSlug(text(source.id), 'source-' + (index + 1)),
      title: text(source.title) || '资料来源 ' + (index + 1),
      type,
      url: nullableText(source.url),
      observedAt: nullableText(source.observedAt),
      referenceFileName: nullableText(source.referenceFileName),
    };
  });
}

function parseArticle(raw: string, filename: string, category?: EditorialContentKind): EditorialArticle {
  let value: unknown;
  try {
    value = JSON.parse(raw) as unknown;
  } catch {
    value = { title: '', body: raw };
  }

  const data = record(value);
  const rawBody = text(data.body) || text(data.content) || text(data.text) || text(data.markdown);
  const sourceName = path.basename(filename, path.extname(filename));
  const fallbackSlug = 'article-' + createHash('sha256').update(path.resolve(filename)).digest('hex').slice(0, 12);
  const slug = safeSlug(text(data.slug) || text(data.id) || sourceName, fallbackSlug);
  const markdownTitle = rawBody.match(/^\s*#\s+(.+)$/mu)?.[1]?.trim() ?? '';
  const title = text(data.title) || text(data.headline) || markdownTitle || sourceName || '未命名文章';
  const sections = normalizeSections(data.sections, rawBody);
  const firstParagraph = sections.flatMap(section => section.paragraphs).find(paragraph => paragraph.text)?.text ?? '';
  const kind = category ?? inferEditorialArticleKind(data, rawBody);
  const tags = Array.isArray(data.tags) ? data.tags.map(text).filter(Boolean) : typeof data.tags === 'string' ? data.tags.split(/[,，、]/u).map(text).filter(Boolean) : [];
  // A missing status keeps the direct-upload path permissive. An explicit draft
  // remains a draft so it cannot become an indexable page by accident.
  const status: EditorialContentStatus = text(data.status) === 'draft' ? 'draft' : 'published';
  return {
    schemaVersion: 1,
    id: safeSlug(text(data.id), slug),
    slug,
    kind,
    status,
    title,
    summary: text(data.summary) || text(data.description) || firstParagraph.slice(0, 240),
    authorLabel: nullableText(data.authorLabel) ?? nullableText(data.author),
    publishedAt: nullableText(data.publishedAt) ?? nullableText(data.date),
    updatedAt: nullableText(data.updatedAt),
    evidenceAsOf: nullableText(data.evidenceAsOf),
    region: nullableText(data.region) ?? nullableText(data.city),
    institutionId: nullableText(data.institutionId) ?? nullableText(data.institution_id),
    tags,
    sections,
    sources: normalizeSources(data.sources),
  };
}

function loadArticles(root = defaultRoot): EditorialArticle[] {
  if (!existsSync(root)) return [];
  if (!lstatSync(root).isDirectory() || lstatSync(root).isSymbolicLink()) throw new Error('内容目录不是普通目录：' + root);
  const articles: EditorialArticle[] = [];
  const usedSlugs = new Set<string>();
  const usedIds = new Set<string>();

  function walk(directory: string, category?: EditorialContentKind): void {
    for (const entry of readdirSync(directory, { withFileTypes: true }).sort((left, right) => left.name.localeCompare(right.name))) {
      const filename = path.join(directory, entry.name);
      if (entry.isSymbolicLink()) continue;
      if (entry.isDirectory()) {
        if (!category) {
          const childCategory = editorialArticleKindByDirectory[entry.name];
          if (childCategory) walk(filename, childCategory);
        }
        continue;
      }
      if (!entry.isFile() || entry.name.toLowerCase() === 'readme.md' || !/\.(?:json|md|markdown|txt)$/iu.test(entry.name)) continue;
      const article = parseArticle(readFileSync(filename, 'utf8'), filename, category);
      const baseSlug = article.slug;
      let suffix = 2;
      while (usedSlugs.has(article.slug) || usedIds.has(article.id)) {
        article.slug = baseSlug + '-' + suffix;
        article.id = article.slug;
        suffix += 1;
      }
      usedSlugs.add(article.slug);
      usedIds.add(article.id);
      articles.push(article);
    }
  }

  walk(root);
  articles.sort((left, right) => (right.publishedAt ?? '').localeCompare(left.publishedAt ?? '') || left.id.localeCompare(right.id));
  return articles;
}

export function listPublishedEditorialArticles(root?: string): EditorialArticleSummary[] {
  return loadArticles(root).filter(article => article.status === 'published').map(({ id, slug, kind, title, summary, publishedAt, updatedAt, region, institutionId, tags }) =>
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
