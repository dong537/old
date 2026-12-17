'use client';

import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import type {
  CommunityFacilityCityIndex,
  CommunityFacilityManifest,
  CommunityFacilityRecord,
} from '@/lib/community-facility-types';
import { filterCommunityFacilities, pageCommunityFacilities } from '@/lib/community-facility-query';
import { sitePath } from '@/lib/site-path';
import { DirectoryNavigation, navigateDirectory } from './DirectoryNavigation';
import { DirectoryPager } from './DirectoryUi';

const pageSize = 10;

export type {
  CommunityFacilityManifest,
  CommunityFacilityRecord,
} from '@/lib/community-facility-types';

interface DirectorySelection {
  provinceSlug: string;
  citySlug: string;
  query: string;
  page: number;
}

interface CommunityFacilityDirectoryProps {
  manifest: CommunityFacilityManifest;
  initialRecords: CommunityFacilityRecord[];
}

function initialSelection(manifest: CommunityFacilityManifest): DirectorySelection {
  const province = manifest.provinces[0];
  const city = province?.cities[0];
  return {
    provinceSlug: province?.slug ?? '',
    citySlug: city?.slug ?? '',
    query: '',
    page: 1,
  };
}

function readSelectionFromUrl(
  search: string | undefined,
  manifest: CommunityFacilityManifest,
  fallback: DirectorySelection,
): DirectorySelection {
  const params = new URLSearchParams(search);
  const requestedProvince = params.get('province');
  const province = manifest.provinces.find(item => item.slug === requestedProvince)
    ?? manifest.provinces.find(item => item.slug === fallback.provinceSlug)
    ?? manifest.provinces[0];
  const requestedCity = params.get('city');
  const city = province?.cities.find(item => item.slug === requestedCity)
    ?? province?.cities.find(item => item.slug === fallback.citySlug)
    ?? province?.cities[0];
  const rawPage = params.get('page') ?? '1';
  const parsedPage = /^[1-9]\d*$/u.test(rawPage) ? Number(rawPage) : 1;
  const query = (params.get('q') ?? '').trim().slice(0, 80);

  return {
    provinceSlug: province?.slug ?? '',
    citySlug: city?.slug ?? '',
    query,
    page: Number.isSafeInteger(parsedPage) ? parsedPage : 1,
  };
}

function writeSelectionToUrl(selection: DirectorySelection, replace = false): void {
  const url = new URL(window.location.href);
  for (const key of ['province', 'city', 'q', 'page']) url.searchParams.delete(key);
  if (selection.provinceSlug) url.searchParams.set('province', selection.provinceSlug);
  if (selection.citySlug) url.searchParams.set('city', selection.citySlug);
  if (selection.query) url.searchParams.set('q', selection.query);
  if (selection.page > 1) url.searchParams.set('page', String(selection.page));
  const next = url.pathname + url.search + url.hash;
  if (next === window.location.pathname + window.location.search + window.location.hash) return;
  if (replace) window.history.replaceState(null, '', next);
  else navigateDirectory(next);
}

function displayAddress(record: CommunityFacilityRecord): string {
  if (record.addressStatus === 'suspect') return '地址存疑（源表信息不完整）';
  return record.address?.trim() || '原始记录未提供地址';
}

