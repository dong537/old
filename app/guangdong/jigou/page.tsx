import { Suspense } from 'react';
import { PageTitle } from '@/components/DirectoryUi';
import { ProvinceDirectoryView } from '@/components/ProvinceDirectoryView';
import { provinceCatalog } from '@/lib/province-public';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';

export const metadata = portalMetadata({
  path: '/guangdong/jigou/',
  title: '广东养老相关官方来源记录 · 21市检索',
  description: '按广东21个地级市检索官方来源中的养老相关原文条目，查看证据类型、来源日期和资料期。来源记录不等于独立或当前在营养老机构。',
});

const cities = [...new Set(provinceCatalog.records.map(record => record.city))].sort((a, b) => a.localeCompare(b, 'zh-CN'));

export default function ProvinceDirectoryPage() {
  return <div className="flex flex-col gap-6">
    <PageTitle title="广东养老相关官方来源记录" lead={<>按 21 市查看公开来源中的原文名称条目。每条是待核线索，既不等于独立机构，也不证明当前在营；城市来源覆盖不代表全市全量。</>} />
    <Suspense fallback={<div className="notice"><p>正在加载城市检索。若页面一直没有显示筛选，请启用浏览器 JavaScript 后刷新。</p></div>}>
      <ProvinceDirectoryView records={provinceCatalog.records} cities={cities} />
    </Suspense>
    <p className="technical-trace">本站公开快照归档于 <time dateTime={provinceCatalog.archivedAt}>{provinceCatalog.archivedAt}</time>；归档日期不是每条来源的发布日期，也不是机构核验日期。详细口径见<a href={sitePath('/rules/#sources')} className="underlink ml-1">来源与方法</a>。</p>
  </div>;
}
