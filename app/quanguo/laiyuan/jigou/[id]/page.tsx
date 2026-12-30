import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { Suspense } from 'react';
import { NationalOfficialDetailContent } from '@/components/NationalOfficialDetailContent';
import { NationalOfficialReturnToList } from '@/components/NationalOfficialReturnToList';
import { officialListHref } from '@/lib/national-official-search';
import { officialDetailMetadata } from '@/lib/national-official-presentation';
import { getNationalOfficialCatalog } from '@/lib/national-official-static';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';

export const dynamicParams = false;

export async function generateStaticParams() {
  const catalog = await getNationalOfficialCatalog();
  return [...catalog.records.keys()].sort().map(id => ({ id }));
}

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const { records } = await getNationalOfficialCatalog();
  const item = records.get(id);
  if (!item) return { title: '未找到来源记录', robots: { index: false, follow: false } };
  const base = officialDetailMetadata(item.record.name, item.cityName);
  return portalMetadata({
    path: '/quanguo/laiyuan/jigou/' + encodeURIComponent(id) + '/',
    title: base.title,
    description: base.description,
  });
}

export default async function OfficialInstitutionPage({ params }: Props) {
  const { id } = await params;
  const { manifest, records } = await getNationalOfficialCatalog();
  const item = records.get(id);
  if (!item) notFound();
  const from = officialListHref({ province: item.provinceSlug, city: item.citySlug });
  return <NationalOfficialDetailContent manifest={manifest} record={item.record} cityName={item.cityName}
    from={from} detailPath={sitePath('/quanguo/laiyuan/jigou/' + id + '/')}
    returnLink={<Suspense fallback={<a href={sitePath(from)} className="underlink text-sm">← 返回来源目录</a>}>
      <NationalOfficialReturnToList fallback={from} />
    </Suspense>} />;
}
