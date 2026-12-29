import type { Metadata } from 'next';
import Link from 'next/link';
import { editorialArticleHref, listPublishedEditorialArticles, type EditorialContentKind } from '@/lib/editorial-content';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { sitePath } from '@/lib/site-path';

const kindLabels: Record<EditorialContentKind, string> = {
  knowledge: '科普指南',
  news: '行业资讯',
  product: '机构资料',
};

export function generateMetadata(): Metadata {
  const hasArticles = listPublishedEditorialArticles().length > 0;
  return {
    title: '养老文章 · 科普指南、行业资讯与机构资料',
    description: '阅读同事上传的养老服务科普、行业资讯和机构资料文章。',
    alternates: { canonical: sitePath('/zixun/wenzhang/') },
    ...(hasArticles ? {} : { robots: { index: false, follow: true } }),
  };
}

export default function EditorialArticleDirectoryPage() {
  const articles = listPublishedEditorialArticles();

  return (
    <div className="policy-page">
      <nav className="policy-breadcrumb" aria-label="面包屑">
        <Link href="/">首页</Link><span aria-hidden="true">/</span>
        <strong>养老文章</strong>
      </nav>
      <header className="policy-page-head">
        <div>
          <p>科普指南、行业资讯与机构资料</p>
          <h1>养老文章</h1>
          <span>同事提交的文章会自动按栏目归档并展示。</span>
        </div>
        <div className="flex flex-wrap items-center gap-4"><Link href="/zixun/tougao/">投稿前查找机构</Link><Link href="/zhengce/?type=all">查阅官方政策快照</Link></div>
      </header>
      <div className="policy-shell policy-page-body">
        <section className="policy-directory-results" aria-labelledby="editorial-results-title">
          <header className="policy-results-head">
            <div><p>已发布内容</p><h2 id="editorial-results-title">文章目录</h2></div>
            <strong>{articles.length.toLocaleString('zh-CN')} 篇</strong>
          </header>
          {articles.length > 0 ? (
            <ol className="policy-document-list">
              {articles.map((article) => (
                <li className="policy-document-row" key={article.id}>
                  <div className="policy-document-type">
                    <div className="policy-section-marks"><span>{kindLabels[article.kind]}</span></div>
                  </div>
                  <article>
                    <h2><Link href={editorialArticleHref(article.slug)}>{article.title}</Link></h2>
                    <p>{article.summary}</p>
                    <dl className="policy-row-meta">
                      {article.region && <div><dt>地区</dt><dd>{article.region}</dd></div>}
                      {article.institutionId && <div><dt>机构关联</dt><dd><Link href={mcaPublicDetailHref(article.institutionId)}>查看机构资料</Link></dd></div>}
                      {article.publishedAt && <div><dt>发布日期</dt><dd><time dateTime={article.publishedAt}>{article.publishedAt}</time></dd></div>}
                      {article.tags.length > 0 && <div><dt>主题</dt><dd>{article.tags.join('、')}</dd></div>}
                    </dl>
                  </article>
                </li>
              ))}
            </ol>
          ) : (
            <div className="policy-empty">
              <h2>暂无已发布文章</h2>
              <p>同事上传的文章会在此目录展示。政策文件与公开资讯快照可在政策咨询目录查阅。</p>
              <Link href="/zhengce/?type=all">查看政策咨询目录</Link>
            </div>
          )}
        </section>
        <aside className="policy-source-note" aria-label="文章来源说明">
          <h2>内容范围</h2>
          <p>这里展示同事上传的科普、行业资讯与机构资料文章。官方政策目录仍使用独立的官方平台快照。</p>
        </aside>
      </div>
    </div>
  );
}
