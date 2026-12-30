import { Suspense } from 'react';
import { QccDetailView } from '@/components/QccDetailView';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '全国登记主体候选详情 · 企查查导出快照',
  description: '查看广东登记主体候选的公开登记字段、资料来源与日期；养老服务关联未逐条核实。',
  robots: { index: false, follow: true },
};

export default function QccSubjectDetailPage() {
  return <Suspense fallback={<div className="notice">正在载入登记详情。<a href={sitePath('/quanguo/zhuti/')} className="underlink">返回全国主体目录</a></div>}><QccDetailView /></Suspense>;
}

