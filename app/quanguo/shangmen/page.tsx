import React, { Suspense } from 'react';
import Link from 'next/link';
import { NationalHomeServiceContent, NationalHomeServiceDirectory } from '@/components/NationalHomeServiceDirectory';
import { getNationalHomeServices } from '@/lib/national-home-services-static';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '全国上门养老服务 · 按地区和项目查找',
  description: '按地区、名称与公开项目筛选上门养老服务线索，查看服务范围、时间、费用与官网来源。',
};

export default function NationalHomeServicesPage() {
  const catalog = getNationalHomeServices();
  return <div className="home-service-page directory-page flex min-w-0 flex-col gap-5">
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub"><span>当前位置：</span><Link href="/">首页</Link><span aria-hidden="true">›</span><span>养老服务</span><span aria-hidden="true">›</span><span>上门养老服务</span></nav>
    <section className="directory-hero home-service-hero" style={{ backgroundImage: `url(${sitePath('/images/eldercare-courtyard-original.png')})` }}><div><p>全国养老服务信息平台资料快照</p><h1>全国上门养老服务</h1><span>按地区与公开项目查找服务线索，再核对实际服务范围、时间和费用。</span></div></section>
    <nav className="directory-service-tabs" aria-label="养老服务分类"><Link href="/quanguo/pingtai/">养老机构</Link><Link href="/quanguo/shangmen/" aria-current="page">上门服务</Link><Link href="/quanguo/cankao/">机构线索</Link><Link href="/quanguo/jiage/">费用对比</Link></nav>
    <Suspense fallback={<NationalHomeServiceContent catalog={catalog} query="" />}><NationalHomeServiceDirectory catalog={catalog} /></Suspense>
  </div>;
}
