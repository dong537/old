import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { cache } from 'react'
import { NewsStory } from '../../../components/news/NewsStory'
import { getNews, publicOrigin } from '../../../features/news/public'

export const dynamic = 'force-dynamic'
export const revalidate = 0
// React cache only deduplicates metadata/page reads within the same render request.
const readArticle = cache(getNews)
type PageProps = { params: Promise<{ slug: string }> }

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params
  const article = await readArticle(slug)
  if (!article) notFound()
  return {
    title: article.title,
    description: article.summary || undefined,
    alternates: { canonical: `${publicOrigin}/zixun/${encodeURIComponent(article.slug)}/` },
  }
}

export default async function NewsDetail({ params }: PageProps) {
  const { slug } = await params
  const article = await readArticle(slug)
  if (!article) notFound()
  return <NewsStory article={article} />
}
