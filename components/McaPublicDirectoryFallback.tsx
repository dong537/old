import { filterPublicDirectory, serviceLabels } from '@/components/mca-public-directory-filters';
import { mapMcaPreviewCard } from '@/lib/mca-preview-dto';
import { mcaOfficialDetailHref } from '@/lib/mca-preview-ui';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import type { McaCatalogIndexRecord } from '@/lib/mca-catalog-types';
import { sitePath } from '@/lib/site-path';

export function McaPublicDirectoryFallback({ records, total }: { records: McaCatalogIndexRecord[]; total: number }) {
  const result = filterPublicDirectory(records, new URLSearchParams());

  return <section className="mca-directory-results-column" aria-label="养老机构查询结果">
    <div data-directory-results className="min-w-0">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-[#dfe5de] pb-3">
        <h2 className="m-0 text-[20px] font-semibold text-ink">养老机构查询</h2>
        <p className="m-0 text-sm text-body">共 <strong className="text-[20px] text-brand-dark">{total.toLocaleString('zh-CN')}</strong> 家</p>
      </div>
      <ul data-result-layout="horizontal-list" className="directory-results-list mca-directory-list" aria-label="民政部平台采集快照列表">
        {result.items.map((record) => {
          const card = mapMcaPreviewCard(record);
          const services = serviceLabels(record);
          const detailHref = record.detailPath ? sitePath(mcaPublicDetailHref(record.mcaId)) : null;
          return <li key={record.mcaId} className="min-w-0">
            <article className="directory-result-card mca-directory-card">
              <div className="flex min-w-0 flex-1 flex-col gap-3 p-4 sm:p-5">
                <header className="min-w-0 border-b border-line pb-3">
                  <h3 className="m-0 break-words text-xl font-semibold leading-snug text-ink">
                    {detailHref ? <a href={detailHref} className="text-ink no-underline hover:text-brand">{card.displayName}</a> : card.displayName}
                  </h3>
                  <p className="mb-0 mt-1.5 text-sm text-sub">{card.displayRegion} <span aria-hidden="true">·</span> {card.displayType}</p>
                </header>
                <p className="m-0 break-words text-sm text-body">参考月费：{card.feeText ?? '价格未提供'}</p>
                <p className="m-0 break-words text-sm text-body">床位：{card.bedsText} · 护理型床位：{card.nursingBedsText}</p>
                <p className="m-0 break-words text-sm text-body">平台列示服务类别：{services.length ? services.join('、') : '未提供'}</p>
              </div>
              <footer className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-[#edf0ec] bg-[#fafcfa] px-4 py-2 sm:px-5">
                {detailHref && <a href={detailHref} className="font-semibold text-brand-dark no-underline hover:underline">查看机构详情</a>}
                <a href={mcaOfficialDetailHref(record.mcaId)} target="_blank" rel="noopener noreferrer" className="underlink inline-flex min-h-11 items-center whitespace-nowrap text-sm font-semibold">官网原页 ↗</a>
              </footer>
            </article>
          </li>;
        })}
      </ul>
    </div>
  </section>;
}
