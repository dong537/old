import Link from 'next/link';
import { homeGuideArticles } from '@/lib/home-guide-articles';
import { sitePath } from '@/lib/site-path';

export function HomeGuideArticles() {
  return <ol className="home-guide-articles">
    {homeGuideArticles.map(article => <li key={article.id}>
      <details className="home-guide-article">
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
            {article.links.map(link => <Link key={link.href} href={sitePath(link.href)}>{link.label}</Link>)}
          </nav>
        </article>
      </details>
    </li>)}
  </ol>;
}
