import Link from 'next/link';
import { homeGuideArticles } from '@/lib/home-guide-articles';

export function HomeGuideArticles({expandFirst = false}: {expandFirst?: boolean}) {
  return <ol className="home-guide-articles">
    {homeGuideArticles.map((article,index) => <li key={article.id}>
      <details id={'guide-'+article.id} className="home-guide-article" open={expandFirst && index === 0 ? true : undefined}>
        <summary>
          <span className="home-guide-topic">{article.topic}</span>
          <span className="home-guide-question">{article.title}</span>
        </summary>
        <article className="home-guide-article-content">
          {article.sections.map(section => <section key={section.heading}>
            <h3>{section.heading}</h3>
            <p>{section.body}</p>
          </section>)}
          <nav aria-label={`${article.title}相关目录`}>
            {article.links.map(link => <Link key={link.href} href={link.href}>{link.label}</Link>)}
          </nav>
        </article>
      </details>
    </li>)}
  </ol>;
}
