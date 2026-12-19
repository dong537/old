import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { industryChainFacts, industryChainKinds, industryChainPath, industryChainRecordHref, industryChainStatusLabel } from '@/lib/industry-chain';
import { getPublishedIndustryChainRecord, publishedIndustryChainRecords } from '@/lib/industry-chain-static';
import { portalCanonical } from '@/lib/portal-seo';

type PageProps = { params: Promise<{ id: string }> };

export const dynamicParams = false;

export function generateStaticParams(): Array<{ id: string }> {
  const records = publishedIndustryChainRecords();
  return records.length > 0 ? records.map(({ id }) => ({ id })) : [{ id: '_empty' }];
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { id } = await params;
  const record = getPublishedIndustryChainRecord(id);
  if (!record) return { title: '资料不存在', robots: { index: false, follow: false } };

  return {
    title: record.name,
    description: [industryChainKinds[record.kind], record.region, ...record.sources.map(source => source.name)].filter(Boolean).join(' · '),
    alternates: { canonical: portalCanonical(industryChainRecordHref(record.id)) },
    robots: { index: false, follow: true },
  };
}

export default async function IndustryChainRecordPage({ params }: PageProps) {
  const { id } = await params;
  const record = getPublishedIndustryChainRecord(id);
  if (!record) notFound();

  const status = industryChainStatusLabel(record.status);
  const facts = industryChainFacts(record);
  return <div className="policy-detail-page">
    <nav className="policy-breadcrumb" aria-label="面包屑">
      <Link href="/">首页</Link><span aria-hidden="true">/</span>
      <Link href={industryChainPath}>养老产业链资料</Link><span aria-hidden="true">/</span>
      <span aria-current="page">资料详情</span>
    </nav>
    <header className="policy-detail-head">
      <div className="policy-reading-column">
        <p className="policy-detail-kicker">{industryChainKinds[record.kind]}</p>
        <h1 className="break-words">{record.name}</h1>
        {(status || record.region || record.publishedAt) && <dl className="policy-detail-meta">
          {status && <div><dt>来源所列性质</dt><dd>{status}</dd></div>}
          {record.region && <div><dt>涉及地区</dt><dd className="break-words">{record.region}</dd></div>}
          {record.publishedAt && <div><dt>来源发布日期</dt><dd><time dateTime={record.publishedAt}>{record.publishedAt}</time></dd></div>}
        </dl>}
      </div>
    </header>
    <div className="policy-detail-layout policy-reading-column">
      <article className="policy-article">
        {facts.length > 0 && <section aria-labelledby="industry-chain-facts">
          <h2 id="industry-chain-facts">资料要点</h2>
          <dl className="my-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            {facts.map(({ label, value }) => <div className="min-w-0" key={label}>
              <dt className="text-sub">{label}</dt><dd className="m-0 break-words text-body">{value}</dd>
            </div>)}
          </dl>
        </section>}
        <section className="policy-detail-source" aria-labelledby="industry-chain-sources">
          <h2 id="industry-chain-sources">资料来源</h2>
          <ul>
            {record.sources.map(source => <li key={source.sourceId + '|' + source.url}>
              <a href={source.url} target="_blank" rel="noopener noreferrer">{source.name}</a>
              {' · 获取日期 '}<time dateTime={source.observedAt}>{source.observedAt.slice(0, 10)}</time>
            </li>)}
          </ul>
          <p>请以来源原文及发布单位最新信息为准。</p>
        </section>
        <nav className="policy-detail-actions" aria-label="资料导航"><Link href={industryChainPath}>返回产业链资料目录</Link></nav>
      </article>
    </div>
  </div>;
}
