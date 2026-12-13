import type { Metadata } from 'next';
import Link from 'next/link';
import { Suspense } from 'react';
import { SafetyDirectory } from '@/components/SafetyDirectory';
import { SafetyDirectoryFallback } from '@/components/SafetyDirectoryFallback';
import { listSection, policyManifest } from '@/lib/policy-content';
import { buildPolicyDirectoryItems } from '@/lib/policy-directory';

export const metadata: Metadata = {
  title: '安全教育 · 养老机构消防安全提示',
  description: '整理全国养老服务信息平台「安全教育」栏目的养老机构消防安全宣传内容，标注发布时间与来源。',
};

export default function SafetyPage() {
  const items = buildPolicyDirectoryItems(listSection('anquan'));

  return (
    <div className="safety-page">
      <nav className="policy-breadcrumb" aria-label="面包屑"><Link href="/">首页</Link><span aria-hidden="true">/</span><strong>安全教育</strong></nav>
      <header className="safety-page-head">
        <div><p>养老机构消防与日常安全</p><h1>安全教育</h1><span>整理官方平台公开的安全宣传资料，帮助机构从业者与家庭快速定位真实内容。</span></div>
        <Link href="/zhengce/">返回政策咨询</Link>
      </header>
      <div className="policy-shell safety-page-body">
        <Suspense fallback={<SafetyDirectoryFallback items={items} />}>
          <SafetyDirectory items={items} />
        </Suspense>
        <aside className="safety-source-note" aria-label="安全教育数据说明">
          <h2>资料说明</h2>
          <p>共 {items.length} 条，快照日期 {policyManifest.capturedAt}。现有数据仅提供标题、发布时间与文件信息，没有摘要、作者或细分类目，因此本页不补写相关字段。</p>
          <p>本站不托管视频文件。观看与使用请进入全国养老服务信息平台官方栏目，内容版权归原发布方。</p>
        </aside>
      </div>
    </div>
  );
}
