import { headers } from 'next/headers'
import { notFound } from 'next/navigation'
import { previewArticle } from '@/features/news/preview'
import { NewsStory } from '@/components/news/NewsStory'
export const dynamic = 'force-dynamic'
export default async function PreviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const article = await previewArticle(id, await headers())
  if (!article) notFound()
  return <>
    <p><a href={`/zixun/admin/collections/news/${encodeURIComponent(id)}/`}>返回文章编辑</a></p>
    <NewsStory article={article} imageBase="/zixun/preview/media" preview />
  </>
}
