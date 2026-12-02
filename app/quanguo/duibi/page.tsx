import React, { Suspense } from 'react';
import { McaCompareView } from '@/components/McaCompareView';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { sitePath } from '@/lib/site-path';

export const metadata = {
  title: '养老机构对比',
  description: '并排核对所选养老机构的历史费用、平台列示服务和资料来源。',
  robots: { index: false, follow: true },
};

export default function McaComparePage() {
  const manifest = mcaCatalogLoader.getManifest();
  return <div className="mca-compare-page">
    <nav aria-label="面包屑" className="compare-breadcrumb"><a href={sitePath('/')}>首页</a><span>›</span><a href={sitePath('/quanguo/pingtai/')}>养老机构</a><span>›</span><strong>价格与服务对比</strong></nav>
    <header className="compare-page-head">
      <p>养老机构查询辅助工具</p>
      <h1>价格与服务对比</h1>
      <span>把 2–3 家机构放在同一张表中核对。月费、日费和按次费用按原单位分列，不相加、不推算。</span>
    </header>
    <div className="compare-page-body"><Suspense fallback={<p role="status">正在读取本页已选机构…</p>}>
      <McaCompareView snapshots={{ csv: manifest.snapshotId, observed: manifest.observedSnapshotId }} />
    </Suspense></div>
  </div>;
}
