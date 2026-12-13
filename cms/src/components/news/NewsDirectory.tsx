import React from 'react'
import { categories, contentKinds, type Category, type NewsSummary } from '../../features/news/projection'
import { formatDate } from './format'

function directoryHref(category?: Category, page = 1) {
  const query = new URLSearchParams()
  if (category) query.set('category', category)
  if (page > 1) query.set('page', String(page))
  return `/zixun/${query.size ? `?${query}` : ''}`
}

export function NewsDirectory({ docs, page, totalPages, totalDocs, category }: {
  docs: NewsSummary[]; page: number; totalPages: number; totalDocs: number; category?: Category
}) {
  return <>
    <nav className="news-breadcrumb" aria-label="面包屑"><a href="/eldercare/">首页</a><span aria-hidden="true">/</span><span aria-current="page">站内资讯</span></nav>
    <header className="news-page-heading">
      <h1>站内资讯</h1>
      <p>养老服务、照护知识与站点动态。每篇文章列明来源和日期，便于查阅与核对。</p>
    </header>
    <nav className="news-categories" aria-label="资讯分类">
      <a href="/zixun/" aria-current={!category ? 'page' : undefined}>全部资讯</a>
      {Object.entries(categories).map(([key, label]) => <a key={key} href={directoryHref(key as Category)} aria-current={category === key ? 'page' : undefined}>{label}</a>)}
    </nav>
    {docs.length ? <>
      <p className="news-result-count">{category ? categories[category] : '全部资讯'} · 共 {totalDocs} 篇</p>
      <ul className="news-list">
        {docs.map(doc => <li key={doc.id}>
          <article className="news-list-item">
          <div className="news-list-meta"><span>{contentKinds[doc.contentKind]}</span><span>{categories[doc.category]}</span><time dateTime={doc.publishedAt}>{formatDate(doc.publishedAt)}</time></div>
            <h2><a href={`/zixun/${encodeURIComponent(doc.slug)}/`}>{doc.title}</a></h2>
            {doc.summary && <p>{doc.summary}</p>}
          </article>
        </li>)}
      </ul>
      {totalPages > 1 && <nav className="news-pagination" aria-label="资讯分页">
        {page > 1 ? <a href={directoryHref(category, page - 1)} rel="prev">上一页</a> : <span aria-disabled="true">上一页</span>}
        <span>第 {page} 页，共 {totalPages} 页</span>
        {page < totalPages ? <a href={directoryHref(category, page + 1)} rel="next">下一页</a> : <span aria-disabled="true">下一页</span>}
      </nav>}
    </> : <div className="news-empty">
      <h2>{category ? '该分类暂无已发布资讯' : '暂无已发布资讯'}</h2>
      <p>可以稍后再来查阅，或返回养老服务查询。</p>
      {category && <a className="news-action" href="/zixun/">查看全部资讯</a>}
      <a className="news-action" href="/eldercare/">返回养老服务查询</a>
    </div>}
  </>
}
