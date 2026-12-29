import assert from 'node:assert/strict';
import test from 'node:test';
import EditorialArticleDirectoryPage, { generateMetadata as generateDirectoryMetadata } from '../app/zixun/wenzhang/page';
import { generateStaticParams } from '../app/zixun/wenzhang/[slug]/page';

test('an empty article directory does not expose its README as an article route', () => {
  assert.deepEqual(generateStaticParams(), [{ slug: '_empty' }]);
  assert.deepEqual(generateDirectoryMetadata().robots, { index: false, follow: true });
  assert.equal(typeof EditorialArticleDirectoryPage, 'function');
});
