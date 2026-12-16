'use client';

import { CompareToggle, CompareTray } from './McaCompareControls';

import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { mapMcaPreviewCard } from '@/lib/mca-preview-dto';
import type { McaPreviewResolved } from '@/lib/mca-preview-dto';
import { filterMcaPreviewRecords, MCA_PREVIEW_PAGE_SIZE } from '@/lib/mca-preview-ui';
import { mcaOfficialDetailHref } from '@/lib/mca-preview-ui';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { directoryBudgets, directoryConditions, directoryFilterLabel, directoryServices, filterPublicDirectory, publicDirectoryHref, removeDirectoryFilter, serviceLabels } from './mca-public-directory-filters';
import type { McaCatalogIndexRecord, McaCatalogManifest } from '@/lib/mca-catalog-types';
import { loadMcaCatalogPageShard, loadMcaCatalogRegionShard, loadMcaCatalogSearchIndex } from '@/lib/mca-catalog-client';
import { CatalogSnapshotMismatchError, claimCatalogReload } from '@/lib/mca-catalog-release';
import type { McaPublicIndexRecord } from '@/lib/mca-public-types';
import { sitePath } from '@/lib/site-path';
import { DirectoryPager, ListSkeleton } from './DirectoryUi';
import { DirectoryNavigation, navigateDirectory } from './DirectoryNavigation';

function resolvedText<T>(field: McaPreviewResolved<T>, format: (value: T) => string): string {
  if (field.state === 'conflict') return '观察值冲突，待核对';
  return field.value === null ? '采集快照未提供' : format(field.value);
}

