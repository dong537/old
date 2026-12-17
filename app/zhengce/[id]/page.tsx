import { PortalRelated } from '@/components/PortalRelated';
import { portalCanonical, portalPageSchema } from '@/lib/portal-seo';
import { serializeJsonLd } from '@/lib/site-structured-data';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { Suspense } from 'react';
import { PolicyReturnLink } from '@/components/PolicyReturnLink';
import { findPolicyItem, listPolicyContent, policyManifest } from '@/lib/policy-content';
import { sectionLabel } from '@/lib/policy-content-types';
import { officialPolicyLink, sourceLooksSuspicious } from '@/lib/policy-directory';
import { relatedPolicyItems, sanitizePolicyHtml, sectionMemberships } from '@/lib/policy-detail';

function summary(item: {title:string;source?:string;releaseTime?:string}) {
  const by=item.source && !sourceLooksSuspicious(item.source) ? item.source+'发布。' : '';
  const date=/^\d{4}-\d{2}-\d{2}/.test(item.releaseTime??'') ? '发布时间 '+formatDate(item.releaseTime)+'。' : '';
  return item.title+'。'+by+date+'本站为资料存档；引用和办理请核对官方原文。';
}

function formatDate(s?: string) {
  if (!s) return '';
  return s.slice(0, 10);
}

/** 静态导出：预生成全部政策内容详情页 */
export const dynamicParams = false;
export function generateStaticParams() {
  return [...new Set(listPolicyContent().map((item) => item.id))].map((id) => ({ id }));
}

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const item = findPolicyItem(id);
  if (!item) return { title: '未找到该内容' };
  return { title: item.title, description:summary(item), alternates: { canonical:portalCanonical('/zhengce/'+id+'/') } };
}

export default async function PolicyDetailPage({ params }: Props) {
  const { id } = await params;
  const item = findPolicyItem(id);
  if (!item) notFound();

  const allItems = listPolicyContent();
  const content = sanitizePolicyHtml(item.content);
  const memberships = sectionMemberships(allItems, item.id);
  const related = relatedPolicyItems(allItems, item, 4);
  const official = officialPolicyLink(item);

  return (
    <div className="policy-detail-page">
      <script type="application/ld+json" dangerouslySetInnerHTML={{__html:serializeJsonLd(portalPageSchema({path:'/zhengce/'+id+'/',title:item.title,description:summary(item),section:{title:'政策咨询',path:'/zhengce/'},source:official.exact?official.href:undefined}))}} />
      <nav className="policy-breadcrumb" aria-label="面包屑">
        <Link href="/">首页</Link><span aria-hidden="true">/</span><Link href="/zhengce/">政策咨询</Link><span aria-hidden="true">/</span><strong className="policy-current-crumb" aria-current="page">{item.title}</strong>
      </nav>
      <header className="policy-detail-head">
        <div className="policy-reading-column">
          <p className="policy-detail-kicker">{memberships.map((section) => sectionLabel[section]).join(' · ')}</p>
          <h1>{item.title}</h1>
          <dl className="policy-detail-meta">
            <div><dt>发布单位</dt><dd>{item.source || '来源未标明'}{sourceLooksSuspicious(item.source) && <em>来源字段疑似异常，请核对官方原文</em>}</dd></div>
            <div><dt>发布时间</dt><dd>{item.releaseTime ? <time dateTime={formatDate(item.releaseTime)}>{formatDate(item.releaseTime)}</time> : '未标明'}</dd></div>
            <div><dt>文号</dt><dd>{item.docNo || '未标明'}</dd></div>
          </dl>
          <div className="policy-detail-actions"><Suspense fallback={<Link href="/zhengce/">← 返回政策咨询</Link>}>
            <PolicyReturnLink />
          </Suspense><a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a></div>
        </div>
      </header>

      <div className="policy-shell policy-detail-layout">
        <div className="policy-reading-column">
          {content ? <article className="policy-article" aria-label="正文" dangerouslySetInnerHTML={{ __html: content }} /> : <section className="policy-no-content">
            <h2>本站暂无文字版正文</h2>
            <p>该资料以附件或多媒体形式发布。{item.fileName ? `原始文件名：${item.fileName}。` : ''}</p>
            <a href={official.href} target="_blank" rel="noopener noreferrer">{official.label}</a>
          </section>}

          <aside className="policy-detail-source" aria-labelledby="detail-source-title">
            <h2 id="detail-source-title">来源与使用说明</h2>
            <p>本站内容存档自全国养老服务信息平台，快照日期 {policyManifest.capturedAt}。办理、引用或判断政策效力时，请以发文机关和官方原文为准。</p>
            {!official.exact && <p>现有快照不能稳定还原该资料的单条官方地址，因此入口仅指向官方对应栏目，并明确标注为“核对”。</p>}
          </aside>

          {related.length > 0 && <section className="policy-related" aria-labelledby="related-title">
            <h2 id="related-title">同栏目相关资料</h2>
            <ol>{related.map((entry) => <li key={entry.id}>
              <Link href={`/zhengce/${entry.id}/`}>{entry.title}</Link>
              {entry.releaseTime && <time dateTime={formatDate(entry.releaseTime)}>{formatDate(entry.releaseTime)}</time>}
            </li>)}</ol>
          </section>}
          <PortalRelated links={['apply','benefit','rules']} />
        </div>
      </div>
    </div>
  );
}
