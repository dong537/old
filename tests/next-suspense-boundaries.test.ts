import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

function source(path: string) {
  return readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
}

test('search-param directories use local suspense boundaries with accessible loading text', () => {
  const safety = source('app/anquan/page.tsx');
  const policy = source('app/zhengce/page.tsx');

  assert.match(safety, /import \{ Suspense \} from 'react';/);
  assert.match(safety, /<Suspense fallback=\{<p className="notice" role="status">[^<]+<\/p>\}>\s*<SafetyDirectory[^>]*\/>\s*<\/Suspense>/);
  assert.match(policy, /import \{ Suspense \} from 'react';/);
  assert.match(policy, /<Suspense fallback=\{<p className="notice" role="status">[^<]+<\/p>\}>\s*<PolicyListTabs[^>]*\/>\s*<\/Suspense>/);
});

test('policy detail return state has a local suspense boundary and usable fallback link', () => {
  const detail = source('app/zhengce/[id]/page.tsx');

  assert.match(detail, /import \{ Suspense \} from 'react';/);
  assert.match(detail, /<Suspense fallback=\{<Link href="\/zhengce\/">← 返回政策与资讯<\/Link>\}>\s*<PolicyReturnLink \/>\s*<\/Suspense>/);
});
