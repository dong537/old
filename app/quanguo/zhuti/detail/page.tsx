import { Suspense } from 'react';
import { QccNationalDetailView } from '@/components/QccNationalDetailView';
import { sitePath } from '@/lib/site-path';
import { SourcePortalFallback } from '@/components/SourcePortalShell';

export const metadata = {
  title: '全国登记主体候选详情 · 企查查导出快照',
  description: '查看登记主体候选的登记字段、来源文件、原始行号、来源哈希与代码校验状态。',
};

export default function QccNationalDetailPage() {
  return <div className="source-detail source-detail-subject"><Suspense fallback={<SourcePortalFallback detail label="登记主体候选详情" backHref={sitePath('/quanguo/zhuti/')} />}><QccNationalDetailView /></Suspense></div>;
}
