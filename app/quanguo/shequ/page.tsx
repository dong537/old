import { PortalCollection } from '@/components/PortalCollection';
import { portalMetadata } from '@/lib/portal-seo';
import Link from 'next/link';
import { CommunityFacilityDirectory } from '@/components/CommunityFacilityDirectory';
import { PageTitle } from '@/components/DirectoryUi';
import type { CommunityFacilityManifest, CommunityFacilityRecord } from '@/lib/community-facility-types';
import { serializeJsonLd } from '@/lib/site-structured-data';
import { SITE_ORIGIN, sitePath } from '@/lib/site-path';
import manifestData from '@/public/data/community-facilities/manifest.v1.json';
import initialData from '@/public/data/community-facilities/initial.v1.json';

export const metadata = portalMetadata({
  path: '/quanguo/shequ/',
  title: '全国社区养老服务设施目录',
  description: '按省市查询民政部全国养老服务信息平台社区养老服务设施资料快照，核对名称、地区、可展示地址与来源时间。资料不代表当前运营或养老机构备案状态。',
});

interface CommunityFacilityInitialData {
  schemaVersion: string;
  datasetId: string;
  province: string;
  city: string | null;
  recordCount: number;
  records: CommunityFacilityRecord[];
}

const manifest = manifestData as CommunityFacilityManifest;
const initial = initialData as CommunityFacilityInitialData;
const datasetUrl = new URL(sitePath('/quanguo/shequ/'), SITE_ORIGIN).href;
const datasetJsonLd = serializeJsonLd({
  '@context': 'https://schema.org',
  '@type': 'Dataset',
  '@id': datasetUrl + '#dataset',
  name: '全国社区养老服务设施资料快照',
  description: `基于${manifest.source.publisher}发布的社区养老服务机构和设施导出资料，资料时点 ${manifest.source.asOf}，公开投影 ${manifest.recordCount.toLocaleString('zh-CN')} 条。该记录不表示养老机构备案状态或当前运营状态。`,
  url: datasetUrl,
  identifier: manifest.datasetId,
  version: manifest.source.id,
  dateModified: manifest.source.asOf,
  temporalCoverage: manifest.source.asOf,
  spatialCoverage: '中国省级行政区公开记录，地市字段以来源资料为准',
  license: manifest.source.license,
  publisher: { '@type': 'Organization', name: manifest.source.publisher },
  isBasedOn: manifest.source.url,
  variableMeasured: [
    { '@type': 'PropertyValue', name: '设施名称', description: '来源导出中的规范化名称。' },
    { '@type': 'PropertyValue', name: '省市区', description: '保留来源记录提供的省、市、区字段，不从名称或地址推断。' },
    { '@type': 'PropertyValue', name: '地址', description: '只展示经筛查可公开的地址；缺失或疑似污染的地址不输出原值。' },
    { '@type': 'PropertyValue', name: '设施类别', description: '来源导出标注的设施类别。' },
  ],
  distribution: [
    {
      '@type': 'DataDownload',
      name: '社区养老服务设施地区索引',
      encodingFormat: 'application/json',
      contentUrl: new URL(sitePath('/data/community-facilities/manifest.v1.json'), SITE_ORIGIN).href,
    },
  ],
});

export default function CommunityFacilitiesPage() {
  return <div className="directory-page community-compact-page flex min-w-0 flex-col gap-5">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: datasetJsonLd }} />
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub">
      <Link href="/" className="no-underline hover:underline">首页</Link>
      <span aria-hidden="true">›</span>
      <span>社区养老服务设施</span>
    </nav>
    <PageTitle
      title="全国社区养老服务设施"
      lead={`按省市查询来源快照中的社区养老服务设施记录。资料时点为 ${manifest.source.asOf.slice(0, 4)} 年 ${Number(manifest.source.asOf.slice(5, 7))} 月 ${Number(manifest.source.asOf.slice(8, 10))} 日，不代表当前运营或养老机构备案状态。`}
      extra={<span className="text-[14px] text-sub">{manifest.recordCount.toLocaleString('zh-CN')} 条</span>}
    />
    <CommunityFacilityDirectory manifest={manifest} initialRecords={initial.records} />
    <PortalCollection path="/quanguo/shequ/" name={metadata.title} description={metadata.description} links={['home','benefit','apply']}
      breadcrumbs={[{ name: '首页', path: '/' }, { name: '社区养老服务设施', path: '/quanguo/shequ/' }]} />
  </div>;
}
