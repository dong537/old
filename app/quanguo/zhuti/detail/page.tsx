import { Suspense } from 'react';
import { QccNationalDetailView } from '@/components/QccNationalDetailView';
import { sitePath } from '@/lib/site-path';
import { SourcePortalFallback } from '@/components/SourcePortalShell';

export const metadata = {
  title: '全国登记主体候选详情 · 企查查导出快照',
  description: '查看登记主体候选的公开登记字段、资料来源、资料日期与核对说明。',
};

export default function QccNationalDetailPage() {
  return <div className="source-detail source-detail-subject"><Suspense fallback={<SourcePortalFallback detail label="登记主体候选详情" backHref={sitePath('/quanguo/zhuti/')} />}><QccNationalDetailView /></Suspense></div>;
}
