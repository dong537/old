import { publicOrigin, sitemapEntries } from '../../../features/news/public'

export const dynamic = 'force-dynamic'
export const revalidate = 0

function escapeXML(value: string) {
  return value.replace(/[<>&"']/g, char => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' })[char]!)
}

export async function GET() {
  const entries = await sitemapEntries()
  const urls = [`<url><loc>${escapeXML(`${publicOrigin}/zixun/`)}</loc></url>`, ...entries.map(entry => {
    const modified = new Date(entry.updatedAt)
    if (Number.isNaN(modified.getTime())) throw new Error('资讯 sitemap 更新时间无效')
    return `<url><loc>${escapeXML(`${publicOrigin}/zixun/${encodeURIComponent(entry.slug)}/`)}</loc><lastmod>${modified.toISOString()}</lastmod></url>`
  })]
  return new Response(`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${urls.join('')}</urlset>`, { headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'no-store' } })
}
