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
import { sitePath } from '@/lib/site-path';
import { serializeJsonLd } from '@/lib/site-structured-data';
import { SITE_NAME } from '@/lib/site-brand';
import { portalCanonical } from '@/lib/portal-seo';

const kindLabels: Record<EditorialContentKind, string> = {
  knowledge: '科普指南',
  news: '行业资讯',
  product: '机构资料',
};

const emptyEditorialRouteSlug = '_empty';

function safeSourceHref(value: string | null): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.toString() : null;
  } catch {
    return null;
  }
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

  return {
    title: article.title,
    description: article.summary,
    alternates: { canonical: sitePath(editorialArticleHref(article.slug)) },
    openGraph: { type: 'article', title: article.title, description: article.summary },
  };
}

export default async function EditorialArticleDetailPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const article = getPublishedEditorialArticle(slug);
  if (!article) notFound();

  const sourceNumbers = new Map(article.sources.map((source, index) => [source.id, index + 1]));
  const canonicalUrl = portalCanonical(editorialArticleHref(article.slug));
  const articleJsonLd = {
    '@context': 'https://schema.org',
    '@type': 'Article',
    '@id': `${canonicalUrl}#article`,
    headline: article.title,
    description: article.summary,
    inLanguage: 'zh-CN',
    mainEntityOfPage: { '@type': 'WebPage', '@id': canonicalUrl },
    author: article.authorLabel
      ? { '@type': 'Person', name: article.authorLabel }
      : { '@type': 'Organization', name: SITE_NAME },
    publisher: { '@type': 'Organization', name: SITE_NAME, url: portalCanonical('/') },
    articleSection: kindLabels[article.kind],
    ...(article.publishedAt ? { datePublished: article.publishedAt } : {}),
    ...(article.updatedAt ? { dateModified: article.updatedAt } : article.publishedAt ? { dateModified: article.publishedAt } : {}),
    ...(article.tags.length ? { keywords: article.tags.join(', ') } : {}),
    ...(article.sources.some(source => safeSourceHref(source.url))
      ? { citation: article.sources.map(source => safeSourceHref(source.url)).filter((url): url is string => Boolean(url)) }
      : {}),
  };

  return (
    <div className="policy-detail-page">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(articleJsonLd) }} />
      <nav className="policy-breadcrumb" aria-label="面包屑">
        <Link href="/">首页</Link><span aria-hidden="true">/</span>
        <Link href="/zixun/wenzhang/">养老文章</Link><span aria-hidden="true">/</span>
        <strong>{article.title}</strong>
      </nav>
      <header className="policy-detail-head">
        <div className="policy-reading-column">
          <p className="policy-detail-kicker">{kindLabels[article.kind]}</p>
          <h1>{article.title}</h1>
          <p className="policy-detail-summary">{article.summary}</p>
          <dl className="policy-detail-meta">
            {article.authorLabel && <div><dt>整理者</dt><dd>{article.authorLabel}</dd></div>}
            {article.publishedAt && <div><dt>发布日期</dt><dd><time dateTime={article.publishedAt}>{article.publishedAt}</time></dd></div>}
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
