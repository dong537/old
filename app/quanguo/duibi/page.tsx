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
      <p>候选机构核对</p>
      <h1>价格与服务对比</h1>
      <span>并排核对已选机构的费用、照护服务和设施，方便决定先联系哪一家。</span>
    </header>
    <div className="compare-page-body"><Suspense fallback={<p role="status">正在读取本页已选机构…</p>}>
      <McaCompareView snapshots={{ csv: manifest.snapshotId, observed: manifest.observedSnapshotId }} />
    </Suspense></div>
  </div>;
}
