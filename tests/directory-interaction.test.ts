import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (p: string) => readFileSync(new URL('../' + p, import.meta.url), 'utf8');
test('the directory waits for ready results then animates only the result section', () => {
  const navigation = read('components/DirectoryNavigation.tsx');
  assert.match(navigation, /if \(!result \|\| result.getAttribute\('aria-busy'\) === 'true'\) return/);
  assert.match(navigation, /result.animate\?\.\(\[\{ opacity: 0.82 \}, \{ opacity: 1 \}\]/);
  assert.match(navigation, /prefers-reduced-motion: reduce/);
  assert.match(navigation, /committedQuery !== new URLSearchParams\(window.location.search\).toString\(\)/);
  assert.match(navigation, /directoryGetFormHref/);
});
test('slow institution data keeps filter controls outside the result status panel', () => {
  for (const path of ['McaPublicDirectoryView', 'InstitutionReferenceDirectoryView']) {
    const view = read('components/' + path + '.tsx');
    assert.match(view, /data-directory-results[\s\S]{0,180}aria-busy=\{isLoading\}/);
    assert.match(view, /resultNotice=\{resultNotice\}/);
  }
  assert.doesNotMatch(read('components/McaPublicDirectoryView.tsx'), /<FilterForm key=/);
  const prices = read('components/PriceReferenceView.tsx');
  assert.doesNotMatch(prices, /<PriceReferenceContent key=/);
  assert.match(prices, /data-directory-results[\s\S]{0,180}机构月费明细/);
});
