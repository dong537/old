import { Suspense } from 'react';
import { SourcePortalFallback, SourcePortalShell } from '@/components/SourcePortalShell';
import { QccNationalDirectoryView } from '@/components/QccNationalDirectoryView';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';

export const metadata = portalMetadata({
  path: '/quanguo/zhuti/',
  title: '全国登记主体候选 · 企查查导出快照',
  description: '按省市、名称、主体类型和登记状态检索全国登记主体候选。广东与其他省份保留各自快照，宽口径导出不是养老机构名录或实时状态。',
});

export default function QccNationalDirectoryPage() {
  return <SourcePortalShell title="全国登记主体候选" category="第三方登记资料" lead="按省市、名称、主体类型和登记状态检索企查查导出快照。不同地区保留各自来源；候选记录不计作养老机构数量。">
    <Suspense fallback={<SourcePortalFallback label="正在载入登记主体地区清单" technicalHref={sitePath('/data/qcc-national/manifest.v1.json')} />}><QccNationalDirectoryView /></Suspense>
  </SourcePortalShell>;
}
