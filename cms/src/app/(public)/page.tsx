import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { NewsDirectory } from '../../components/news/NewsDirectory'
import { categories, parseDirectoryQuery } from '../../features/news/projection'
import { listNews, publicOrigin } from '../../features/news/public'

export const dynamic = 'force-dynamic'
export const revalidate = 0
type PageProps = { searchParams: Promise<{ page?: string | string[]; category?: string | string[] }> }

function readQuery(params: Awaited<PageProps['searchParams']>) {
  try { return parseDirectoryQuery(params) } catch { notFound() }
}

export async function generateMetadata({ searchParams }: PageProps): Promise<Metadata> {
  const { page, category } = readQuery(await searchParams)
  const query = new URLSearchParams()
  if (category) query.set('category', category)
  if (page > 1) query.set('page', String(page))
  return {
    title: `${category ? categories[category] : '站内资讯'}${page > 1 ? ` · 第 ${page} 页` : ''}`,
    alternates: { canonical: `${publicOrigin}/zixun/${query.size ? `?${query}` : ''}` },
  }
}

export default async function NewsIndex({ searchParams }: PageProps) {
  const query = readQuery(await searchParams)
  const result = await listNews(query)
  if (query.page > 1 && query.page > result.totalPages) notFound()
  return <NewsDirectory {...result} category={query.category} />
}
