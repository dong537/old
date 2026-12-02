import type { ReactNode } from 'react';
import Link from 'next/link';

type TocItem = { id: string; label: string };

export function GuidePortal({
  title,
  lead,
  eyebrow = '养老办事与服务指南',
  scope,
  toc,
  children,
}: {
  title: string;
  lead: ReactNode;
  eyebrow?: string;
  scope?: ReactNode;
  toc: TocItem[];
  children: ReactNode;
}) {
  return <main className="guide-portal">
    <nav className="portal-breadcrumb" aria-label="面包屑">
      <Link href="/">首页</Link><span aria-hidden="true">/</span><span>{title}</span>
    </nav>
    <header className="guide-hero">
      <p className="guide-eyebrow">{eyebrow}</p>
      <h1>{title}</h1>
      <div className="guide-lead">{lead}</div>
      {scope && <div className="guide-scope">{scope}</div>}
    </header>
    <nav className="guide-toc" aria-label="本页目录">
      <span>本页内容</span>
      {toc.map((item) => <a key={item.id} href={`#${item.id}`}>{item.label}</a>)}
    </nav>
    <div className="guide-body">{children}</div>
  </main>;
}
