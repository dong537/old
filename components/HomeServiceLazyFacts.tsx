'use client';

import React, { useState } from 'react';
import { homeServiceDetailPath, mapHomeServiceDetail, type HomeServiceDetailFacts } from '@/lib/national-home-services';
import { sitePath } from '@/lib/site-path';

type LoadState = { kind: 'idle' | 'loading' } | { kind: 'ready'; facts: HomeServiceDetailFacts } | { kind: 'error' };
const shown = (value: string | null) => value ?? '来源未公开';

export function HomeServiceLazyFacts({ id }: { id: string }) {
  const [state, setState] = useState<LoadState>({ kind: 'idle' });
  async function load() {
    if (state.kind !== 'idle') return;
    setState({ kind: 'loading' });
    try {
      const path = await homeServiceDetailPath(id);
      const response = await fetch(sitePath(path), { credentials: 'same-origin' });
      if (!response.ok) throw new Error('detail fetch failed');
      setState({ kind: 'ready', facts: mapHomeServiceDetail(await response.json(), id) });
    } catch { setState({ kind: 'error' }); }
  }
  return <details className="home-service-lazy browse-disclosure" onToggle={event => {
    if (event.currentTarget.open && state.kind === 'idle') void load();
  }}><summary>服务时间、范围与费用</summary>
    {state.kind === 'ready' ? <dl>
      <div><dt>服务时间</dt><dd>{shown(state.facts.serviceTime)}</dd></div><div><dt>服务范围</dt><dd>{shown(state.facts.serviceRange)}</dd></div><div><dt>范围说明</dt><dd>{shown(state.facts.serviceRangeNote)}</dd></div><div><dt>上门费用</dt><dd>{shown(state.facts.feeText)}</dd></div>
    </dl> : state.kind === 'error' ? <p role="status">详情暂时无法读取，可进入机构详情或官网原页核对。</p> : <p role="status">正在读取这家机构的公开详情…</p>}
  </details>;
}
