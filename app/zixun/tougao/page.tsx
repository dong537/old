import type { Metadata } from 'next';
import Link from 'next/link';
import { EditorialInstitutionPicker } from '@/components/EditorialInstitutionPicker';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { sitePath } from '@/lib/site-path';

export const metadata: Metadata = {
  title: '文章投稿助手 · 查找关联机构',
  description: '投稿前按机构名称查找公开机构候选，确认稳定机构 ID 后编辑文章 JSON。',
  alternates: { canonical: sitePath('/zixun/tougao/') },
  robots: { index: false, follow: true },
};

export default function EditorialSubmissionPage() {
  return <div className="grid gap-6">
    <nav aria-label="当前位置" className="flex flex-wrap items-center gap-2 text-[13px] text-sub"><span>当前位置：</span><Link href="/">首页</Link><span aria-hidden="true">›</span><Link href="/zixun/wenzhang/">养老文章</Link><span aria-hidden="true">›</span><span>投稿助手</span></nav>
    <header className="grid gap-2">
      <p className="m-0 text-sm font-semibold text-brand-dark">养老文章</p>
      <h1 className="m-0 text-2xl font-semibold text-ink">文章投稿助手</h1>
      <p className="m-0 max-w-3xl text-body">可选地按名称查找机构并复制机构 ID，然后直接将文章提交到 GitHub 的 main 分支。文章无需填写固定字段、来源或机构信息。</p>
    </header>
    <EditorialInstitutionPicker manifest={mcaCatalogLoader.getManifest()} />
  </div>;
}
