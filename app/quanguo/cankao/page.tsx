import { PortalCollection } from '@/components/PortalCollection';
import { portalCanonical } from '@/lib/portal-seo';
import { Suspense } from 'react';
import { PageTitle } from '@/components/DirectoryUi';
import { InstitutionReferenceDirectoryView } from '@/components/InstitutionReferenceDirectoryView';
import { InstitutionReferenceProvinceLinks } from '@/components/InstitutionReferenceProvinceLinks';
import { getReferenceProvinceManifest } from '@/lib/institution-reference-static';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  alternates: { canonical: portalCanonical('/quanguo/cankao/') },
  title: '全国养老机构来源线索 · 企查查资料表',
  description: '按省市检索用户提供的企查查养老机构信息表，查看资料中的名称、地址与床位信息；不代表当前在营或全国全量。',
  robots: { index: false, follow: true },
};

export default function InstitutionReferencePage() {
  const manifest = getReferenceProvinceManifest();
  return <div className="reference-compact-page flex flex-col gap-6">
    <PageTitle title="全国养老机构来源线索" lead="按地区、名称或地址查机构线索。资料不是官方备案名单，营业情况请另行核实。" />
    <Suspense fallback={<div className="notice">正在读取来源清单。若长时间未显示，请启用浏览器 JavaScript 并刷新。</div>}><InstitutionReferenceDirectoryView manifest={manifest} /></Suspense>
    <InstitutionReferenceProvinceLinks provinces={manifest.provinces} />
    <p className="technical-trace">本目录是来源表快照，不代表当前在营或全国全量。资料范围与核验方法见<a href={sitePath('/rules/#sources')} className="underlink ml-1">来源与方法</a>。</p>
    <PortalCollection path="/quanguo/cankao/" name={metadata.title} description={metadata.description} links={['official','archive','price']} />
  </div>;
}
