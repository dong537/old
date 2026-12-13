import { getPublishedImage } from '../../../../features/news/public'

export const dynamic = 'force-dynamic'
export const revalidate = 0

export async function GET(_request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const image = await getPublishedImage(id)
  if (!image) return new Response(null, { status: 404, headers: { 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } })
  const responseHeaders: Record<string, string> = {
    'Content-Type': image.mimeType,
    'Content-Disposition': 'inline',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  }
  if (typeof image.size === 'number') responseHeaders['Content-Length'] = String(image.size)
  return new Response(image.body, { headers: responseHeaders })
}
