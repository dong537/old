import { Suspense } from 'react';
import { SourcePortalFallback, SourcePortalShell } from '@/components/SourcePortalShell';
import { NationalOfficialDirectoryView } from '@/components/NationalOfficialDirectoryView';
import { OfficialCoverageView } from '@/components/OfficialCoverageView';
import { assertOfficialCoverageSnapshot, buildOfficialCoverage } from '@/lib/official-coverage';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';
import referenceManifest from '@/public/data/qcc-institutions/manifest.v1.json';
import officialManifest from '@/public/data/national-official/manifest.v1.json';
import guangdongSources from '@/public/data/guangdong-source-records.v1.json';

export const metadata = portalMetadata({
  path: '/quanguo/laiyuan/',
  title: '全国官方养老服务来源记录',
  description: '按省市检索已核验原件的养老服务资料记录，核对发布日、资料期和覆盖范围；不代表全国完整或当前在营机构。',
});

export default function NationalOfficialPage() {
  const coverage = buildOfficialCoverage(referenceManifest.provinces, officialManifest.provinces, guangdongSources.records.length);
  assertOfficialCoverageSnapshot(coverage, referenceManifest.rowCount, officialManifest.rowCount, guangdongSources.records.length);
  return <SourcePortalShell title="全国官方养老服务来源记录" category="官方公开信息" lead="查看已取得的广东与其他地区官方公开资料。先选省市，再按名称检索；资料记录不等于当前在营机构。">
    <Suspense fallback={<SourcePortalFallback label="正在载入官方来源目录" technicalHref={sitePath('/data/national-official/manifest.v1.json')} />}><NationalOfficialDirectoryView /></Suspense>
    <OfficialCoverageView coverage={coverage} />
  </SourcePortalShell>;
}
