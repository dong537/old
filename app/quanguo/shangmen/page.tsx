import { PortalCollection } from '@/components/PortalCollection';
import { portalCanonical } from '@/lib/portal-seo';
import React, { Suspense } from 'react';
import { NationalHomeServiceContent, NationalHomeServiceDirectory } from '@/components/NationalHomeServiceDirectory';
import { getNationalHomeServices } from '@/lib/national-home-services-static';

export const metadata = {
  alternates: { canonical: portalCanonical('/quanguo/shangmen/') },
  title: '全国上门养老服务 · 按地区和项目查找',
  description: '按地区、名称与公开项目筛选上门养老服务线索，查看服务范围、时间、费用与官网来源。',
};

export default function NationalHomeServicesPage() {
  const catalog = getNationalHomeServices();
  return <div className="home-service-page directory-page service-compact-page flex min-w-0 flex-col gap-5">
    <Suspense fallback={<NationalHomeServiceContent catalog={catalog} query="" showPageHeader />}><NationalHomeServiceDirectory catalog={catalog} showPageHeader /></Suspense>
    <PortalCollection path="/quanguo/shangmen/" name={metadata.title} description={metadata.description} links={['community','benefit','apply']} />
  </div>;
}