function FilterForm({ records, result, globalProvinces, globalTypes, defaultCities, idPrefix }: {
  records: readonly McaPublicIndexRecord[]; result: ReturnType<typeof filterPublicDirectory<McaPublicIndexRecord>>;
  globalProvinces: string[]; globalTypes: string[]; defaultCities: Record<string, string>; idPrefix: string;
}) {
  const [province, setProvince] = useState(result.selected.province);
  const [city, setCity] = useState(result.selected.city);
  const [type, setType] = useState(result.selected.type);
  /** 地区与查询条件保留在 URL，复用当前已校验目录。 */
  const navigate = (next: URLSearchParams) => {
    navigateDirectory(sitePath(publicDirectoryHref(next, 1)));
  };
  const keepOtherConditions = (next: URLSearchParams) => {
    if (result.selected.q) next.set('q', result.selected.q);
    if (result.selected.budget) next.set('budget', result.selected.budget);
    if (result.selected.service) next.set('service', result.selected.service);
    return next;
  };
  /** 省份变化时才重算城市列表，避免每次渲染都全量扫描记录。 */
  const available = useMemo(() => {
    const draft = new URLSearchParams();
    if (province) draft.set('province', province);
    return filterMcaPreviewRecords(records, draft);
  }, [records, province]);
  const chooseProvince = (value: string) => {
    const defaultCity = value ? defaultCities[value] ?? '' : '';
    setProvince(value);
    setCity(defaultCity);
    setType('');
    const next = keepOtherConditions(new URLSearchParams());
    if (value) {
      next.set('province', value);
      if (defaultCity) next.set('city', defaultCity);
    }
    navigate(next);
  };
  const chooseCity = (value: string) => {
    setCity(value);
    setType('');
    if (province) {
      const next = keepOtherConditions(new URLSearchParams({ province }));
      if (value) next.set('city', value);
      navigate(next);
    }
  };
  const field = 'min-w-0';
  const control = 'input mt-1 w-full min-w-0';
  const group = 'm-0 grid min-w-0 grid-cols-1 gap-3 p-0 min-[360px]:grid-cols-2';
  const choice = (active: boolean) => 'directory-filter-choice' + (active ? ' is-active' : '');
  return <form id="directory-filters" data-filter-layout="horizontal" action={sitePath('/quanguo/pingtai/')} method="get" role="search" aria-label="检索民政部平台采集快照" className="directory-filter-form">
    <fieldset className={group + ' mca-directory-search lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.4fr)_auto]'}>
      <legend className="mb-3 p-0 text-base font-semibold text-ink">按地区或名称找机构</legend>
      <input type="hidden" name="province" value={province} />
      <input type="hidden" name="city" value={city} />
      <div className={field + ' min-[360px]:col-span-2 lg:col-span-1'}><label htmlFor={idPrefix + '-keyword'} className="label">机构名称或地址</label>
        <input id={idPrefix + '-keyword'} type="search" name="q" defaultValue={result.selected.q} maxLength={80} placeholder="例如：和平养老院" className={control} /></div>
      <button type="submit" className="btn-primary min-h-11 w-full self-end min-[360px]:col-span-2 sm:w-auto lg:col-span-1">查询机构</button>
    </fieldset>
    <fieldset className="directory-filter-row"><legend>省份</legend><div role="group" aria-label="省份筛选" className="directory-filter-options"><button type="button" aria-pressed={!province} className={choice(!province)} onClick={() => chooseProvince('')}>全部</button>{globalProvinces.map(value => <button key={value} type="button" aria-pressed={province === value} className={choice(province === value)} onClick={() => chooseProvince(value)}>{value}</button>)}</div></fieldset>
    <fieldset className="directory-filter-row"><legend>城市</legend><div role="group" aria-label="城市筛选" className="directory-filter-options"><button type="button" aria-pressed={!city} className={choice(!city)} disabled={!province} onClick={() => chooseCity('')}>{province ? '全省' : '请先选择省份'}</button>{available.cities.map(value => <button key={value} type="button" aria-pressed={city === value} className={choice(city === value)} onClick={() => chooseCity(value)}>{value}</button>)}</div></fieldset>
    <details className="directory-more-filters min-w-0 border-t border-line">
      <summary className="w-fit cursor-pointer py-3 text-sm font-semibold text-brand-dark">
        更多筛选
      </summary>
      <fieldset className={group + ' lg:grid-cols-3'}>
        <legend className="sr-only">按费用、服务和类型缩小范围</legend>
        <div className={field}><label htmlFor={idPrefix + '-budget'} className="label">参考月费上限</label>
          <select id={idPrefix + '-budget'} name="budget" defaultValue={result.selected.budget} className={control + ' directory-budget-picker'}>
            <option value="">不限月费</option>{directoryBudgets.map(([value,label]) => <option key={value} value={value}>{value === 'unknown' ? '缺失或待核对' : label.replace('月费上限 ', '')}</option>)}
          </select></div>
        <div className={field}><label htmlFor={idPrefix + '-service'} className="label">平台列示服务</label>
          <select id={idPrefix + '-service'} name="service" defaultValue={result.selected.service} className={control}>
            <option value="">不限服务</option>{directoryServices.map(([value,label]) => <option key={value} value={value}>{value === 'home' ? '上门养老服务' : label}</option>)}
          </select></div>
        <div className={field + ' min-[360px]:col-span-2 lg:col-span-1'}><label htmlFor={idPrefix + '-type'} className="label">原平台设施类型</label>
          <select id={idPrefix + '-type'} name="type" className={control} value={(province ? available.types : globalTypes).includes(type) ? type : ''} onChange={event => setType(event.target.value)}>
            <option value="">全部类型</option>{(province ? available.types : globalTypes).map(value => <option key={value} value={value}>{value}</option>)}
          </select></div>
      </fieldset>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <a href={sitePath('/quanguo/pingtai/')} className="underlink inline-flex min-h-11 items-center">重置条件</a>
        <button type="submit" className="btn-outline min-h-11 w-full sm:w-auto">应用筛选</button>
      </div>
    </details>
  </form>;
}

interface DirectoryResultAdjustments {
  filterParams?: URLSearchParams;
  total?: number;
  page?: number;
  pageCount?: number;
  provinces?: string[];
  types?: string[];
  issues?: string[];
}