function CommunityFacilityDirectoryContent({
  manifest,
  initialRecords,
  query,
}: CommunityFacilityDirectoryProps & { query?: string }) {
  const fallback = useMemo(() => initialSelection(manifest), [manifest]);
  const selection = useMemo(() => readSelectionFromUrl(query, manifest, fallback), [fallback, manifest, query]);
  const [queryInput, setQueryInput] = useState(selection.query);
  const [cityData, setCityData] = useState<{ url: string; index: CommunityFacilityCityIndex } | null>(null);
  const [loadState, setLoadState] = useState<{ url: string; status: 'loading' | 'error'; message?: string } | null>(null);
  const [retry, setRetry] = useState(0);
  const cache = useRef(new Map<string, CommunityFacilityCityIndex>());
  const hasSearchParams = query !== undefined;

  const selectedProvince = manifest.provinces.find(item => item.slug === selection.provinceSlug)
    ?? manifest.provinces[0];
  const selectedCity = selectedProvince?.cities.find(item => item.slug === selection.citySlug)
    ?? selectedProvince?.cities[0];
  const selectedUrl = selectedCity?.url ?? '';
  const initialCityUrl = fallback.provinceSlug === selectedProvince?.slug
    ? manifest.provinces.find(item => item.slug === fallback.provinceSlug)?.cities
      .find(item => item.slug === fallback.citySlug)?.url
    : undefined;
  const isInitialCity = selectedUrl !== '' && selectedUrl === initialCityUrl;
  const cachedIndex = selectedUrl ? cache.current.get(selectedUrl) : undefined;
  const activeIndex = cityData?.url === selectedUrl ? cityData.index : cachedIndex;
  const partialInitialRecords = isInitialCity && !activeIndex ? initialRecords : [];
  const baseRecords = activeIndex?.records ?? partialInitialRecords;
  const isLoading = loadState?.url === selectedUrl && loadState.status === 'loading';
  const loadError = loadState?.url === selectedUrl && loadState.status === 'error'
    ? loadState.message ?? '该地区设施资料读取失败。'
    : null;

  useEffect(() => {
    setQueryInput(selection.query);
  }, [selection.query]);

  useEffect(() => {
    if (!hasSearchParams || !selectedUrl || cache.current.has(selectedUrl)) return;
    const controller = new AbortController();
    setLoadState({ url: selectedUrl, status: 'loading' });
    fetch(sitePath(selectedUrl), { signal: controller.signal, credentials: 'same-origin' })
      .then(async response => {
        if (!response.ok) throw new Error('设施资料暂时无法读取。');
        return await response.json() as CommunityFacilityCityIndex;
      })
      .then(index => {
        if (controller.signal.aborted) return;
        if (!Array.isArray(index.records) || index.records.length !== index.recordCount) {
          throw new Error('该地区设施资料校验失败。');
        }
        cache.current.set(selectedUrl, index);
        setCityData({ url: selectedUrl, index });
        setLoadState(null);
      })
      .catch(error => {
        if (controller.signal.aborted) return;
        setLoadState({
          url: selectedUrl,
          status: 'error',
          message: error instanceof Error ? error.message : '该地区设施资料读取失败。',
        });
      });
    return () => controller.abort();
  }, [hasSearchParams, retry, selectedUrl]);

  const matchingRecords = useMemo(() => {
    return filterCommunityFacilities(baseRecords, selection.query);
  }, [baseRecords, selection.query]);
  const canSearchCompleteSet = Boolean(activeIndex);
  const total = canSearchCompleteSet
    ? matchingRecords.length
    : selection.query
      ? 0
      : selectedCity?.count ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const page = Math.min(selection.page, pageCount);
  const visibleRecords = canSearchCompleteSet
    ? pageCommunityFacilities(matchingRecords, page, pageSize)
    : selection.query
      ? []
      : partialInitialRecords.slice((page - 1) * pageSize, page * pageSize);

  useEffect(() => {
    if (query === undefined) return;
    writeSelectionToUrl(canSearchCompleteSet ? { ...selection, page } : selection, true);
  }, [canSearchCompleteSet, page, query, selection]);

  function updateSelection(next: DirectorySelection) {
    writeSelectionToUrl(next);
  }

  function selectProvince(provinceSlug: string) {
    const province = manifest.provinces.find(item => item.slug === provinceSlug);
    const city = province?.cities[0];
    if (!province || !city) return;
    setQueryInput('');
    updateSelection({ provinceSlug: province.slug, citySlug: city.slug, query: '', page: 1 });
  }

  function selectCity(citySlug: string) {
    if (!selectedProvince?.cities.some(item => item.slug === citySlug)) return;
    setQueryInput('');
    updateSelection({ provinceSlug: selectedProvince.slug, citySlug, query: '', page: 1 });
  }

  function pageHrefFor(nextPage: number, keyword = selection.query): string {
    const params = new URLSearchParams();
    if (selectedProvince?.slug) params.set('province', selectedProvince.slug);
    if (selectedCity?.slug) params.set('city', selectedCity.slug);
    if (keyword) params.set('q', keyword);
    if (nextPage > 1) params.set('page', String(nextPage));
    return sitePath('/quanguo/shequ/' + (params.size ? '?' + params.toString() : ''));
  }

  return <DirectoryNavigation committedQuery={query}><div className="community-compact-directory flex min-w-0 flex-col gap-3">
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-1">
        <label htmlFor="community-province" className="text-[13px] font-semibold">省份</label>
        <select id="community-province" value={selectedProvince?.slug ?? ''} onChange={event => selectProvince(event.target.value)}
          className="min-h-11 w-full rounded-md border border-line bg-white px-3 text-[15px] focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20">
          {manifest.provinces.map(province => <option key={province.slug} value={province.slug}>{province.name}</option>)}
        </select>
      </div>
      <div className="flex min-w-0 flex-col gap-1">
        <label htmlFor="community-city" className="text-[13px] font-semibold">城市</label>
        <select id="community-city" value={selectedCity?.slug ?? ''} onChange={event => selectCity(event.target.value)}
          className="min-h-11 w-full rounded-md border border-line bg-white px-3 text-[15px] focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20">
          {selectedProvince?.cities.map(city => <option key={city.slug} value={city.slug}>{city.label}</option>)}
        </select>
      </div>
    </div>

    <form action={sitePath("/quanguo/shequ/")} method="get" role="search" aria-label="搜索所选城市的社区养老设施" data-search-focus-results className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
      {selectedProvince && <input type="hidden" name="province" value={selectedProvince.slug} />}
      {selectedCity && <input type="hidden" name="city" value={selectedCity.slug} />}
      <label htmlFor="community-query" className="sr-only">设施名称、地区或地址</label>
      <input id="community-query" name="q" type="search" value={queryInput} onChange={event => setQueryInput(event.target.value)}
        maxLength={80} placeholder="在所选城市搜设施名称、地区或地址" className="min-h-11 min-w-0 rounded-md border border-line bg-white px-3 text-[15px] focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/20" />
      <button type="submit" className="btn-primary min-h-11 px-5">搜索</button>
    </form>

    <section data-directory-results aria-busy={hasSearchParams && Boolean(selectedUrl) && !activeIndex && !loadError} aria-labelledby="community-results-title" className="min-w-0 border-t border-line">
      <div className="flex flex-wrap items-baseline justify-between gap-2 py-3">
        <h2 id="community-results-title" className="m-0 break-words text-[17px] font-semibold">{selectedProvince?.name} · {selectedCity?.label}</h2>
        <span className="text-[13px] text-sub" aria-live="polite">
          {activeIndex ? `共 ${total.toLocaleString('zh-CN')} 条` : `该地区 ${selectedCity?.count.toLocaleString('zh-CN') ?? 0} 条`}
        </span>
      </div>

      {isLoading && <p className="m-0 py-2 text-[13px] text-sub" role="status">
        正在读取该地区设施记录{partialInitialRecords.length > 0 && !selection.query
          ? `，当前先显示预载的 ${partialInitialRecords.length} 条记录。`
          : '…'}
      </p>}
      {loadError && <div className="flex flex-wrap items-center justify-between gap-3 border-y border-line py-3" role="alert">
        <p className="m-0 break-words text-[14px] text-caution">
          {loadError}{partialInitialRecords.length > 0 && !selection.query
            ? ` 当前只显示预载的 ${partialInitialRecords.length} 条记录。`
            : ''}
        </p>
        <button type="button" onClick={() => setRetry(value => value + 1)} className="btn-outline min-h-10 px-4">重试</button>
      </div>}

      {visibleRecords.length > 0 ? <ul className="compact-directory-grid m-0 list-none p-0" aria-label="社区养老服务设施记录">
        {visibleRecords.map(record => <li key={record.id} className="community-compact-record">
          <article className="min-w-0">
            <h3 className="m-0 break-words text-[16px] font-semibold leading-6 text-ink">{record.name}</h3>
            <dl className="mb-0 mt-1 grid min-w-0 gap-y-1 text-[13px] leading-5">
              <div className="flex min-w-0 gap-2"><dt className="shrink-0 text-sub">地区</dt><dd className="m-0 min-w-0 break-words text-body">{[record.province, record.city, record.district].filter(Boolean).join(' · ') || '来源记录未标注地区'}</dd></div>
              <div className="flex min-w-0 gap-2"><dt className="shrink-0 text-sub">地址</dt><dd className="m-0 min-w-0 break-words text-body">{displayAddress(record)}</dd></div>
              <div className="flex min-w-0 gap-2"><dt className="shrink-0 text-sub">类别</dt><dd className="m-0 min-w-0 break-words text-body">{record.facilityClass}</dd></div>
            </dl>
          </article>
        </li>)}
      </ul> : !isLoading && !loadError && canSearchCompleteSet ? <p className="m-0 border-t border-line py-5 text-[14px] text-sub">没有找到符合条件的设施记录。</p> : null}

      {canSearchCompleteSet && total > 0 && <DirectoryPager
        label="社区养老服务设施分页"
        page={page}
        pageCount={pageCount}
        hint={`每页 ${pageSize} 条`}
        hrefFor={pageHrefFor}
      />}
      {selection.query && <a href={pageHrefFor(1, '')} data-search-focus-results className="btn-outline mt-3 min-h-10 px-4">清除搜索</a>}
    </section>

    <p className="m-0 border-t border-line pt-3 text-[12px] leading-5 text-sub">
      来源：{manifest.source.publisher}《{manifest.source.title}》，资料时点 {manifest.source.asOf}。此名录为社区养老服务设施记录，不等同于养老机构备案或当前运营状态。
      {' '}<a href={manifest.source.url} target="_blank" rel="noreferrer" className="underlink">查看来源平台</a>
    </p>
  </div></DirectoryNavigation>;
}

function CommunityFacilityDirectoryWithParams(props: CommunityFacilityDirectoryProps) {
  const searchParams = useSearchParams();
  return <CommunityFacilityDirectoryContent {...props} query={searchParams?.toString() ?? ''} />;
}

export function CommunityFacilityDirectory(props: CommunityFacilityDirectoryProps) {
  return <Suspense fallback={<CommunityFacilityDirectoryContent {...props} />}>
    <CommunityFacilityDirectoryWithParams {...props} />
  </Suspense>;
}
