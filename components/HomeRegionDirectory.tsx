'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { loadReferenceIndex, referenceRecordAddress, referenceRecordsWithDetailIds } from '@/lib/institution-reference-search';
import type { ReferenceIndex, ReferenceIndexRecord, ReferenceManifest } from '@/lib/institution-reference-types';

const recordsPerPage = 10;

type IndexLoadState =
  | { key: string; status: 'loading' }
  | { key: string; status: 'error'; message: string }
  | { key: string; status: 'ready' };

export function HomeRegionDirectory({ manifest, initialProvinceSlug, initialCitySlug, initialRecords }: {
  manifest: ReferenceManifest;
  initialProvinceSlug: string;
  initialCitySlug: string;
  initialRecords: (ReferenceIndexRecord & { detailId: string })[];
}) {
  const [selectedProvinceSlug, setSelectedProvinceSlug] = useState(initialProvinceSlug);
  const initialProvince = manifest.provinces.find(item => item.slug === initialProvinceSlug) ?? manifest.provinces[0];
  const [selectedCitySlug, setSelectedCitySlug] = useState(initialCitySlug || initialProvince.cities[0]?.slug || '');
  const [page, setPage] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const [loadedIndex, setLoadedIndex] = useState<{ key: string; index: ReferenceIndex } | null>(null);
  const [loadState, setLoadState] = useState<IndexLoadState | null>(null);

  const selectedProvince = useMemo(
    () => manifest.provinces.find(item => item.slug === selectedProvinceSlug) ?? manifest.provinces[0],
    [manifest.provinces, selectedProvinceSlug],
  );
  const selectedCity = selectedProvince.cities.find(item => item.slug === selectedCitySlug) ?? selectedProvince.cities[0];
  if (!selectedCity) return null;

  const locationKey = selectedProvince.slug + ':' + selectedCity.slug;
  const initialLocationKey = initialProvince.slug + ':' + (initialCitySlug || initialProvince.cities[0]?.slug || '');
  const isInitialFirstPage = locationKey === initialLocationKey && page === 1;
  const hasLoadedIndex = loadedIndex?.key === locationKey;
  const needsIndex = !isInitialFirstPage && !hasLoadedIndex;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const provinceSlug = params.get('province');
    const citySlug = params.get('city');
    const requestedPage = Number(params.get('page') ?? '1');
    const province = manifest.provinces.find(item => item.slug === provinceSlug);
    const city = province?.cities.find(item => item.slug === citySlug);
    if (!province || !city || !Number.isSafeInteger(requestedPage) || requestedPage < 1) return;

    setSelectedProvinceSlug(province.slug);
    setSelectedCitySlug(city.slug);
    setPage(Math.min(requestedPage, Math.max(1, Math.ceil(city.count / recordsPerPage))));
  }, [manifest]);

  useEffect(() => {
    if (!needsIndex) return;
    const controller = new AbortController();
    setLoadState({ key: locationKey, status: 'loading' });
    loadReferenceIndex(manifest, selectedProvince.slug, selectedCity.slug, controller.signal)
      .then(index => {
        if (controller.signal.aborted) return;
        setLoadedIndex({ key: locationKey, index });
        setLoadState({ key: locationKey, status: 'ready' });
      })
      .catch(error => {
        if (controller.signal.aborted) return;
        setLoadState({
          key: locationKey,
          status: 'error',
          message: error instanceof Error ? error.message : '机构线索读取失败。',
        });
      });
    return () => controller.abort();
  }, [attempt, locationKey, manifest, needsIndex, selectedCity.slug, selectedProvince.slug]);

  const pageCount = Math.max(1, Math.ceil(selectedCity.count / recordsPerPage));
  const records = isInitialFirstPage
    ? initialRecords.slice(0, recordsPerPage)
    : hasLoadedIndex
      ? referenceRecordsWithDetailIds(loadedIndex.index.records).slice((page - 1) * recordsPerPage, page * recordsPerPage)
      : [];
  const currentLoadState = loadState?.key === locationKey ? loadState : null;
  const isLoading = needsIndex && currentLoadState?.status !== 'error';
  const loadError = needsIndex && currentLoadState?.status === 'error' ? currentLoadState.message : null;

  function replaceDirectoryUrl(provinceSlug: string, citySlug: string, nextPage: number) {
    const url = new URL(window.location.href);
    url.searchParams.set('province', provinceSlug);
    url.searchParams.set('city', citySlug);
    url.searchParams.set('page', String(nextPage));
    url.hash = '';
    window.history.replaceState(window.history.state, '', url.pathname + url.search);
  }

  function selectProvince(provinceSlug: string) {
    const province = manifest.provinces.find(item => item.slug === provinceSlug);
    const firstCity = province?.cities[0];
    if (!province || !firstCity) return;
    setSelectedProvinceSlug(province.slug);
    setSelectedCitySlug(firstCity.slug);
    setPage(1);
    replaceDirectoryUrl(province.slug, firstCity.slug, 1);
  }

  function selectCity(citySlug: string) {
    setSelectedCitySlug(citySlug);
    setPage(1);
    replaceDirectoryUrl(selectedProvince.slug, citySlug, 1);
  }

  function selectPage(nextPage: number) {
    setPage(nextPage);
    replaceDirectoryUrl(selectedProvince.slug, selectedCity.slug, nextPage);
  }

  function recordHref(record: ReferenceIndexRecord & { detailId: string }): string {
    const returnPath = '/?' + new URLSearchParams({
      province: selectedProvince.slug,
      city: selectedCity.slug,
      page: String(page),
    }).toString();
    const query = new URLSearchParams({
      province: selectedProvince.slug,
      city: selectedCity.slug,
      id: record.detailId,
      from: returnPath,
    });
    return '/quanguo/cankao/detail/?' + query.toString();
  }

  return <div className="home-region-content">
    <div className="home-region-row">
      <h3 id="home-province-heading">省份</h3>
      <div className="home-province-options" role="group" aria-labelledby="home-province-heading">
        {manifest.provinces.map(province => <button key={province.slug} type="button"
          className="home-province-choice" aria-pressed={province.slug === selectedProvince.slug}
          onClick={() => selectProvince(province.slug)}>{province.name}</button>)}
      </div>
    </div>
    <div className="home-region-row home-city-row">
      <h3 id="home-city-heading">城市</h3>
      <div className="home-city-options" role="group" aria-labelledby="home-city-heading">
        {selectedProvince.cities.map(city => <button key={city.slug} type="button"
          className="home-city-choice" aria-pressed={city.slug === selectedCity.slug}
          onClick={() => selectCity(city.slug)}>{city.name}</button>)}
      </div>
    </div>

    <section className="home-region-results" aria-labelledby="home-region-results-title">
      <div className="home-region-results-heading">
        <h3 id="home-region-results-title">{selectedProvince.name} · {selectedCity.name}</h3>
        <span>{selectedCity.count.toLocaleString('zh-CN')} 条</span>
      </div>
      <p className="sr-only" aria-live="polite" aria-atomic="true">
        已选择 {selectedProvince.name}，{selectedCity.name}，共 {selectedCity.count} 条线索，第 {page} 页，共 {pageCount} 页。
      </p>

      {isLoading && <p className="home-region-state" role="status">正在读取机构线索…</p>}
      {loadError && <div className="home-region-error" role="alert">
        <p>{loadError}</p>
        <button type="button" onClick={() => setAttempt(value => value + 1)}>重试</button>
      </div>}
      {!isLoading && !loadError && records.length === 0 && <p className="home-region-state">该地区暂无线索。</p>}
      {!isLoading && !loadError && records.length > 0 && <ul className="home-region-result-list" aria-label="养老机构来源线索">
        {records.map(record => <li key={record.id}>
          <article className="home-region-result">
            <h4><Link href={recordHref(record)}>{record.name}</Link></h4>
            <dl>
              <div><dt>地区</dt><dd>{record.region}</dd></div>
              <div><dt>地址</dt><dd>{referenceRecordAddress(record) ?? '原表未提供'}</dd></div>
              <div><dt>床位</dt><dd>{record.beds.toLocaleString('zh-CN')} 张</dd></div>
            </dl>
          </article>
        </li>)}
      </ul>}

      {!isLoading && !loadError && selectedCity.count > recordsPerPage && <nav className="home-region-pagination" aria-label="机构线索分页">
        <button type="button" disabled={page === 1} onClick={() => selectPage(Math.max(1, page - 1))}>上一页</button>
        <span>第 {page} / {pageCount} 页</span>
        <button type="button" disabled={page === pageCount} onClick={() => selectPage(Math.min(pageCount, page + 1))}>下一页</button>
      </nav>}
    </section>
  </div>;
}
