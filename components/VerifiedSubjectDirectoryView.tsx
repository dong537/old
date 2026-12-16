'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import type { VerifiedSubjectIndex, VerifiedSubjectManifest } from '@/lib/verified-subject-types';
import {
  findVerifiedCity, loadVerifiedCityIndex, loadVerifiedSubjectManifest,
  searchVerifiedSubjects, verifiedSubjectListHref,
} from '@/lib/verified-subject-search';
import { verifiedSubjectTrustLabel } from '@/lib/verified-subject-dto';
import { sitePath } from '@/lib/site-path';
import { DirectoryPager, ListSkeleton } from './DirectoryUi';
import { DirectoryNavigation } from './DirectoryNavigation';

const listPath = '/quanguo/gongshang/';

type State =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: VerifiedSubjectManifest; index: VerifiedSubjectIndex | null; locationKey: string };

function detailHref(provinceSlug: string, citySlug: string, id: string, from: string): string {
  return sitePath(listPath + 'detail/?' + new URLSearchParams({ province: provinceSlug, city: citySlug, id, from }));
}

export function VerifiedSubjectDirectoryView() {
  const params = useSearchParams();
  const province = params.get('province') ?? '';
  const city = params.get('city') ?? '';
  const query = { q: params.get('q') ?? '', trust: params.get('trust') ?? '', page: params.get('page') ?? '1' };
  const locationKey = province + ':' + city;
  const [state, setState] = useState<State>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [draftProvince, setDraftProvince] = useState(province);

  useEffect(() => { setDraftProvince(province); }, [province]);

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: 'loading' });
    const load = async () => {
      const manifest = await loadVerifiedSubjectManifest(controller.signal);
      const location = findVerifiedCity(manifest, province, city);
      const index = location
        ? await loadVerifiedCityIndex(manifest, location.province.slug, location.city.slug, controller.signal)
        : null;
      if (!controller.signal.aborted) setState({ status: 'ready', manifest, index, locationKey });
    };
    void load().catch(error => {
      if (!controller.signal.aborted) {
        setState({ status: 'error', message: error instanceof Error ? error.message : '可信工商主体数据读取失败。' });
      }
    });
    return () => controller.abort();
  }, [locationKey, attempt, province, city]);

  if (state.status === 'loading' || (state.status === 'ready' && state.locationKey !== locationKey)) {
    return <ListSkeleton label="正在读取可信工商主体清单…" />;
  }
  if (state.status === 'error') {
    return <div className="notice" role="alert"><p className="m-0">{state.message}</p>
      <button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button>
      <a href={sitePath(listPath)} className="underlink ml-4">返回地区选择</a></div>;
  }

  const { manifest, index } = state;
  const location = findVerifiedCity(manifest, province, city);
  const provinceOptions = [...manifest.provinces].sort((left, right) => left.name.localeCompare(right.name, 'zh-CN'));
  const cityOptions = manifest.provinces.find(item => item.slug === draftProvince)?.cities ?? [];
  const invalidLocation = Boolean((province && !location) || (city && !location));
  const result = index && location ? searchVerifiedSubjects(index.records, query) : null;
  const returnTo = location ? verifiedSubjectListHref(location.province.slug, { ...query, city: location.city.slug }) : listPath;

  return <DirectoryNavigation><div className="directory-flow">
    <section className="directory-filter-band" aria-label="查找条件">
      <details open className="filter-panel directory-filter-panel">
        <summary className="cursor-pointer text-[16px] font-semibold text-ink">查找条件</summary>
        <div className="mt-4 flex flex-col gap-4 border-t border-hair pt-4">
          <form action={sitePath(listPath)} method="get" aria-label="选择省份和城市" className="flex flex-col gap-3">
            <div className="flex min-w-0 flex-col gap-1">
              <label htmlFor="vs-province" className="text-[13px] font-semibold">省级地区</label>
              <select id="vs-province" name="province" value={draftProvince} onChange={event => setDraftProvince(event.target.value)} className="input">
                <option value="">选择省份</option>
                {provinceOptions.map(item => <option key={item.slug} value={item.slug}>{item.name}（{item.count.toLocaleString('zh-CN')} 条）</option>)}
              </select>
            </div>
            <div className="flex min-w-0 flex-col gap-1">
              <label htmlFor="vs-city" className="text-[13px] font-semibold">城市</label>
              <select key={draftProvince} id="vs-city" name="city" defaultValue={draftProvince === province ? city : ''} disabled={!draftProvince} className="input disabled:bg-page disabled:text-sub">
                <option value="">选择城市</option>
                {cityOptions.map(item => <option key={item.slug} value={item.slug}>{item.name}（{item.count.toLocaleString('zh-CN')} 条）</option>)}
              </select>
            </div>
            <button type="submit" className="btn-primary w-full">查看记录</button>
          </form>
          {result && <form key={[location?.province.slug, location?.city.slug, result.q, result.trust].join('|')} action={sitePath(listPath)} method="get" role="search" aria-label="检索可信工商主体" className="flex flex-col gap-3 border-t border-hair pt-4">
            <input type="hidden" name="province" value={location?.province.slug ?? ''} />
            <input type="hidden" name="city" value={location?.city.slug ?? ''} />
            <div className="flex min-w-0 flex-col gap-1">
              <label htmlFor="vs-q" className="text-[13px] font-semibold">机构名称或代码</label>
              <input id="vs-q" name="q" type="search" defaultValue={result.q} maxLength={60} placeholder="输入机构名称、区县或统一社会信用代码" className="input" />
            </div>
            <div className="flex min-w-0 flex-col gap-1">
              <label htmlFor="vs-trust" className="text-[13px] font-semibold">可信层级</label>
              <select id="vs-trust" name="trust" defaultValue={result.trust} className="input">
                <option value="">全部层级</option>
                <option value="verified">含工商档案</option>
                <option value="code-only">仅代码已核</option>
              </select>
            </div>
            <button type="submit" className="btn-primary w-full">检索记录</button>
          </form>}
        </div>
      </details>
    </section>
    <div data-directory-results className="directory-results">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
        <span className="text-sm text-sub">可信工商主体与机构映射</span>
        <a href={sitePath('/quanguo/zhuti/')} className="inline-flex min-h-11 items-center text-sm font-semibold text-brand">登记主体候选目录 →</a>
      </div>
      <div className="notice"><p className="m-0">本目录只收录登记渠道为工商、且 18 位统一社会信用代码由两个独立来源同时给出的机构，共 {manifest.rowCount.toLocaleString('zh-CN')} 条，其中 {manifest.verifiedCount.toLocaleString('zh-CN')} 条取得工商档案。代码一致不等于机构当前在营，请结合登记状态与民政备案核对。</p></div>
      {invalidLocation && <div className="notice" role="alert">省市参数无效，请重新选择列表中的省份和城市。<a href={sitePath(listPath)} className="underlink ml-2">清除地区条件</a></div>}
      {!location && !invalidLocation && <div className="card p-6">
        <h2 className="m-0 text-lg font-semibold">选择省份和城市</h2>
        <p className="mt-2 text-body">主表 {manifest.source.rowCount.toLocaleString('zh-CN')} 行中，登记渠道为工商的有 {manifest.rowCount.toLocaleString('zh-CN')} 条通过双源同码门槛；{manifest.withheldCount} 条因同名异主体或仅相似度推断被剔除。数据按省市分文件读取，不会一次加载全国全部记录。</p>
      </div>}
      {result && location && <>
        {(result.q || result.trust) && <p className="m-0 text-[13px] text-sub">当前条件：{[result.q, result.trust === 'verified' ? '含工商档案' : result.trust === 'code-only' ? '仅代码已核' : ''].filter(Boolean).join(' · ')} · <a href={sitePath(verifiedSubjectListHref(location.province.slug, { city: location.city.slug }))} className="underlink">清除筛选</a></p>}
        {result.issues.length > 0 && <div className="notice" role="status">{result.issues.join(' ')}<a href={sitePath(verifiedSubjectListHref(location.province.slug, { city: location.city.slug }))} className="underlink ml-2">查看当前城市全部记录</a></div>}
        <div className="results-heading">
          <p className="m-0 text-[15px]" role="status" aria-live="polite">{location.province.name} · {location.city.name} · 匹配 <b>{result.total}</b> 条机构</p>
          <span className="text-[13px] text-sub">按省份、城市、机构名排序</span>
        </div>
        {result.total === 0
          ? <div className="card p-8 text-center"><h2 className="m-0 text-lg font-semibold">没有找到记录</h2><p className="mt-2 text-body">缩短关键词或放宽可信层级后重试。</p><a href={sitePath(verifiedSubjectListHref(location.province.slug, { city: location.city.slug }))} className="btn-outline mt-3">查看当前城市全部记录</a></div>
          : <ul className="m-0 flex list-none flex-col gap-3 p-0" aria-label="可信工商主体列表">{result.items.map(item => {
            const href = detailHref(location.province.slug, location.city.slug, item.id, returnTo);
            return <li key={item.id} className="min-w-0"><article className="record-card directory-result-card">
              <div className="flex flex-col gap-3 px-5 py-4 sm:py-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="m-0 min-w-0 break-words text-[18px] font-semibold leading-snug"><a href={href} className="text-ink no-underline hover:text-brand">{item.name}</a></h3>
                  <span className={'tag shrink-0 ' + (item.trust === 'verified' ? '' : 'text-caution')}>{item.trust === 'verified' ? '含工商档案' : '仅代码已核'}</span>
                </div>
                <p className="m-0 text-[14px] text-body">地区：{location.province.name} · {location.city.name}{item.district ? ' · ' + item.district : ''}</p>
                <p className="m-0 break-all text-[14px] text-body">统一社会信用代码：{item.creditCode}</p>
              </div>
              <footer aria-label="来源与核对" className="record-evidence">
                <span className="min-w-0 break-words">{verifiedSubjectTrustLabel(item.trust)} · 快照 <time dateTime={manifest.exportedAt}>{manifest.exportedAt}</time></span>
                <a href={href} className="inline-flex min-h-11 items-center font-semibold">查看工商档案 →</a>
              </footer>
            </article></li>;
          })}</ul>}
        {result.total > 0 && <DirectoryPager label="可信工商主体分页" page={result.page} pageCount={result.pageCount} hint="每页 10 条" hrefFor={next => sitePath(verifiedSubjectListHref(location.province.slug, { ...query, city: location.city.slug, page: next }))} />}
        <div className="card p-4">
          <h2 className="m-0 text-base font-semibold">两档可信层级</h2>
          <p className="mb-0 mt-1 text-[14px] text-body">“含工商档案”表示代码与工商登记字段同时可用；“仅代码已核”表示两个来源给出了同一代码，但工商池未返回该主体的档案字段，页面不会补造法定代表人、注册资本等信息。</p>
        </div>
      </>}
      <div className="technical-trace"><p>来源：养老机构主表历史资料，资料日期 {manifest.exportedAt}。仅展示登记渠道为工商且双源同码的记录；联系方式不展示。<a href={sitePath('/rules/#sources')} className="underlink ml-1">查看来源与方法 →</a></p>
      </div>
    </div>
  </div></DirectoryNavigation>;
}
