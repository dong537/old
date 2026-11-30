import { Suspense } from 'react';
import { EnterpriseArticleView } from '@/components/EnterpriseArticleView';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '企业登记资料说明正文 · 企查查导出快照',
  description: '查看企业登记快照资料说明、逐项核对建议、来源文件及完整登记档案。',
};

export default function EnterpriseArticlePage() {
  return <Suspense fallback={<div className="notice" role="status">正在载入企业登记资料说明。<a href={sitePath('/quanguo/zhuti/wenzhang/')} className="underlink ml-2">返回文章列表</a></div>}><EnterpriseArticleView /></Suspense>;
}
