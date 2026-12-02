import type { Metadata } from 'next';
import Link from 'next/link';
import { Suspense } from 'react';
import { PolicyListTabs } from '@/components/PolicyListTabs';
import {
  listSection,
  policyManifest,
} from '@/lib/policy-content';
import { buildPolicyDirectoryItems, type PolicyDirectoryType } from '@/lib/policy-directory';
import { policySections } from '@/lib/policy-content-types';

export const metadata: Metadata = {
  title: '政策与资讯 · 养老服务政策文件、法规、标准与动态',
  description: '整理全国养老服务信息平台刊载的政策文件、法律法规、标准规范与资讯动态，标注来源与发布时间，全文来自官方平台接口快照。',
};

export default function PolicyPage() {
  const items = buildPolicyDirectoryItems(policySections.flatMap((key) => listSection(key)));
  const totalCount = policyManifest.sections.filter((s) => s.key !== 'anquan').reduce((n, s) => n + s.count, 0);
  const counts = Object.fromEntries(policyManifest.sections.map((section) => [section.key, section.count])) as Partial<Record<PolicyDirectoryType, number>>;
  counts.all = new Set(items.map((item) => item.id)).size;

  return (
    <div className="policy-page">
      <nav className="policy-breadcrumb" aria-label="面包屑">
        <Link href="/">首页</Link><span aria-hidden="true">/</span><strong>政策与资讯</strong>
      </nav>
      <header className="policy-page-head">
        <div>
          <p>政策法规与养老资讯</p>
          <h1>政策与资讯</h1>
          <span>按真实栏目组织全国养老服务信息平台公开资料；政策查询与资讯阅读采用不同的信息层级。</span>
        </div>
        <Link href="/anquan/">进入安全教育专栏</Link>
      </header>
      <div className="policy-shell policy-page-body">
        <Suspense fallback={<p className="notice" role="status">正在载入政策与资讯目录…</p>}>
          <PolicyListTabs items={items} counts={counts} />
        </Suspense>
        <aside className="policy-source-note" aria-label="数据来源说明">
          <h2>数据口径</h2>
          <p>共收录 {totalCount} 条栏目记录，快照日期 {policyManifest.capturedAt}。同一资料可能同时出现在政策与资讯栏目；“全部资料”按资料编号合并展示，但不删除原始分类记录。</p>
          <p>标题、发布单位、文号、发布时间与正文来自全国养老服务信息平台公开接口快照。政策适用与办理请以发文机关及官方原文为准。</p>
        </aside>
      </div>
    </div>
  );
}
