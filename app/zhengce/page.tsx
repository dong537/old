import { PortalCollection } from '@/components/PortalCollection';
import { portalCanonical } from '@/lib/portal-seo';
import type { Metadata } from 'next';
import { Suspense } from 'react';
import { PolicyListTabs, PolicyDirectoryHeading } from '@/components/PolicyListTabs';
import { PolicyDirectoryFallback } from '@/components/PolicyDirectoryFallback';
import {
  listSection,
  policyManifest,
} from '@/lib/policy-content';
import { buildPolicyDirectoryItems, type PolicyDirectoryType } from '@/lib/policy-directory';
import { policySections } from '@/lib/policy-content-types';

export const metadata: Metadata = {
  alternates:{canonical:portalCanonical('/zhengce/')},
  title: '政策与规范 · 养老服务政策文件、法规与标准',
  description: '整理全国养老服务信息平台刊载的政策文件、法律法规、标准规范与资讯动态，标注来源与发布时间，全文来自官方平台接口快照。',
};

export default function PolicyPage() {
  const items = buildPolicyDirectoryItems(policySections.flatMap((key) => listSection(key)));
  const totalCount = policyManifest.sections.filter((s) => s.key !== 'anquan').reduce((n, s) => n + s.count, 0);
  const counts = Object.fromEntries(policyManifest.sections.map((section) => [section.key, section.count])) as Partial<Record<PolicyDirectoryType, number>>;
  counts.all = new Set(items.map((item) => item.id)).size;

  return (
    <div className="policy-page">
      <Suspense fallback={<PolicyDirectoryHeading />}>
        <PolicyDirectoryHeading readCurrentType />
      </Suspense>
      <div className="policy-shell policy-page-body">
        <Suspense fallback={<PolicyDirectoryFallback items={items} counts={counts} />}>
          <PolicyListTabs items={items} counts={counts} />
        </Suspense>
        <aside className="policy-source-note" aria-label="数据来源说明">
          <h2>数据口径</h2>
          <p>共收录 {totalCount} 条栏目记录，快照日期 {policyManifest.capturedAt}。同一资料可能同时出现在政策与资讯栏目；“全部资料”按资料编号合并展示，但不删除原始分类记录。</p>
          <p>标题、发布单位、文号、发布时间与正文来自全国养老服务信息平台公开接口快照。政策适用与办理请以发文机关及官方原文为准。</p>
        </aside>
        <PortalCollection path="/zhengce/" name="养老服务政策与规范" description="查阅已归档的政策文件、法规、标准与官方资讯。" links={['apply','benefit','official']} />
      </div>
    </div>
  );
}
