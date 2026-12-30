import { PortalCollection } from '@/components/PortalCollection';
import { portalMetadata } from '@/lib/portal-seo';
import React, { Suspense } from 'react';
import { NationalHomeServiceFallback, NationalHomeServiceDirectory } from '@/components/NationalHomeServiceDirectory';
import { getHomeServiceDirectorySummary, getNationalHomeServices } from '@/lib/national-home-services-static';
import { HOME_SERVICE_PAGE_SIZE } from '@/lib/national-home-services';

export const metadata = portalMetadata({
  path: '/quanguo/shangmen/',
  title: '全国上门养老服务 · 按地区和项目查找',
  description: '按地区、名称与公开项目筛选上门养老服务线索，查看服务范围、时间、费用与官网来源。',
});

export default function NationalHomeServicesPage() {
  const summary = getHomeServiceDirectorySummary();
  const firstPage = getNationalHomeServices().records.slice(0, HOME_SERVICE_PAGE_SIZE);
  return <div className="home-service-page directory-page service-compact-page flex min-w-0 flex-col gap-5">
    <Suspense fallback={<NationalHomeServiceFallback summary={summary} firstPage={firstPage} />}>
      <NationalHomeServiceDirectory summary={summary} firstPage={firstPage} />
    </Suspense>
    <PortalCollection path="/quanguo/shangmen/" name={metadata.title} description={metadata.description} links={['community','benefit','apply']} />
  </div>;
}
