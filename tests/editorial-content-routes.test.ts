import assert from 'node:assert/strict';
import test from 'node:test';
import EditorialArticleDirectoryPage, { generateMetadata as generateDirectoryMetadata } from '../app/zixun/wenzhang/page';
import { generateStaticParams } from '../app/zixun/wenzhang/[slug]/page';

test('draft articles do not create detail routes or an indexable empty directory', () => {
  assert.deepEqual(generateStaticParams(), [{ slug: '_empty' }]);
  assert.deepEqual(generateDirectoryMetadata().robots, { index: false, follow: true });
  assert.equal(typeof EditorialArticleDirectoryPage, 'function');
});
