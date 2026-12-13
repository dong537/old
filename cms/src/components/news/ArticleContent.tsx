import React, { type ReactNode } from 'react'
import type { PublicNode } from '../../features/news/projection'

function renderNode(node: PublicNode, key: number, imageBase: string): ReactNode {
  const children = node.children?.map((child, index) => renderNode(child, index, imageBase))
  switch (node.type) {
    case 'root': return <React.Fragment key={key}>{children}</React.Fragment>
    case 'text': {
      const format = node.format || 0
      let text: ReactNode = node.text || ''
      if (format & 16) text = <code>{text}</code>
      if (format & 64) text = <sup>{text}</sup>
      else if (format & 32) text = <sub>{text}</sub>
      if (format & 8) text = <u>{text}</u>
      if (format & 4) text = <s>{text}</s>
      if (format & 2) text = <em>{text}</em>
      if (format & 1) text = <strong>{text}</strong>
      return <React.Fragment key={key}>{text}</React.Fragment>
    }
    case 'paragraph': return <p key={key}>{children}</p>
    case 'heading': {
      const Heading = (['h2', 'h3', 'h4', 'h5', 'h6'].includes(node.tag || '') ? node.tag : 'h2') as 'h2' | 'h3' | 'h4' | 'h5' | 'h6'
      return <Heading key={key}>{children}</Heading>
    }
    case 'quote': return <blockquote key={key}>{children}</blockquote>
    case 'list': return node.tag === 'ol' ? <ol key={key} start={node.start}>{children}</ol> : <ul key={key}>{children}</ul>
    case 'listitem': return <li key={key}>{children}</li>
    case 'link':
    case 'autolink': return <a key={key} href={node.url} rel="external">{children}</a>
    case 'linebreak': return <br key={key} />
    case 'horizontalrule': return <hr key={key} />
    case 'image': return <figure key={key}><img src={`${imageBase}/${encodeURIComponent(node.id || '')}/`} alt={node.alt || ''} loading="lazy" /></figure>
    default: throw new Error(`无法显示的正文类型：${node.type}`)
  }
}

export function ArticleContent({ body, imageBase = '/zixun/media' }: { body: PublicNode; imageBase?: string }) {
  return <div className="news-prose">{renderNode(body, 0, imageBase)}</div>
}
