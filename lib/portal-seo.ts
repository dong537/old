import type { Metadata } from 'next';
import { SITE_ORIGIN, sitePath } from './site-path';
import { SITE_NAME } from './site-brand';

type PortalMetadataOptions = {
  path: string;
  title: string;
  description: string;
  openGraphType?: 'website' | 'article';
  robots?: Metadata['robots'];
};

export function portalCanonical(path: string): string {
  return new URL(sitePath(path), SITE_ORIGIN).href;
}

export function portalMetadata({ path, title, description, openGraphType = 'website', robots }: PortalMetadataOptions): Metadata & {
  title: string;
  description: string;
} {
  const canonical = portalCanonical(path);
  const shareImage = portalCanonical('/images/eldercare-share.jpg');
  return {
    title,
    description,
    alternates: { canonical },
    ...(robots ? { robots } : {}),
    openGraph: {
      type: openGraphType,
      siteName: SITE_NAME,
      locale: 'zh_CN',
      url: canonical,
      title,
      description,
      images: [{
        url: shareImage,
        width: 1200,
        height: 630,
        alt: '养老信源平台分享图',
      }],
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: [shareImage],
    },
  };
}

export function portalPageSchema({ path, title, description, section, source }: {
  path: string;
  title: string;
  description: string;
  section?: { path: string; title: string };
  source?: string;
}) {
  const url = portalCanonical(path);
  const home = portalCanonical('/');
  const stages = [{ title: '首页', path: '/' }, ...(section ? [section] : []), { title, path }];
  return {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': section ? 'WebPage' : 'CollectionPage',
        '@id': url + '#webpage',
        url,
        name: title,
        description,
        inLanguage: 'zh-CN',
        isPartOf: { '@id': home + '#website' },
        breadcrumb: { '@id': url + '#breadcrumb' },
        ...(source ? { isBasedOn: source } : {}),
      },
      {
        ...portalBreadcrumbSchema(stages.map(({ title: name, path: itemPath }) => ({ name, path: itemPath }))),
        '@id': url + '#breadcrumb',
      },
    ] as unknown as [Record<string, unknown>, ReturnType<typeof portalBreadcrumbSchema> & { '@id': string }],
  };
}

export function portalWebsiteSchema() {
  const home = portalCanonical('/');
  return {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    '@id': home + '#website',
    name: SITE_NAME,
    url: home,
    inLanguage: 'zh-CN',
    publisher: { '@id': home + '#organization' },
  };
}

export function portalCollectionSchema(path: string, name: string, description: string, breadcrumbs?: Array<{ name: string; path: string }>) {
  const url = portalCanonical(path);
  const collection = {
    '@type': 'CollectionPage',
    '@id': url + '#webpage',
    url,
    name,
    description,
    inLanguage: 'zh-CN',
    isPartOf: { '@id': portalCanonical('/') + '#website' },
    ...(breadcrumbs?.length ? { breadcrumb: { '@id': url + '#breadcrumb' } } : {}),
  };
  if (!breadcrumbs?.length) {
    return {
      '@context': 'https://schema.org',
      ...collection,
    };
  }
  return {
    '@context': 'https://schema.org',
    '@graph': [
      collection,
      {
        ...portalBreadcrumbSchema(breadcrumbs),
        '@id': url + '#breadcrumb',
      },
    ],
  };
}

export function portalBreadcrumbSchema(items: Array<{ name: string; path: string }>) {
  return {
    '@type': 'BreadcrumbList',
    itemListElement: items.map((item, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name: item.name,
      item: portalCanonical(item.path),
    })),
  };
}

export function portalFaqSchema(items: readonly { question: string; answer: string }[]) {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: items.map(({ question, answer }) => ({
      '@type': 'Question',
      name: question,
      acceptedAnswer: {
        '@type': 'Answer',
        text: answer,
      },
    })),
  };
}
