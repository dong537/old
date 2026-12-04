import { Suspense } from 'react';
import { SourcePortalFallback } from '@/components/SourcePortalShell';
import { VerifiedSubjectDetailView } from '@/components/VerifiedSubjectDetailView';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '可信工商档案 · 机构与登记主体映射详情',
  description: '查看该机构的统一社会信用代码、工商登记字段、机构侧记录与映射判定依据。',
};

export default function VerifiedSubjectDetailPage() {
  return <div className="source-detail source-detail-subject">
    <Suspense fallback={<SourcePortalFallback detail label="可信工商档案" backHref={sitePath('/quanguo/gongshang/')} />}>
      <VerifiedSubjectDetailView />
    </Suspense>
  </div>;
}
