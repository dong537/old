'use client';

import { useSearchParams } from 'next/navigation';
import { safeOfficialReturnPath } from '@/lib/national-official-search';
import { sitePath } from '@/lib/site-path';

export function NationalOfficialReturnToList({ fallback }: { fallback: string }) {
  const from = useSearchParams().get('from');
  const href = from ? safeOfficialReturnPath(from) : fallback;
  return <a href={sitePath(href)} className="underlink text-sm">← 返回来源目录{href !== '/quanguo/laiyuan/' ? '（保留筛选）' : ''}</a>;
}
