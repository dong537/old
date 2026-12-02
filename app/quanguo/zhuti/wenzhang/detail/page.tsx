import { Suspense } from 'react';
import { EnterpriseArticleView } from '@/components/EnterpriseArticleView';
import { sitePath } from '@/lib/site-path';
import { SourcePortalFallback } from '@/components/SourcePortalShell';

export const metadata = {
  title: '企业登记资料说明正文 · 企查查导出快照',
  description: '查看企业登记快照资料说明、逐项核对建议、来源文件及完整登记档案。',
};

export default function EnterpriseArticlePage() {
  return <div className="source-detail source-detail-article"><Suspense fallback={<SourcePortalFallback detail label="企业登记资料说明正文" backHref={sitePath('/quanguo/zhuti/wenzhang/')} />}><EnterpriseArticleView /></Suspense></div>;
}
