import { PortalRelated } from '@/components/PortalRelated';
import { portalMetadata } from '@/lib/portal-seo';
import React from 'react';
import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { McaCatalogDetailView, McaPublicDetailView } from '@/components/McaPublicDetailView';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { mcaPublicLoader } from '@/lib/mca-public-static';

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;

export function generateStaticParams() {
  return mcaCatalogLoader.getDetailIds().map(id => ({ id }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const record = mcaCatalogLoader.getRecord(id);
  if (!record) return { title: '未找到平台采集详情', robots: { index: false, follow: false } };
  const title = (record.name ?? '机构观察记录') + ' · 全国养老机构资料';
  const description = (record.name ?? '机构资料') + '，' + (record.regionPath ? record.regionPath.replaceAll('/', ' · ') + '。' : '') + '查看来源列示的服务、床位、费用与资料时间。历史采集不代表当前在营或最新报价。';
  return portalMetadata({
    path: '/quanguo/pingtai/' + encodeURIComponent(id) + '/',
    title,
    description,
  });
}

export default async function McaPublicDetailPage({ params }: Props) {
  const { id } = await params;
  const record = mcaCatalogLoader.getRecord(id);
  if (!record || !record.detailPath) notFound();
  if (record.sourceKind === 'csv') {
    const detail = mcaCatalogLoader.getCsvDetail(id);
    if (!detail) notFound();
    return <><McaCatalogDetailView record={record} detail={detail} manifest={mcaCatalogLoader.getManifest()} /><PortalRelated links={['price','official','clues']} /></>;
  }
  const detail = mcaPublicLoader.getDetail(id);
  if (!detail) notFound();
  return <><McaPublicDetailView record={record} detail={detail} manifest={mcaPublicLoader.getManifest()} /><PortalRelated links={['price','official','clues']} /></>;
}
