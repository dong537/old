import type { Metadata } from 'next'
import { headers } from 'next/headers'
import type { ReactNode } from 'react'
import { publicOrigin } from '../../features/news/public'
import { mayIndexRequest } from '../../components/news/metadata'
import '../../components/news/news.css'

export const dynamic = 'force-dynamic'
export const revalidate = 0

export async function generateMetadata(): Promise<Metadata> {
  const requestHeaders = await headers()
  const index = mayIndexRequest({ environment: process.env.NODE_ENV, host: requestHeaders.get('host'), origin: publicOrigin })
  return {
    metadataBase: new URL(publicOrigin),
    title: { default: '站内资讯 · 养老信源', template: '%s · 养老信源' },
    description: '查阅养老服务、照护知识和站点动态，核对文章来源与日期。',
    icons: { icon: 'data:,' },
    robots: { index, follow: index },
  }
}

export default function PublicLayout({ children }: { children: ReactNode }) {
  return <html lang="zh-CN"><body>
    <a className="news-skip-link" href="#main-content">跳到正文</a>
    <header className="news-site-header">
      <div className="news-site-header-inner">
        <a className="news-brand" href="/eldercare/">养老信源<span>站内资讯</span></a>
        <nav aria-label="主导航"><a href="/eldercare/">养老服务查询</a><a href="/eldercare/zhengce/">官方政策</a><a href="/zixun/" aria-current="page">站内资讯</a></nav>
      </div>
    </header>
    <main id="main-content" className="news-main" tabIndex={-1}>{children}</main>
    <footer className="news-site-footer"><p>养老信源 · 站内资讯</p><a href="/eldercare/">返回养老服务查询</a></footer>
  </body></html>
}
