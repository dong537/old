import React from 'react'
import { categories, contentKinds, type NewsArticle } from '../../features/news/projection'
import { ArticleContent } from './ArticleContent'
import { formatDate } from './format'

const sourceDateLabels: Record<string, string> = { published: '发布日期', effective: '生效日期', observed: '查阅日期' }
const sourceTypeLabels: Record<string, string> = { official: '官方来源', reference: '参考资料', original: '原创整理' }

export function NewsStory({ article, imageBase = '/zixun/media', preview = false }: {
  article: Omit<NewsArticle, 'publishedAt'> & { publishedAt?: string }; imageBase?: string; preview?: boolean
}) {
  const updated = article.publishedAt && article.updatedAt && new Date(article.updatedAt).getTime() > new Date(article.publishedAt).getTime()
  return <>
    <nav className="news-breadcrumb" aria-label="面包屑"><a href="/eldercare/">首页</a><span aria-hidden="true">/</span><a href="/zixun/">站内资讯</a><span aria-hidden="true">/</span><a href={`/zixun/?category=${article.category}`}>{categories[article.category]}</a></nav>
    <article className="news-story">
      <header className="news-story-heading">
        {preview && <p className="news-preview-notice" role="status">草稿预览，仅登录后可见</p>}
        <p className="news-story-category">{contentKinds[article.contentKind]} · {categories[article.category]}{article.region && <span> · {article.region}</span>}</p>
        <h1>{article.title}</h1>
        {article.summary && <p className="news-summary">{article.summary}</p>}
        <div className="news-story-dates">
          {article.publishedAt && <p>发布时间：<time dateTime={article.publishedAt}>{formatDate(article.publishedAt)}</time></p>}
          {updated && <p>更新时间：<time dateTime={article.updatedAt}>{formatDate(article.updatedAt)}</time></p>}
        </div>
      </header>
      {article.coverId && <figure className="news-cover"><img src={`${imageBase}/${encodeURIComponent(article.coverId)}/`} alt="" fetchPriority="high" /></figure>}
      <ArticleContent body={article.body} imageBase={imageBase} />
      <section className="news-sources" aria-labelledby="news-sources-heading">
        <h2 id="news-sources-heading">资料来源</h2>
        <ul>{article.sources.map((source, index) => <li key={index}>
          <p>{source.url ? <a href={source.url} rel="external">{source.name}<span className="news-source-link-hint">（查看原文）</span></a> : <strong>{source.name}</strong>}</p>
          <p className="news-source-meta">{sourceTypeLabels[source.type] && <span>{sourceTypeLabels[source.type]} · </span>}{source.dateKind === 'unknown' || !source.date ? '日期未知' : <>{sourceDateLabels[source.dateKind] || '资料日期'}：<time dateTime={source.date}>{formatDate(source.date)}</time></>}</p>
        </li>)}</ul>
      </section>
      {article.tags.length > 0 && <p className="news-tags">主题：{article.tags.join('、')}</p>}
      <footer className="news-story-footer"><a href="/zixun/">返回资讯目录</a></footer>
    </article>
  </>
}
