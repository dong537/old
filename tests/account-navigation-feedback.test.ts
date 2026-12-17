import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
const read = (p: string) => readFileSync(new URL('../' + p, import.meta.url), 'utf8');

test('slow account navigations show feedback without replacing real links', () => {
  const header = read('components/SiteHeader.tsx');
  const login = read('app/login/page.tsx');
  assert.match(header, /href="\/login\/"[^>]*>[\s\S]*?<AccountNavigationFeedback\s*\/>/);
  assert.match(login, /href=\{item\.href\}[\s\S]*?<AccountNavigationFeedback\s*\/>/);
  assert.match(login, /href="\/"[\s\S]*?<AccountNavigationFeedback\s*\/>/);
  const component = read('components/AccountNavigationFeedback.tsx');
  assert.match(component, /useLinkStatus\(\)/);
  assert.match(component, /createPortal\(/);
  assert.match(component, /<RouteWaitIndicator\s*\/>/);
});