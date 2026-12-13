'use client'

export default function NewsError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <div className="news-state">
    <h1>资讯暂时无法载入</h1>
    <p>本次读取未成功。可以重试，或稍后返回资讯目录。</p>
    <div className="news-state-actions"><button className="news-action" type="button" onClick={reset}>重新载入</button><a href="/zixun/">返回资讯目录</a></div>
  </div>
}
