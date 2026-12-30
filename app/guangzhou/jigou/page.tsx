import { sitePath } from '@/lib/site-path';
import { Suspense } from 'react';
import { catalog, districts } from '@/lib/catalog';
import { DirectoryView } from '@/components/DirectoryView';
import { InstitutionList } from '@/components/InstitutionList';
import { PageTitle } from '@/components/DirectoryUi';
import { RegionalGuideCard } from '@/components/RegionalGuideCard';
import { SourceNote } from '@/components/SourceNote';
import { portalMetadata } from '@/lib/portal-seo';

export const metadata = portalMetadata({
  path: '/guangzhou/jigou/',
  title: '找养老机构 · 按名称、行政区与地址检索',
  description: '按名称、行政区或地址查询广州官方养老机构名单，查看床位、联系方式与来源日期，并核对原始名单。',
});

export default function DirectoryPage() {
  return <div className="flex flex-col gap-6">
    <PageTitle title="广州官方养老机构名单" lead="按名称、行政区或地址查询广州官方名单。备案床位、电话和预收费标记均为名单快照，详情页可追溯原文与资料日期。" />
    <p className="m-0 text-sm text-sub">这里是广州地方官方档案。查其他省市，请进入<a href={sitePath('/quanguo/pingtai/')} className="underlink ml-1">全国机构名录</a>。</p>
    <RegionalGuideCard province="广东省" city="广州市" />
    <Suspense fallback={<div className="flex flex-col gap-5">
      <div className="notice"><p>正在加载检索功能，以下先显示原表前10家机构，尚未应用筛选条件。</p><p className="mt-2">若筛选一直未出现，请启用浏览器JavaScript后刷新；也可以<a href={sitePath(catalog.source.url)} className="underlink">查看官方名单</a>或查看本站<a href={sitePath('/rules/#sources')} className="underlink">来源与方法</a>。</p></div>
      <p className="m-0 text-[15px]">共 <b>{catalog.institutions.length}</b> 条官方名单记录 · 原表前10条（未筛选）</p>
      <InstitutionList items={catalog.institutions.slice(0, 10)} />
    </div>}>
      <DirectoryView institutions={catalog.institutions} districts={districts} />
    </Suspense>
    <div className="card p-5"><SourceNote source={catalog.source} detailed /></div>
  </div>;
}
