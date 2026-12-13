import { previewImage } from '@/features/news/preview'
export const dynamic = 'force-dynamic'
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const image = await previewImage(id, request.headers)
  const headers = { 'Cache-Control': 'private, no-store', 'X-Robots-Tag': 'noindex, nofollow', 'X-Content-Type-Options': 'nosniff' }
  if (!image) return new Response(null, { status: 404, headers })
  return new Response(image.body, { headers: { ...headers, 'Content-Type': image.mimeType } })
}
