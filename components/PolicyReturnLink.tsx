'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';

export function PolicyReturnLink({ className = '' }: { className?: string }) {
  const searchParams = useSearchParams();
  const candidate = searchParams.get('from') ?? '';
  const href = /^\/zhengce\/(?:\?|$)/.test(candidate) ? candidate : '/zhengce/';
  return <Link href={href} className={className}>← 返回原查询结果</Link>;
}
