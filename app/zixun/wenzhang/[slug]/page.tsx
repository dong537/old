import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import {
  editorialArticleHref,
  getPublishedEditorialArticle,
  listPublishedEditorialArticlePaths,
  type EditorialContentKind,
} from '@/lib/editorial-content';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { organizationSchema, serializeJsonLd } from '@/lib/site-structured-data';
import { SITE_NAME } from '@/lib/site-brand';
import { portalCanonical, portalPageSchema } from '@/lib/portal-seo';

const kindLabels: Record<EditorialContentKind, string> = {
  knowledge: '科普指南',
  news: '行业资讯',
  product: '机构资料',
};

const emptyEditorialRouteSlug = '_empty';
const articleDirectory = { title: '养老文章', path: '/zixun/wenzhang/' };

function safeSourceHref(value: string | null): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.toString() : null;
  } catch {
    return null;
  }
}

function articleDateTime(value: string | null): string | undefined {
  if (!value || !/^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$/i.test(value)) return;
  const date = value.slice(0, 10);
  const midnight = new Date(`${date}T00:00:00Z`);
  if (!Number.isFinite(Date.parse(value)) || !Number.isFinite(midnight.getTime()) || midnight.toISOString().slice(0, 10) !== date) return;
  return value;
}

export const dynamicParams = false;

export function generateStaticParams(): Array<{ slug: string }> {
  const publishedPaths = listPublishedEditorialArticlePaths();
  return publishedPaths.length > 0 ? publishedPaths : [{ slug: emptyEditorialRouteSlug }];
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const article = getPublishedEditorialArticle(slug);
  if (!article) return { title: '文章不存在', robots: { index: false, follow: false } };

  const canonical = portalCanonical(editorialArticleHref(article.slug));
  const shareImage = portalCanonical('/images/eldercare-share.jpg');
  return {
    title: article.title,
    description: article.summary,
    alternates: { canonical },
    openGraph: {
      type: 'article',
      url: canonical,
      title: article.title,
      description: article.summary,
      images: [{ url: shareImage, width: 1200, height: 630, alt: '养老信源平台分享图' }],
    },
    twitter: {
      card: 'summary_large_image',
      title: article.title,
      description: article.summary,
      images: [shareImage],
    },
  };
}

export default async function EditorialArticleDetailPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const article = getPublishedEditorialArticle(slug);
  if (!article) notFound();

  const sourceNumbers = new Map(article.sources.map((source, index) => [source.id, index + 1]));
  const path = editorialArticleHref(article.slug);
  const canonicalUrl = portalCanonical(path);
  const publishedAt = articleDateTime(article.publishedAt);
  const updatedAt = articleDateTime(article.updatedAt);
  const dateModified = updatedAt && (!publishedAt || Date.parse(updatedAt) >= Date.parse(publishedAt)) ? updatedAt : undefined;
  const citation = article.sources.map(source => safeSourceHref(source.url)).filter((url): url is string => url !== null);
  const publisher = { '@id': organizationSchema()['@id'] };
  const pageSchema = portalPageSchema({ path, title: article.title, description: article.summary, section: articleDirectory });
  const articleSchema = {
    '@type': 'Article',
    '@id': `${canonicalUrl}#article`,
    headline: article.title,
    description: article.summary,
    inLanguage: 'zh-CN',
    mainEntityOfPage: { '@id': `${canonicalUrl}#webpage` },
    ...(article.authorLabel === `${SITE_NAME}编辑整理` ? { author: publisher } : {}),
    publisher,
    articleSection: kindLabels[article.kind],
    ...(publishedAt ? { datePublished: publishedAt } : {}),
    ...(dateModified ? { dateModified } : {}),
    ...(article.tags.length ? { keywords: article.tags.join(', ') } : {}),
    ...(citation.length ? { citation } : {}),
  };
  const structuredData = { ...pageSchema, '@graph': [...pageSchema['@graph'], articleSchema] };

  return (
    <div className="policy-detail-page">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(structuredData) }} />
      <nav className="policy-breadcrumb" aria-label="面包屑">
        <Link href="/">首页</Link><span aria-hidden="true">/</span>
        <Link href={articleDirectory.path}>{articleDirectory.title}</Link><span aria-hidden="true">/</span>
        <strong>{article.title}</strong>
      </nav>
      <header className="policy-detail-head">
        <div className="policy-reading-column">
          <p className="policy-detail-kicker">{kindLabels[article.kind]}</p>
          <h1>{article.title}</h1>
          <p className="policy-detail-summary">{article.summary}</p>
          <dl className="policy-detail-meta">
            {article.authorLabel && <div><dt>整理者</dt><dd>{article.authorLabel}</dd></div>}
            {article.publishedAt && <div><dt>发布日期</dt><dd>{publishedAt ? <time dateTime={publishedAt}>{publishedAt}</time> : article.publishedAt}</dd></div>}
            {dateModified && dateModified !== publishedAt && <div><dt>更新日期</dt><dd><time dateTime={dateModified}>{dateModified}</time></dd></div>}
            {article.evidenceAsOf && <div><dt>资料时点</dt><dd><time dateTime={article.evidenceAsOf}>{article.evidenceAsOf}</time></dd></div>}
            {article.region && <div><dt>涉及地区</dt><dd>{article.region}</dd></div>}
          </dl>
          {article.institutionId && <nav className="policy-detail-actions" aria-label="关联机构">
            <Link href={mcaPublicDetailHref(article.institutionId)}>查看关联机构资料</Link>
          </nav>}
        </div>
      </header>
      <div className="policy-detail-layout policy-reading-column">
        <article className="policy-article">
          {article.sections.map((section, sectionIndex) => (
            <section key={section.heading + '-' + sectionIndex}>
              <h2>{section.heading}</h2>
              {section.paragraphs.map((paragraph, paragraphIndex) => (
                <p key={sectionIndex + '-' + paragraphIndex}>
                  {paragraph.text}
                  {paragraph.sourceIds.map((sourceId) => {
                    const sourceNumber = sourceNumbers.get(sourceId);
                    return sourceNumber === undefined ? null : (
                      <sup key={sourceId}><a href={'#editorial-source-' + sourceId} aria-label={'来源 ' + sourceNumber}>[{sourceNumber}]</a></sup>
                    );
                  })}
                </p>
              ))}
            </section>
          ))}
          {article.sources.length > 0 && <section className="policy-detail-source" aria-labelledby="editorial-sources-title">
            <h2 id="editorial-sources-title">资料来源</h2>
            <ol>
              {article.sources.map((source, index) => {
                const sourceHref = safeSourceHref(source.url);
                return <li id={'editorial-source-' + source.id} key={source.id}>
                  <span>[{index + 1}] </span>
                  {sourceHref
                    ? <a href={sourceHref} target="_blank" rel="noopener noreferrer">{source.title}</a>
                    : <span>{source.title}</span>}
                  <span> · {source.type === 'official' ? '官方来源' : source.type === 'reference' ? '参考资料' : '平台整理'}</span>
                  {source.observedAt && <time dateTime={source.observedAt}> · 资料日期 {source.observedAt}</time>}
                </li>;
              })}
            </ol>
          </section>}
          <nav className="policy-related" aria-label="文章导航">
            <h2>继续阅读</h2>
            <ol><li><Link href="/zixun/wenzhang/">返回养老文章目录</Link></li></ol>
          </nav>
        </article>
      </div>
    </div>
  );
}
