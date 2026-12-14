'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { findOfficialCity, findOfficialRecord, loadOfficialChunk, loadOfficialIndex, loadOfficialManifest } from '@/lib/national-official-search';
import type { NationalOfficialDetailRecord, NationalOfficialManifest } from '@/lib/national-official-types';
import { sitePath } from '@/lib/site-path';
import { NationalOfficialDetailContent } from './NationalOfficialDetailContent';
export { NationalOfficialDetailContent } from './NationalOfficialDetailContent';

type DetailState =
  | { status: 'loading' }
  | { status: 'invalid' }
  | { status: 'notfound' }
  | { status: 'error'; message: string }
  | { status: 'ready'; manifest: NationalOfficialManifest; record: NationalOfficialDetailRecord; cityName: string; lookupKey: string };


export function NationalOfficialDetailView() {
  const params = useSearchParams();
  const province = params.get('province') ?? '';
  const city = params.get('city') ?? '';
  const id = params.get('id') ?? '';
  const lookupKey = province + ':' + city + ':' + id;
  const [state, setState] = useState<DetailState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!/^[a-z0-9-]{1,80}$/.test(id) || !/^[a-z0-9-]{1,80}$/.test(province) || !/^[a-z0-9-]{1,80}$/.test(city)) {
      setState({ status: 'invalid' });
      return;
    }
    const controller = new AbortController();
    setState({ status: 'loading' });
    loadOfficialManifest(controller.signal).then(async manifest => {
      const location = findOfficialCity(manifest, province, city);
      if (!location) {
        if (!controller.signal.aborted) setState({ status: 'invalid' });
        return;
      }
      const index = await loadOfficialIndex(manifest, province, city, controller.signal);
      const indexed = findOfficialRecord(index.records, id);
      if (!indexed) {
        if (!controller.signal.aborted) setState({ status: 'notfound' });
        return;
      }
      const chunk = await loadOfficialChunk(manifest, index, indexed.chunk, controller.signal);
      const record = chunk.records.find(item => item.id === id);
      if (!record) throw new Error('官方来源详情与索引不一致。');
      if (!controller.signal.aborted) setState({ status: 'ready', manifest, record, cityName: location.city.name, lookupKey });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ status: 'error', message: error instanceof Error ? error.message : '官方来源详情读取失败。' });
    });
    return () => controller.abort();
  }, [lookupKey, attempt]);
  if (state.status === 'loading' || (state.status === 'ready' && state.lookupKey !== lookupKey)) return <div className="notice" role="status">正在加载官方来源详情…</div>;
  if (state.status === 'invalid' || state.status === 'notfound') return <div className="card p-8"><h1 className="m-0 text-xl font-semibold">{state.status === 'invalid' ? '地区或记录 ID 无效' : '未找到来源记录'}</h1><p className="mt-2 text-body">请从来源目录重新选择记录。</p><a href={sitePath('/quanguo/laiyuan/')} className="btn-outline mt-3">返回来源目录</a></div>;
  if (state.status === 'error') return <div className="notice" role="alert"><p className="m-0">{state.message}</p><button type="button" className="btn-outline mt-3" onClick={() => setAttempt(value => value + 1)}>重试读取</button><a href={sitePath('/quanguo/laiyuan/')} className="underlink ml-4">返回来源目录</a></div>;
  const detailPath = sitePath('/quanguo/laiyuan/detail/?' + new URLSearchParams({ province, city, id }));
  return <NationalOfficialDetailContent manifest={state.manifest} record={state.record} cityName={state.cityName} from={params.get('from')} detailPath={detailPath} />;
}
