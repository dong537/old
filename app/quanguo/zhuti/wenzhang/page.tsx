import { Suspense } from 'react';
import { PageTitle } from '@/components/DirectoryUi';
import { EnterpriseArticleDirectoryView } from '@/components/EnterpriseArticleDirectoryView';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '企业登记资料说明 · 企查查导出快照',
  description: '按省市和企业名称查阅登记资料说明，核对来源快照、登记身份及仍待确认的运营关系。',
};

export default function EnterpriseArticleDirectoryPage() {
  return <div className="flex min-w-0 flex-col gap-6">
    <PageTitle title="企业登记资料说明" lead="依据企查查导出快照整理；登记资料不等于养老机构备案、当前服务或实际运营关系。" />
    <Suspense fallback={<div className="notice" role="status">正在载入企业资料文章列表。<a href={sitePath('/quanguo/zhuti/')} className="underlink ml-2">返回全国登记主体候选</a></div>}><EnterpriseArticleDirectoryView /></Suspense>
  </div>;
}
