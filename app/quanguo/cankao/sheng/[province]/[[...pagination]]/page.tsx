import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { InstitutionReferenceProvincePage } from '@/components/InstitutionReferenceProvincePage';
import { getReferenceProvinceManifest, getReferenceProvincePage, getReferenceProvinceRouteParams, referenceProvincePageHref } from '@/lib/institution-reference-static';
import { portalCanonical } from '@/lib/portal-seo';

export const dynamicParams = false;

export function generateStaticParams() {
  return getReferenceProvinceRouteParams();
}

export async function generateMetadata({ params }: { params: Promise<{ province: string; pagination?: string[] }> }): Promise<Metadata> {
  const { province: provinceSlug, pagination = [] } = await params;
  const manifest = getReferenceProvinceManifest();
  const province = manifest.provinces.find(item => item.slug === provinceSlug);
  let page = 1;
  if (pagination.length === 2 && pagination[0] === 'page' && /^\d+$/.test(pagination[1])) page = Number(pagination[1]);
  if (!province || !Number.isSafeInteger(page) || page < 1 || page > Math.ceil(province.count / 10)) {
    return { title: '未找到省级来源线索', robots: { index: false, follow: false } };
  }
  const pageLabel = page > 1 ? ` · 第 ${page} 页` : '';
  return {
    title: `${province.name}养老机构来源线索${pageLabel}`,
    description: `查看资料中的${province.name}养老机构名称、地区、地址与床位信息。共 ${province.count.toLocaleString('zh-CN')} 条来源线索，不代表当前在营或官方备案。`,
    alternates: { canonical: portalCanonical(referenceProvincePageHref(province.slug, page)) },
    robots: { index: true, follow: true },
  };
}

export default async function ReferenceProvinceStaticPage({ params }: { params: Promise<{ province: string; pagination?: string[] }> }) {
  const { province, pagination = [] } = await params;
  let page = 1;
  if (pagination.length > 0) {
    if (pagination.length !== 2 || pagination[0] !== 'page' || !/^[1-9]\d*$/.test(pagination[1])) notFound();
    page = Number(pagination[1]);
    if (!Number.isSafeInteger(page)) notFound();
  }
  const data = getReferenceProvincePage(province, page);
  if (!data) notFound();
  return <InstitutionReferenceProvincePage data={data} />;
}
