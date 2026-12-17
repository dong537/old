import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
const read = (relative: string) => readFileSync(new URL('../' + relative, import.meta.url), 'utf8');

test('home title retains three plain text labels without punctuation', () => {
  const title = read('app/page.tsx').match(/<h1 id="home-title"[^>]*>(.*?)<\/h1>/s)?.[1] ?? '';
  assert.doesNotMatch(title, /、/);
  assert.deepEqual([...title.matchAll(/<span>([^<]*)<\/span>/g)].map(item => item[1]), ['找机构', '查费用', '看服务']);
  assert.match(read('app/home-styles.ts'), /\.home-title-groups\{[^}]*column-gap:/);
});

test('masthead uses the reviewed mark without changing its accessible name', () => {
  assert.match(read('components/DirectoryUi.tsx'), /sitePath\('\/images\/roof-and-pages\.svg'\)/);
  assert.match(read('components/DirectoryUi.tsx'), /aria-label=\{.\$\{SITE_NAME\}，首页/);
  const mark = read('public/images/roof-and-pages.svg');
  assert.match(mark, /viewBox="0 0 48 48"/);
  assert.match(mark, /#B51929/);
});