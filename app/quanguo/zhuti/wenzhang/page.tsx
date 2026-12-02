import { Suspense } from 'react';
import { SourcePortalFallback, SourcePortalShell } from '@/components/SourcePortalShell';
import { EnterpriseArticleDirectoryView } from '@/components/EnterpriseArticleDirectoryView';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '企业登记资料说明 · 企查查导出快照',
  description: '按省市和企业名称查阅登记资料说明，核对来源快照、登记身份及仍待确认的运营关系。',
};

export default function EnterpriseArticleDirectoryPage() {
  return <SourcePortalShell title="企业登记资料说明" category="平台整理内容" lead="依据企查查导出快照整理；登记资料不等于养老机构备案、当前服务或实际运营关系。">
    <Suspense fallback={<SourcePortalFallback label="正在载入企业资料文章目录" backHref={sitePath('/quanguo/zhuti/')} />}><EnterpriseArticleDirectoryView /></Suspense>
  </SourcePortalShell>;
}
