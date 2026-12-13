import React from 'react'

export default function NewsNotFound() {
  return <div className="news-state">
    <p className="news-state-label">404</p>
    <h1>未找到该页面</h1>
    <p>链接可能有误，或内容可能尚未发布或已撤回。请返回资讯目录重新查找。</p>
    <a className="news-action" href="/zixun/">返回资讯目录</a>
  </div>
}
