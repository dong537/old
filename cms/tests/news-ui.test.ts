import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import test from 'node:test'
import { ArticleContent } from '../src/components/news/ArticleContent.js'
import { NewsDirectory } from '../src/components/news/NewsDirectory.js'
import NewsNotFound from '../src/app/(public)/not-found.js'
import { NewsStory } from '../src/components/news/NewsStory.js'
import { mayIndexRequest } from '../src/components/news/metadata.js'
import type { NewsArticle, PublicNode } from '../src/features/news/projection.js'

test('正文首次HTML保留标题、列表、字形与安全文本，图片只通过公开授权路由', () => {
  const body: PublicNode = { type: 'root', children: [
    { type: 'heading', tag: 'h2', children: [{ type: 'text', text: '照护要点' }] },
    { type: 'paragraph', children: [{ type: 'text', text: '<script>不执行</script>', format: 3 }] },
    { type: 'list', tag: 'ol', start: 3, children: [{ type: 'listitem', children: [{ type: 'text', text: '先确认服务' }] }] },
    { type: 'image', id: '17', alt: '照护示意' },
    { type: 'paragraph', children: [{ type: 'link', url: 'https://example.org/source', children: [{ type: 'text', text: '原文' }] }] },
  ] }
  const html = renderToStaticMarkup(createElement(ArticleContent, { body }))
  assert.match(html, /<h2>照护要点<\/h2>/)
  assert.match(html, /<strong><em>&lt;script&gt;不执行&lt;\/script&gt;<\/em><\/strong>/)
  assert.match(html, /<ol start="3"><li>先确认服务<\/li><\/ol>/)
  assert.match(html, /src="\/zixun\/media\/17\/"/)
  assert.match(html, /alt="照护示意"/)
  assert.match(html, /href="https:\/\/example.org\/source"/)
  assert.doesNotMatch(html, /<script|private|\/api\//)
})

test('资讯目录用可抓取链接筛选和翻页，保留分类并完整呈现长标题', () => {
  const longTitle = '养老服务办理说明'.repeat(12)
  const html = renderToStaticMarkup(createElement(NewsDirectory, {
    docs: [{ id: '1', slug: 'care-guide', title: longTitle, summary: '真实摘要', category: 'care', contentKind: 'knowledge', publishedAt: '2026-12-11T00:00:00.000Z', updatedAt: '2026-12-11T00:00:00.000Z' }],
    page: 2, totalPages: 3, totalDocs: 25, category: 'care',
  }))
  assert.match(html, /href="\/zixun\/care-guide\/"/)
  assert.ok(html.includes(longTitle))
  assert.match(html, /href="\/zixun\/\?category=care&amp;page=3"/)
  assert.match(html, /aria-current="page"[^>]*>照护知识/)
  assert.match(html, /养老知识/)
  assert.match(html, /<time dateTime="2026-12-11T00:00:00.000Z">2026年12月11日<\/time>/)
  assert.doesNotMatch(html, /后台|JSON|正在载入/)
})

test('空目录诚实说明并保留恢复入口，不展示测试文章', () => {
  const html = renderToStaticMarkup(createElement(NewsDirectory, { docs: [], page: 1, totalPages: 1, totalDocs: 0 }))
  assert.match(html, /暂无已发布资讯/)
  assert.match(html, /href="\/eldercare\/"/)
  assert.doesNotMatch(html, /care-guide|示例文章/)
})

test('404文案适用于目录参数和文章链接两类不存在页面', () => {
  const html = renderToStaticMarkup(createElement(NewsNotFound))
  assert.match(html, /未找到该页面/)
  assert.match(html, /内容可能尚未发布或已撤回/)
  assert.match(html, /href="\/zixun\/">返回资讯目录/)
  assert.doesNotMatch(html, /未找到这篇资讯/)
})

test('正文展示真实来源与未知日期，不将文件路径或创建时间作为来源', () => {
  const article: NewsArticle = {
    id: '1', slug: 'care-guide', title: '照护指南', summary: '真实摘要', category: 'care', contentKind: 'knowledge',
    publishedAt: '2026-12-11T00:00:00.000Z', updatedAt: '2026-12-11T00:00:00.000Z', tags: [],
    body: { type: 'root', children: [{ type: 'paragraph', children: [{ type: 'text', text: '可直接阅读的正文' }] }] },
    sources: [{ name: '原始参考资料', type: 'reference', dateKind: 'unknown', url: 'https://example.org/source' }],
  }
  const html = renderToStaticMarkup(createElement(NewsStory, { article }))
  assert.match(html, /<h1>照护指南<\/h1>/)
  assert.match(html, /养老知识 · 照护知识/)
  assert.match(html, /可直接阅读的正文/)
  assert.match(html, /原始参考资料/)
  assert.match(html, /日期未知/)
  assert.match(html, /href="https:\/\/example.org\/source"/)
  assert.match(html, /href="\/zixun\/"/)
  assert.doesNotMatch(html, /全国养老服务信息平台官方快照|更新时间|undefined/)
})

test('仅生产环境正式主站请求可索引，CMS与本地请求不索引', () => {
  assert.equal(mayIndexRequest({ environment: 'production', host: 'yanglaoxy.com', origin: 'https://yanglaoxy.com' }), true)
  assert.equal(mayIndexRequest({ environment: 'development', host: 'yanglaoxy.com', origin: 'https://yanglaoxy.com' }), false)
  assert.equal(mayIndexRequest({ environment: 'production', host: 'cms.yanglaoxy.com', origin: 'https://yanglaoxy.com' }), false)
  assert.equal(mayIndexRequest({ environment: 'production', host: 'localhost:3100', origin: 'http://localhost:3100' }), false)
  assert.equal(mayIndexRequest({ environment: 'production', host: null, origin: 'https://yanglaoxy.com' }), false)
})

test('草稿预览保持私有图片路径且不伪造首次发布时间', () => {
  const article: Omit<NewsArticle, 'publishedAt'> & { publishedAt?: string } = {
    id: '7', slug: 'draft-care-guide', title: '待核对的照护指南', summary: '未发布草稿', category: 'care', contentKind: 'knowledge',
    updatedAt: '2026-12-11T00:00:00.000Z', coverId: '23', tags: [],
    body: { type: 'root', children: [{ type: 'image', id: '24', alt: '正文图片' }] },
    sources: [{ name: '原始资料', type: 'original', dateKind: 'observed', date: '2026-12-10T00:00:00.000Z' }],
  }
  const html = renderToStaticMarkup(createElement(NewsStory, { article, preview: true, imageBase: '/zixun/preview/media' }))
  assert.match(html, /草稿预览，仅登录后可见/)
  assert.match(html, /src="\/zixun\/preview\/media\/23\/"/)
  assert.match(html, /src="\/zixun\/preview\/media\/24\/"/)
  assert.match(html, /原创整理/)
  assert.match(html, /查阅日期：<time/)
  assert.doesNotMatch(html, /发布时间|更新时间|src="\/zixun\/media\//)
})
