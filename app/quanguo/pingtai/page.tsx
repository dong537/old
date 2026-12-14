import React, { Suspense } from 'react';
import { preload } from 'react-dom';
import Link from 'next/link';
import { McaPublicDirectoryView } from '@/components/McaPublicDirectoryView';
import { McaPublicDirectoryFallback } from '@/components/McaPublicDirectoryFallback';
import { sitePath } from '@/lib/site-path';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { filterMcaPreviewRecords } from '@/lib/mca-preview-ui';
import { mcaCatalogDatasetSchema, serializeJsonLd } from '@/lib/site-structured-data';

export const metadata = {
  title: '全国养老机构资料 · 按地区、月费与服务查找',
  description: '查询全国养老服务信息平台的部分机构记录与已导入详情。来源为历史采集，不代表全国全量或当前在营。',
};

export default function McaPublicDirectoryPage() {
  const courtyardImage = sitePath('/images/eldercare-courtyard.webp');
  preload(courtyardImage, { as: 'image', fetchPriority: 'high' });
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
  return <div className="directory-page flex min-w-0 flex-col gap-5">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: datasetJsonLd }} />
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub"><span>当前位置：</span><Link href="/" className="no-underline hover:underline">首页</Link><span aria-hidden="true">›</span><span>全国养老机构查询</span></nav>
    <section className="directory-hero" style={{ backgroundImage: `url("${courtyardImage}")` }}><div><p>全国养老服务信息平台资料快照</p><h1>全国养老机构查询</h1><span>部分历史记录，不代表全国全量或当前在营。</span></div></section>
    <Suspense fallback={<McaPublicDirectoryFallback records={initialDirectory.records} total={initialDirectory.total} />}>
      <McaPublicDirectoryView manifest={manifest} initialDirectory={initialDirectory} />
    </Suspense>
  </div>;
}
