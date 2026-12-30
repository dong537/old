import { Suspense } from 'react';
import { SourcePortalFallback, SourcePortalShell } from '@/components/SourcePortalShell';
import { VerifiedSubjectDirectoryView } from '@/components/VerifiedSubjectDirectoryView';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';

export const metadata = portalMetadata({
  path: '/quanguo/gongshang/',
  title: '可信工商主体 · 双源同码的机构与登记主体映射',
  description: '收录登记渠道为工商、且统一社会信用代码由两个独立来源同时给出的养老机构，按省市检索并查看工商档案；代码一致不等于当前在营。',
});

export default function VerifiedSubjectDirectoryPage() {
  return <SourcePortalShell
    title="可信工商主体"
    category="第三方登记资料"
    lead="只收录登记渠道为工商、且 18 位统一社会信用代码由两个独立来源同时给出的机构。含工商档案与仅代码已核分开标注，联系方式不投影。">
    <Suspense fallback={<SourcePortalFallback label="正在载入可信工商主体清单" technicalHref={sitePath('/data/verified-subjects/manifest.v1.json')} />}>
      <VerifiedSubjectDirectoryView />
    </Suspense>
  </SourcePortalShell>;
}
