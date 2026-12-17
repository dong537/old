import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
const read = (path: string) => readFileSync(new URL('../' + path, import.meta.url), 'utf8');

test('portal and account navigation use one non-blocking, delayed wait design', () => {
  assert.match(read('components/PortalNavigator.tsx'), /<RouteWaitIndicator\s*\/>/);
  assert.match(read('components/AccountNavigationFeedback.tsx'), /<RouteWaitIndicator\s*\/>/);
  const view = read('components/RouteWaitIndicator.tsx');
  assert.match(view, /role="status"/);
  assert.match(view, /正在打开页面/);
  const css = read('app/globals.css');
  assert.match(css, /\.portal-route-progress\{[^}]*pointer-events:none[^}]*\}/);
  assert.match(css, /\.route-wait-line\{[^}]*140ms/);
  assert.match(css, /\.route-wait-label\{[^}]*620ms/);
  assert.match(css, /prefers-reduced-motion:reduce[^\r\n]*\.route-wait-line/);
});