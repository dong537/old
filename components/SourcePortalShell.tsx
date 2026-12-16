import type { ReactNode } from 'react';
import Link from 'next/link';

export function SourcePortalShell({ title, lead, category, children }: { title: string; lead: string; category: '官方公开信息'|'第三方登记资料'|'平台整理内容'; children: ReactNode }) {
  return <div className={`source-portal source-portal-${category === '官方公开信息' ? 'official' : category === '第三方登记资料' ? 'subject' : 'article'}`}>
    <nav className="portal-breadcrumb" aria-label="面包屑"><Link href="/">首页</Link><span aria-hidden="true">/</span><span aria-current="page">{title}</span></nav>
    <header className="source-portal-head"><p>{category}</p><h1>{title}</h1><div>{lead}</div></header>
    <p className="source-portal-legend" role="note">请核对来源日期、覆盖范围和原始证据。本站收录不代表推荐或当前状态确认。</p>
    <div className="source-portal-body">{children}</div>
  </div>;
}

export function SourcePortalFallback({ label, technicalHref, backHref, detail = false }: { label: string; technicalHref?: string; backHref?: string; detail?: boolean }) {
  return <div className="source-loading" role="status" aria-live="polite"><div aria-hidden="true" className="source-loading-bar"/>{detail ? <h1>{label}</h1> : <h2>{label}</h2>}<p>正在按需读取地区清单与当前页记录。页面不会一次加载全国全部数据。</p>{backHref && <Link href={backHref}>返回目录</Link>}{technicalHref && <Link href="/rules/#sources">查看来源与方法</Link>}</div>;
}
