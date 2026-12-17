import type { PolicyDirectoryItem } from './policy-directory';
import { matchesSearchFields, searchTerms } from './search-keywords';

export interface SafetyDirectoryResult {
  q: string;
  page: number;
  pageCount: number;
  total: number;
  items: PolicyDirectoryItem[];
}

export function querySafetyDirectory(
  sourceItems: PolicyDirectoryItem[],
  query: { q?: string; page?: string | number },
  pageSize = 10,
): SafetyDirectoryResult {
  const q = String(query.q ?? '').trim().slice(0, 80);
  const terms = searchTerms(q);
  const filtered = terms.length
    ? sourceItems.filter(item => matchesSearchFields(terms, [item.title]))
    : sourceItems;
  const sorted = [...filtered].sort((a, b) =>
    (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '') || a.title.localeCompare(b.title, 'zh-CN'),
  );
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const requested = Number.parseInt(String(query.page ?? 1), 10);
  const page = Number.isFinite(requested) ? Math.min(Math.max(requested, 1), pageCount) : 1;
  const start = (page - 1) * pageSize;
  return { q, page, pageCount, total: sorted.length, items: sorted.slice(start, start + pageSize) };
}

export function officialSafetyLink(item: Pick<PolicyDirectoryItem, 'id' | 'fileId' | 'fileName'>): {
  href: string;
  label: string;
  exact: boolean;
} {
  const file = item.fileName || item.fileId || '';
  if (/\.mp4(?:$|\?)/i.test(file)) {
    return {
      href: `https://yanglao.mca.gov.cn/#/index/fireSafetyPublicityDetail?id=${encodeURIComponent(item.id)}`,
      label: '查看官方内容',
      exact: true,
    };
  }
  return {
    href: 'https://yanglao.mca.gov.cn/#/index/safetyEducation',
    label: '到官方栏目核对',
    exact: false,
  };
}
