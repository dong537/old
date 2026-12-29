'use client';

import { useState, type FormEvent } from 'react';
import { findEditorialInstitutionCandidates, type EditorialInstitutionCandidateResult } from '@/lib/editorial-institution-search';
import { loadMcaCatalogSearchIndex } from '@/lib/mca-catalog-client';
import { sitePath } from '@/lib/site-path';
import type { McaCatalogIndexRecord, McaCatalogManifest } from '@/lib/mca-catalog-types';

const matchLabels = { exact: '名称一致', contains: '名称包含', token: '关键词命中' } as const;

export function EditorialInstitutionPicker({ manifest }: { manifest: McaCatalogManifest }) {
  const [query, setQuery] = useState('');
  const [records, setRecords] = useState<McaCatalogIndexRecord[] | null>(null);
  const [result, setResult] = useState<EditorialInstitutionCandidateResult | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setCopiedId('');
    if (!query.trim()) {
      setResult(findEditorialInstitutionCandidates([], query));
      return;
    }
    setLoading(true);
    try {
      const catalog = records ?? await loadMcaCatalogSearchIndex(manifest);
      if (!records) setRecords(catalog);
      setResult(findEditorialInstitutionCandidates(catalog, query));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '机构目录暂时无法读取，请稍后重试。');
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  async function copyId(institutionId: string) {
    try {
      await navigator.clipboard.writeText(institutionId);
      setCopiedId(institutionId);
    } catch {
      setError('浏览器未允许复制，请手动选择并复制机构 ID。');
    }
  }

  return <section className="card grid gap-5 p-5" aria-labelledby="editorial-institution-picker-title">
    <div>
      <p className="m-0 text-sm font-semibold text-brand-dark">可选机构查询</p>
      <h2 id="editorial-institution-picker-title" className="mt-1 text-xl font-semibold text-ink">按机构名称查找候选</h2>
      <p className="mt-2 mb-0 text-sm leading-6 text-body">输入机构名称可查找公开候选并复制 ID。查不到或不填写机构 ID 也可以直接发布文章。填写 ID 后，文章会按该值尝试关联机构详情页。</p>
    </div>
    <form onSubmit={submit} role="search" aria-label="按机构名称查找投稿候选" className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
      <div>
        <label htmlFor="editorial-institution-name" className="label">机构名称</label>
        <input id="editorial-institution-name" type="search" value={query} onChange={event => setQuery(event.currentTarget.value)} maxLength={120} placeholder="例如：北京安康养老院" className="input mt-1 w-full" autoComplete="off" />
      </div>
      <button type="submit" className="btn-primary min-h-11" disabled={loading}>{loading ? '正在查找…' : '查找候选机构'}</button>
    </form>
    {error && <p className="m-0 rounded border border-caution-line bg-caution-bg px-3 py-2 text-sm text-caution" role="alert">{error}</p>}
    {result && <div className="grid gap-3" aria-live="polite">
      {result.issues.length > 0 && <p className="m-0 text-sm text-sub" role="status">{result.issues.join(' ')}</p>}
      {result.total > 0 && <p className="m-0 text-sm text-body" role="status">找到 {result.total.toLocaleString('zh-CN')} 个有公开详情的候选，以下显示前 {result.candidates.length} 个。</p>}
      {result.truncated && <p className="m-0 text-sm text-caution">候选超过显示上限，请补充更完整的机构名称后再次查找。</p>}
      {result.candidates.length > 0 ? <ol className="m-0 grid list-none gap-3 p-0">
        {result.candidates.map(candidate => <li key={candidate.institutionId} className="rounded border border-line bg-page p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <h3 className="m-0 text-base font-semibold text-ink">{candidate.name}</h3>
              <p className="mt-1 mb-0 text-sm text-sub">{candidate.region ?? '地区未提供'} · {matchLabels[candidate.match]}</p>
            </div>
            <a href={sitePath(candidate.detailHref)} className="underlink shrink-0 text-sm" target="_blank" rel="noopener noreferrer">打开机构详情 ↗</a>
          </div>
          <p className="mt-3 mb-0 text-sm text-body">地址：{candidate.address ?? '未提供'}</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <code className="min-w-0 break-all rounded bg-[#f4efeb] px-2 py-1 text-xs text-body">{candidate.institutionId}</code>
            <button type="button" className="btn-outline min-h-9 px-3 text-sm" onClick={() => copyId(candidate.institutionId)}>{copiedId === candidate.institutionId ? '已复制' : '复制机构 ID'}</button>
          </div>
        </li>)}
      </ol> : result.issues.length === 0 && <p className="m-0 rounded border border-line bg-page px-3 py-3 text-sm text-body">没有找到有公开详情的候选。请尝试更完整的机构名称。</p>}
    </div>}
    <p className="m-0 border-t border-line pt-4 text-sm leading-6 text-sub">文章上传方式见<a className="underlink" href="https://github.com/dong537/old/blob/main/docs/editorial-github-publishing.md" target="_blank" rel="noopener noreferrer">投稿指南</a>。同事直接将文件提交到 GitHub 仓库的 <code>content/editorial-inbox/</code> 目录即可。此页面不会保存 token，也不会直接写入仓库。</p>
  </section>;
}
