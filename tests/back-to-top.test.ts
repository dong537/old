import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { backToTopScrollBehavior, shouldShowBackToTop } from '../components/BackToTop';

test('one shared back-to-top control and focus target are wired into the root layout', () => {
  const layout=readFileSync(new URL('../app/layout.tsx',import.meta.url),'utf8');
  assert.equal((layout.match(/<BackToTop\s*\/>/g) ?? []).length,1);
  assert.match(layout,/id="page-top" tabIndex=\{-1\}/);
});

test('back-to-top remains hidden through 500px and appears only beyond it', () => {
  assert.equal(shouldShowBackToTop(0), false);
  assert.equal(shouldShowBackToTop(500), false);
  assert.equal(shouldShowBackToTop(501), true);
});

test('back-to-top respects reduced motion when choosing scroll behavior', () => {
  assert.equal(backToTopScrollBehavior(false), 'smooth');
  assert.equal(backToTopScrollBehavior(true), 'auto');
});
