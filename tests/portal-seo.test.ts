import assert from 'node:assert/strict';
import test from 'node:test';
import { portalCollectionSchema, portalFaqSchema, portalMetadata } from '../lib/portal-seo';

test('portal metadata uses the deployment base path for canonical and social URLs', () => {
  const previousBasePath = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const metadata = portalMetadata({
      path: '/guangzhou/changhuxian/',
      title: '广州长护险指南 · 申请评估与官方资料',
      description: '查看广州长期护理保险申请与官方资料。',
    });

    const canonical = 'https://yanglaoxy.com/eldercare/guangzhou/changhuxian/';
    assert.equal(metadata.alternates?.canonical, canonical);
    assert.equal(metadata.openGraph?.url, canonical);
    assert.equal(metadata.openGraph?.title, metadata.title);
    assert.equal(metadata.openGraph?.description, metadata.description);
    assert.equal(metadata.twitter?.title, metadata.title);
    assert.equal(metadata.twitter?.description, metadata.description);
    assert.deepEqual(metadata.openGraph?.images, [{
      url: 'https://yanglaoxy.com/eldercare/images/eldercare-share.jpg',
      width: 1200,
      height: 630,
      alt: '养老信源平台分享图',
    }]);
  } finally {
    if (previousBasePath === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
    else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previousBasePath;
  }
});

test('collection schema adds only the visible breadcrumb supplied by its page', () => {
  const schema = portalCollectionSchema('/quanguo/pingtai/', '全国机构名录', '养老机构资料目录。', [
    { name: '首页', path: '/' },
    { name: '全国机构名录', path: '/quanguo/pingtai/' },
  ]);
  assert.ok('@graph' in schema);
  const graph = schema['@graph'] as Array<{
    breadcrumb?: { '@id': string };
    itemListElement?: Array<{ name: string }>;
  }>;
  assert.equal(graph[0].breadcrumb?.['@id'], 'https://yanglaoxy.com/quanguo/pingtai/#breadcrumb');
  assert.deepEqual(graph[1].itemListElement?.map(item => item.name), ['首页', '全国机构名录']);
});

test('FAQ schema preserves visible question and answer text', () => {
  const schema = portalFaqSchema([
    { question: '资料是否代表全国全量？', answer: '这是公开来源快照，不能代表全国全量。' },
  ]);
  assert.equal(schema['@type'], 'FAQPage');
  assert.deepEqual(schema.mainEntity, [{
    '@type': 'Question',
    name: '资料是否代表全国全量？',
    acceptedAnswer: { '@type': 'Answer', text: '这是公开来源快照，不能代表全国全量。' },
  }]);
});
