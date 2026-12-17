import type { Metadata } from 'next';
import Link from 'next/link';
import { Suspense } from 'react';
import { TopicBankDirectory } from '@/components/TopicBankDirectory';
import { TopicBankFallback } from '@/components/TopicBankFallback';
import { PageTitle } from '@/components/DirectoryUi';
import type { TopicBankManifest, TopicBankRecord } from '@/lib/topic-bank-types';
import manifestData from '@/public/data/topic-bank/manifest.v1.json';
import generalKnowledgeData from '@/public/data/topic-bank/general-knowledge.v1.json';

export const metadata: Metadata = {
  title: '全国文章选题库',
  description: '浏览养老服务全国文章选题规划，按分类、标题、问题、专题和地区查找。',
  robots: { index: false, follow: true },
};

const manifest = manifestData as TopicBankManifest;
const initialShard = generalKnowledgeData as {
  category: string;
  records: TopicBankRecord[];
};

export default function TopicBankPage() {
  return <div className="topic-planning-page flex min-w-0 flex-col gap-5">
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub">
      <Link href="/" className="no-underline hover:underline">首页</Link><span aria-hidden="true">/</span><span>文章选题库</span>
    </nav>
    <PageTitle title="全国文章选题库"
      lead={`共 ${manifest.totalCount.toLocaleString('zh-CN')} 条规划选题，可按分类、标题、问题、专题和地区查阅。选题仅用于内容规划，不代表相关文章已发布或机构情况已经核实。`}
      extra={<span className="text-[14px] text-sub">{manifest.categories.length} 个分类</span>} />
    <Suspense fallback={<TopicBankFallback manifest={manifest} />}>
      <TopicBankDirectory manifest={manifest} initialRecords={initialShard.records} />
    </Suspense>
  </div>;
}
