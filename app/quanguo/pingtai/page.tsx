import { PortalCollection } from '@/components/PortalCollection';
import { portalMetadata } from '@/lib/portal-seo';
import React, { Suspense } from 'react';
import Link from 'next/link';
import { McaPublicDirectoryView } from '@/components/McaPublicDirectoryView';
import { McaPublicDirectoryFallback } from '@/components/McaPublicDirectoryFallback';
import { sitePath } from '@/lib/site-path';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { filterMcaPreviewRecords } from '@/lib/mca-preview-ui';
import { mcaCatalogDatasetSchema, serializeJsonLd } from '@/lib/site-structured-data';

export const metadata = portalMetadata({
  path: '/quanguo/pingtai/',
  title: '全国机构名录 · 按地区、月费与服务查找',
  description: '查询全国养老服务信息平台的部分机构记录与已导入详情。来源为历史采集，不代表全国全量或当前在营。',
});

export default function McaPublicDirectoryPage() {
  const manifest = mcaCatalogLoader.getManifest();
  const records = mcaCatalogLoader.getIndex().records;
  const initialResult = filterMcaPreviewRecords(records, new URLSearchParams());
  const initialDirectory = {
    records: initialResult.items,
    total: initialResult.total,
    provinces: initialResult.provinces,
    types: initialResult.types,
  };
  const datasetJsonLd = serializeJsonLd(mcaCatalogDatasetSchema(manifest));
  return <div className="directory-page directory-page--mca flex min-w-0 flex-col gap-5">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: datasetJsonLd }} />
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub"><span>当前位置：</span><Link href="/" className="no-underline hover:underline">首页</Link><span aria-hidden="true">›</span><span>全国机构名录</span></nav>
    <header className="directory-page-heading"><p>全国养老服务信息平台资料快照</p><h1>全国机构名录</h1><p>按省市查机构，先看参考月费和平台床位。收录的是部分历史记录，不代表全国全量或当前在营。</p></header>
    <Suspense fallback={<McaPublicDirectoryFallback records={initialDirectory.records} total={initialDirectory.total} />}>
      <McaPublicDirectoryView manifest={manifest} initialDirectory={initialDirectory} />
    </Suspense>
    <p className="national-catalogue-archive"><Link href="/guangzhou/jigou/">查看广州地方官方名单 ↗</Link> · 广州原有名单独立保留，不混入全国平台统计。</p>
    <PortalCollection path="/quanguo/pingtai/" name={metadata.title} description={metadata.description} links={['price','home','official']}
      breadcrumbs={[{ name: '首页', path: '/' }, { name: '全国机构名录', path: '/quanguo/pingtai/' }]} />
  </div>;
}
