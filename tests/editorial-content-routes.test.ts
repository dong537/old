import assert from 'node:assert/strict';
import test from 'node:test';
import EditorialArticleDirectoryPage, { generateMetadata as generateDirectoryMetadata } from '../app/zixun/wenzhang/page';
import { generateStaticParams } from '../app/zixun/wenzhang/[slug]/page';

test('README instructions do not create public article routes', () => {
  const slugs = generateStaticParams().map(({ slug }) => slug.toLowerCase());
  assert.equal(slugs.includes('readme'), false);
  assert.equal(typeof generateDirectoryMetadata().title, 'string');
  assert.equal(typeof EditorialArticleDirectoryPage, 'function');
});
