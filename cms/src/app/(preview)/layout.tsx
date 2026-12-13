import type { Metadata } from 'next'
import '@/components/news/news.css'
export const metadata: Metadata = { title: '资讯预览', robots: { index: false, follow: false } }
export default function PreviewLayout({ children }: { children: React.ReactNode }) {
  return <html lang="zh-CN"><body><main className="news-shell">{children}</main></body></html>
}
