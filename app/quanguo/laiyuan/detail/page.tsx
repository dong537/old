import { Suspense } from 'react';
import { NationalOfficialDetailView } from '@/components/NationalOfficialDetailView';
import { sitePath } from '@/lib/site-path';
import { SourcePortalFallback } from '@/components/SourcePortalShell';

export const metadata = {
  title: '全国官方养老服务来源记录详情',
  description: '查看官方公开材料中的来源行、当时字段及来源日期；不证明当前在营或空床。',
};

export default function NationalOfficialDetailPage() {
  return <div className="source-detail source-detail-official"><Suspense fallback={<SourcePortalFallback detail label="官方来源记录详情" backHref={sitePath('/quanguo/laiyuan/')} />}><NationalOfficialDetailView /></Suspense></div>;
}
