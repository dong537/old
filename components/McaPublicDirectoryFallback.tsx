import React from 'react';
import { filterPublicDirectory } from '@/components/mca-public-directory-filters';
import { NationalInstitutionCard } from './NationalInstitutionCard';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import type { McaCatalogIndexRecord } from '@/lib/mca-catalog-types';
import { sitePath } from '@/lib/site-path';

export function McaPublicDirectoryFallback({ records, total }: { records: McaCatalogIndexRecord[]; total: number }) {
  const result = filterPublicDirectory(records, new URLSearchParams());

  return <div className="grid min-w-0 gap-5">
    <section className="directory-filter-panel mca-directory-filter-panel mca-directory-filter-band" aria-labelledby="mca-fallback-search-title">
      <form action={sitePath('/quanguo/pingtai/')} method="get" role="search" className="grid min-w-0 gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
        <div className="min-w-0">
          <label id="mca-fallback-search-title" htmlFor="mca-fallback-keyword" className="label">机构名称或地址</label>
          <input id="mca-fallback-keyword" type="search" name="q" maxLength={80} placeholder="输入机构名称或所在地区" className="input mt-1 w-full min-w-0" />
        </div>
        <button type="submit" className="btn-primary min-h-11 w-full sm:w-auto">查询机构</button>
      </form>
    </section>
    <section className="mca-directory-results-column mca-directory-results-full" aria-label="全国机构名录结果">
    <div data-directory-results className="min-w-0">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-[#dfe5de] pb-3">
        <h2 className="m-0 text-[20px] font-semibold text-ink">名录结果</h2>
        <p className="m-0 text-sm text-body">共 <strong className="text-[20px] text-brand-dark">{total.toLocaleString('zh-CN')}</strong> 条历史记录</p>
      </div>
      <ul data-result-layout="horizontal-list" className="directory-results-list mca-directory-list national-catalogue-list" aria-label="民政部平台采集快照列表">
        {result.items.map(record => <li key={record.mcaId} className="min-w-0">
          <NationalInstitutionCard record={record} detailHref={record.detailPath ? sitePath(mcaPublicDetailHref(record.mcaId)) : null} />
        </li>)}
      </ul>
    </div>
    </section>
  </div>;
}