export function McaPublicDirectoryContent({ records, params, globalProvinces, globalTypes, defaultCities, adjustments }: {
  records: readonly McaPublicIndexRecord[];
  params: URLSearchParams;
  globalProvinces?: string[];
  globalTypes?: string[];
  defaultCities?: Record<string, string>;
  adjustments?: DirectoryResultAdjustments;
}) {
  const filtered = filterPublicDirectory(records, adjustments?.filterParams ?? params);
  const provinceOptions = globalProvinces ?? filtered.provinces;
  const typeOptions = globalTypes ?? filtered.types;
  const cityDefaults = defaultCities ?? {};
  const result = {
    ...filtered,
    total: adjustments?.total ?? filtered.total,
    page: adjustments?.page ?? filtered.page,
    pageCount: adjustments?.pageCount ?? filtered.pageCount,
    provinces: adjustments?.provinces ?? filtered.provinces,
    types: adjustments?.types ?? filtered.types,
    issues: [...filtered.issues, ...(adjustments?.issues ?? [])],
  };
  const selected = new URLSearchParams();
  for (const key of directoryConditions) {
    if (result.selected[key]) selected.set(key, result.selected[key]);
  }

  const queryKey = params.toString();
  const qccSearchHref = result.total === 0 && result.selected.q
    ? sitePath('/quanguo/cankao/?q=' + encodeURIComponent(result.selected.q))
    : null;
  const conditions = directoryConditions.flatMap(key => {
    const value = selected.get(key);
    if (!value) return [];
    const label = key === 'budget' || key === 'service' ? directoryFilterLabel(key, value) : value;
    return [{ key, label }];
  });
  const focusFilters = () => {
    const form = document.getElementById('directory-filters');
    form?.scrollIntoView({ block: 'start' });
    form?.querySelector<HTMLInputElement>('input[type="search"]')?.focus({ preventScroll: true });
  };
  return <DirectoryNavigation><div className="mca-directory-layout mca-directory-flow">
    <section className="directory-filter-panel mca-directory-filter-panel mca-directory-filter-band" aria-label="机构筛选条件">
      <FilterForm key={queryKey} records={records} result={result} globalProvinces={provinceOptions} globalTypes={typeOptions} defaultCities={cityDefaults} idPrefix="mca-public-search" />
    </section>
    <div className="mca-directory-results-column mca-directory-results-full">
      <section data-directory-results className="min-w-0" aria-label="养老机构查询结果" aria-describedby="directory-result-count">
        {result.issues.length > 0 && <div className="notice" role="status">{result.issues.join(' ')} <a href={sitePath('/quanguo/pingtai/')} className="underlink">清除条件</a></div>}
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-[#dfe5de] pb-3"><h2 className="m-0 text-[20px] font-semibold text-ink">养老机构查询</h2><p id="directory-result-count" className="m-0 text-sm text-body" role="status">共 <strong className="text-[20px] text-brand-dark">{result.total.toLocaleString('zh-CN')}</strong> 家 · 第 {result.page}/{result.pageCount} 页</p><button type="button" onClick={focusFilters} className="underlink inline-flex min-h-11 items-center text-sm md:ml-auto">修改筛选 ↑</button></div>
        <CompareTray from={publicDirectoryHref(selected, result.page)} />
        {conditions.length > 0 &&
          <div className="mb-4 flex flex-wrap items-center gap-2 text-[13px] text-body"><span>当前条件：</span>
            {conditions.map(({ key, label }) => <a key={key} href={sitePath(removeDirectoryFilter(selected, key))}
              aria-label={'移除筛选：' + label} title={'移除 ' + label}
              className="inline-flex min-h-11 max-w-full items-center gap-2 rounded border border-brand-line bg-brand-tint px-2.5 text-brand-dark no-underline hover:border-brand focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand">
              <span className="min-w-0 break-words">{label}</span><span aria-hidden="true" className="shrink-0 text-base">×</span>
            </a>)}
            <a href={sitePath('/quanguo/pingtai/')} className="ml-auto inline-flex min-h-11 items-center underline-offset-4 hover:underline">清除条件</a>
          </div>}
        {result.total === 0 ? <div className="card p-6" data-directory-state="empty"><h3 className="m-0 text-lg font-semibold">当前条件未找到记录</h3><p className="mt-2 text-body">试试放宽月费或服务条件，或调整地区、关键词；未采到不代表当地没有机构。</p><button type="button" onClick={focusFilters} className="btn-primary mr-3">调整筛选</button><a href={sitePath('/quanguo/pingtai/')} className="btn-outline">清除条件</a>{qccSearchHref && <p className="mb-0 mt-4 border-t border-line pt-4 text-sm text-body">也可在企查查来源线索中查找 <a href={qccSearchHref} className="underlink font-semibold">{result.selected.q}</a></p>}</div> :
          <ul data-result-layout="horizontal-list" className="directory-results-list mca-directory-list" aria-label="民政部平台采集快照列表">{result.items.map(record => {
            const card = mapMcaPreviewCard(record);
            const services = serviceLabels(record);
            const csvRecord = 'sourceKind' in record && record.sourceKind === 'csv' ? record as Extract<McaCatalogIndexRecord, { sourceKind: 'csv' }> : null;
            const detailHref = record.detailPath ? sitePath(mcaPublicDetailHref(record.mcaId) + '?from=' + encodeURIComponent(publicDirectoryHref(selected, result.page))) : null;
            const feeState = !card.feeText ? 'missing' :
              card.feeText.includes('冲突') || (record.listedMonthlyFeeMin !== null && record.listedMonthlyFeeMax !== null && record.listedMonthlyFeeMin > record.listedMonthlyFeeMax) ? 'conflict' :
              card.feeWarning ? 'zero' : record.listedMonthlyFeeMin === null || record.listedMonthlyFeeMax === null ? 'partial' : 'complete';
            const feeText = feeState === 'missing' ? '价格未提供' : feeState === 'conflict' ? '费用资料有冲突' : card.feeText?.replace('（平台列示）', '');
            return <li key={record.mcaId} className="min-w-0"><article className="directory-result-card mca-directory-card mca-directory-row">
              <div className="mca-directory-row-content flex flex-1 flex-col gap-4 p-4 sm:p-5">
                <header className="mca-directory-row-heading min-w-0 border-b border-line pb-3">
                  <h3 className="m-0 break-words text-xl font-semibold leading-snug text-ink">{detailHref ? <a href={detailHref} className="text-ink no-underline hover:text-brand">{card.displayName}</a> : card.displayName}</h3>
                  <p className="mb-0 mt-1.5 text-sm text-sub">{card.displayRegion} <span aria-hidden="true">·</span> {card.displayType}</p>
                  <p className="mb-0 mt-1 break-words text-[13px] leading-5 text-body">详细地址：{card.displayAddress}</p>
                </header>
                <div className="mca-directory-row-facts grid min-w-0 gap-3 min-[560px]:grid-cols-[minmax(0,4fr)_minmax(0,5fr)]">
                  <div data-fee-state={feeState} className={'mca-directory-row-fee min-w-0 rounded border px-3 py-2.5 ' + (feeState === 'complete' ? 'border-brand-line bg-brand-tint/40' : feeState === 'missing' ? 'border-line bg-page' : 'border-caution-line bg-caution-bg')}>
                    <span className="block text-xs font-medium text-sub">参考月费</span>
                    <p className={'mb-0 mt-1 break-words font-semibold leading-snug ' + (feeState === 'complete' ? 'text-lg text-brand-dark' : 'text-sm text-ink')}>{feeText}</p>
                  </div>
                  <div className="mca-directory-row-services min-w-0 rounded border border-line px-3 py-2.5"><p className="m-0 break-words text-sm leading-6 text-body">平台列表服务类别：{services.length ? services.join('、') : resolvedText(record.serviceCategoryLabel, String)}</p></div>
                </div>
                <div className="mca-directory-row-bed-counts grid grid-cols-2 gap-x-3 gap-y-2 border-t border-[#edf0ec] pt-3 text-[13px] text-body"><p className="m-0">平台列示床位：<strong className="font-medium text-ink">{card.bedsText}</strong></p><p className="m-0">护理型床位：<strong className="font-medium text-ink">{card.nursingBedsText}</strong></p></div>
              </div>
              <footer className="mca-directory-row-actions flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-[#edf0ec] bg-[#fafcfa] px-4 py-2 sm:px-5"><span className="flex flex-wrap items-center gap-3"><CompareToggle pick={{ id: record.mcaId, name: card.displayName, source: csvRecord ? 'csv' : 'observed', detailPath: record.detailPath, observedAt: csvRecord?.csvUpdatedAtLocal ?? record.listObservedAtUtc?.latest ?? null }} />{detailHref && <a href={detailHref} className="font-semibold text-brand-dark no-underline hover:underline">查看机构详情 →</a>}</span><a href={mcaOfficialDetailHref(record.mcaId)} target="_blank" rel="noopener noreferrer" className="underlink inline-flex min-h-11 items-center whitespace-nowrap text-sm font-semibold">官网原页 ↗</a></footer>
            </article></li>;
          })}</ul>}
        {result.total > 0 && <DirectoryPager label="平台记录分页" page={result.page} pageCount={result.pageCount} hrefFor={next => sitePath(publicDirectoryHref(selected, next))} />}
      </section>
    </div>
  </div></DirectoryNavigation>;
}

interface McaDirectoryBootstrap {
  records: McaCatalogIndexRecord[];
  total: number;
  provinces: string[];
  types: string[];
}

type DirectoryReadyState = {
  status: 'ready';
  queryKey: string;
  records: McaCatalogIndexRecord[];
  adjustments?: DirectoryResultAdjustments;
};

type DirectoryLoadState =
  | { status: 'loading'; queryKey: string }
  | { status: 'error'; queryKey: string; message: string }
  | { status: 'snapshot-mismatch'; queryKey: string; message: string }
  | DirectoryReadyState;

function isDefaultDirectoryQuery(params: URLSearchParams): boolean {
  const keys = [...params.keys()];
  return keys.length === 0 || (keys.length === 1 && keys[0] === 'page' && params.get('page') === '1');
}

function bootstrapAdjustments(initialDirectory: McaDirectoryBootstrap): DirectoryResultAdjustments {
  return {
    total: initialDirectory.total,
    page: 1,
    pageCount: Math.max(1, Math.ceil(initialDirectory.total / MCA_PREVIEW_PAGE_SIZE)),
    provinces: initialDirectory.provinces,
    types: initialDirectory.types,
  };
}

function getPageRequest(params: URLSearchParams, manifest: McaCatalogManifest) {
  const values = params.getAll('page');
  if (values.length !== 1 || [...params.keys()].some(key => key !== 'page')) return null;
  const pageCount = Math.max(1, Math.ceil(manifest.recordCount / MCA_PREVIEW_PAGE_SIZE));
  let page = 1;
  const issues: string[] = [];
  const rawPage = values[0];
  if (!/^[1-9]\d*$/.test(rawPage) || !Number.isSafeInteger(Number(rawPage))) {
    issues.push('页码无效，已返回第 1 页。');
  } else if (Number(rawPage) > pageCount) {
    page = pageCount;
    issues.push('页码超出范围，已显示第 ' + pageCount + ' 页。');
  } else page = Number(rawPage);

  const recordStart = (page - 1) * MCA_PREVIEW_PAGE_SIZE;
  const reference = manifest.directory.pages[Math.floor(recordStart / manifest.directory.pageSize)];
  if (!reference) throw new Error('请求的全国分页不在目录分片清单中。');
  const localPage = Math.floor((recordStart - reference.start) / MCA_PREVIEW_PAGE_SIZE) + 1;
  return {
    reference,
    filterParams: new URLSearchParams({ page: String(localPage) }),
    adjustments: {
      total: manifest.recordCount,
      page,
      pageCount,
      issues,
    } satisfies DirectoryResultAdjustments,
  };
}

function initialDirectoryState(queryKey: string, initialDirectory: McaDirectoryBootstrap): DirectoryLoadState {
  const params = new URLSearchParams(queryKey);
  if (isDefaultDirectoryQuery(params)) return {
    status: 'ready', queryKey, records: initialDirectory.records,
    adjustments: bootstrapAdjustments(initialDirectory),
  };
  return { status: 'loading', queryKey };
}

export function McaPublicDirectoryView({ manifest, initialDirectory }: {
  manifest: McaCatalogManifest;
  initialDirectory: McaDirectoryBootstrap;
}) {
  const params = useSearchParams();
  const queryKey = params.toString();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<DirectoryLoadState>(() => initialDirectoryState(queryKey, initialDirectory));
  useEffect(() => {
    const currentParams = new URLSearchParams(queryKey);
    let active = true;
    if (isDefaultDirectoryQuery(currentParams)) {
      setState(initialDirectoryState(queryKey, initialDirectory));
      return () => { active = false; };
    }
    setState({ status: 'loading', queryKey });
    const load = async () => {
      try {
        const provinceValues = currentParams.getAll('province');
        const province = provinceValues.length === 1 ? provinceValues[0].trim() : '';
        const region = province ? manifest.directory.regions.find(reference => reference.key === province) : undefined;
        if (region) {
          const shard = await loadMcaCatalogRegionShard(manifest, province);
          if (active) setState({ status: 'ready', queryKey, records: shard.records,
            adjustments: { provinces: initialDirectory.provinces } });
          return;
        }

        const pageRequest = getPageRequest(currentParams, manifest);
        if (pageRequest) {
          const shard = await loadMcaCatalogPageShard(manifest, pageRequest.reference.page);
          if (active) setState({ status: 'ready', queryKey, records: shard.records,
            adjustments: { ...pageRequest.adjustments, filterParams: pageRequest.filterParams,
              provinces: initialDirectory.provinces, types: initialDirectory.types } });
          return;
        }

        const records = await loadMcaCatalogSearchIndex(manifest);
        if (active) setState({ status: 'ready', queryKey, records,
          adjustments: { provinces: initialDirectory.provinces, types: initialDirectory.types } });
      } catch (error) {
        if (!active) return;
        if (error instanceof CatalogSnapshotMismatchError) {
          try {
            if (claimCatalogReload(window.sessionStorage, manifest.snapshotId)) {
              window.location.reload();
              return;
            }
          } catch (storageError) {
            setState({ status: 'snapshot-mismatch', queryKey,
              message: '无法保存刷新状态：' + (storageError instanceof Error ? storageError.message : '浏览器存储不可用。') });
            return;
          }
          setState({ status: 'snapshot-mismatch', queryKey, message: error.message });
          return;
        }
        setState({ status: 'error', queryKey,
          message: error instanceof Error ? error.message : '平台采集索引读取失败。' });
      }
    };
    void load();
    return () => { active = false; };
  }, [queryKey, manifest.snapshotId, attempt, initialDirectory, manifest]);

  const currentState = state.queryKey === queryKey ? state : { status: 'loading' as const, queryKey };
  if (currentState.status === 'loading') return <div data-directory-state="loading" aria-busy="true"><p className="notice">正在读取当前筛选范围的机构目录，筛选条件会保留。</p><ListSkeleton label="正在加载平台采集快照…" /></div>;
  if (currentState.status === 'snapshot-mismatch') return <div className="notice" role="alert" data-directory-state="snapshot-mismatch">
    <p className="m-0 font-semibold">机构目录正在更新</p><p className="mb-0 mt-1 text-sm text-body">请刷新页面重新读取目录，原筛选条件会保留。</p>
    <div className="mt-3 flex flex-wrap items-center gap-3"><button type="button" className="btn-primary" onClick={() => window.location.reload()}>刷新页面</button>
    <a href="https://yanglao.mca.gov.cn/?#/index/institutionList" className="underlink inline-flex min-h-11 items-center" target="_blank" rel="noopener noreferrer">查看官方平台 ↗</a></div>
    <details className="mt-3 text-sm"><summary className="cursor-pointer">查看版本差异</summary><p className="m-0 mt-2 break-words">{currentState.message}</p></details>
  </div>;
  if (currentState.status === 'error') return <div className="notice" role="alert" data-directory-state="error">
    <p className="m-0 font-semibold">这次没能加载机构目录</p><p className="mb-0 mt-1 text-sm text-body">可以重试，原筛选条件会保留。也可以先去官方平台查找。</p>
    <div className="mt-3 flex flex-wrap items-center gap-3"><button type="button" className="btn-primary" onClick={() => setAttempt(value => value + 1)}>重试加载</button>
    <a href="https://yanglao.mca.gov.cn/?#/index/institutionList" className="underlink inline-flex min-h-11 items-center" target="_blank" rel="noopener noreferrer">查看官方平台 ↗</a></div>
    <details className="mt-3 text-sm"><summary className="cursor-pointer">查看加载错误</summary><p className="m-0 mt-2 break-words">{currentState.message}</p></details>
  </div>;
  const defaultCities = Object.fromEntries(manifest.directory.regions.flatMap(reference =>
    reference.key && reference.defaultCity ? [[reference.key, reference.defaultCity]] : []));
  return <McaPublicDirectoryContent records={currentState.records} params={new URLSearchParams(queryKey)}
    globalProvinces={initialDirectory.provinces} globalTypes={initialDirectory.types}
    defaultCities={defaultCities} adjustments={currentState.adjustments} />;
}
