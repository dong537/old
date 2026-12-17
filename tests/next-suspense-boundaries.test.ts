import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

function source(path: string) {
  return readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
}

test('search-param directories use real records as their static suspense fallback', () => {
  const safety = source('app/anquan/page.tsx');
  const policy = source('app/zhengce/page.tsx');
  const institutions = source('app/quanguo/pingtai/page.tsx');
  const safetyFallback = source('components/SafetyDirectoryFallback.tsx');
  const policyFallback = source('components/PolicyDirectoryFallback.tsx');
  const institutionFallback = source('components/McaPublicDirectoryFallback.tsx');

  assert.match(safety, /import \{ Suspense \} from 'react';/);
  assert.match(safety, /<Suspense fallback=\{<SafetyDirectoryFallback items=\{items\} \/>\}>\s*<SafetyDirectory items=\{items\} \/>\s*<\/Suspense>/);
  assert.match(policy, /import \{ Suspense \} from 'react';/);
  assert.match(policy, /<Suspense fallback=\{<PolicyDirectoryFallback items=\{items\} counts=\{counts\} \/>\}>\s*<PolicyListTabs items=\{items\} counts=\{counts\} \/>\s*<\/Suspense>/);
  assert.match(institutions, /const records = mcaCatalogLoader\.getIndex\(\)\.records;/);
  assert.match(institutions, /const initialDirectory = \{[\s\S]*?records: initialResult\.items,[\s\S]*?total: initialResult\.total,/);
  assert.match(institutions, /<Suspense fallback=\{<McaPublicDirectoryFallback records=\{initialDirectory\.records\} total=\{initialDirectory\.total\} \/>\}>/);
  assert.match(safetyFallback, /result\.items\.map\(/);
  assert.match(policyFallback, /result\.items\.map\(/);
  assert.match(institutionFallback, /result\.items\.map\(/);
  assert.match(safetyFallback, /item\.title/);
  assert.match(policyFallback, /item\.title/);
  assert.match(institutionFallback, /<NationalInstitutionCard record=\{record\}/);
  assert.match(source('components/NationalInstitutionCard.tsx'), /card\.displayName/);
  assert.match(institutionFallback, /<form action=\{sitePath\('\/quanguo\/pingtai\/'\)\} method="get" role="search"/);
});

test('topic bank does not show an empty result while a category shard is not loaded', () => {
  const topicBank = source('components/TopicBankDirectory.tsx');

  assert.match(topicBank, /const categoryRecords = loaded\[category\.key\];/);
  assert.match(topicBank, /const categoryError = error\?\.categoryKey === category\.key \? error\.message : null;/);
  assert.match(topicBank, /const isLoading = \(categoryRecords === undefined && categoryError === null\) \|\| loadingKey === category\.key;/);
  assert.match(topicBank, /\{!categoryError && !isLoading && result\.total === 0 &&/);
});

test('the root layout owns the only page main landmark', () => {
  const layout = source('app/layout.tsx');
  assert.match(layout, /<main id="main-content"[\s\S]*?>\{children\}<\/main>/);

  for (const path of [
    'app/page.tsx',
    'app/corrections/page.tsx',
    'app/rules/page.tsx',
    'components/GuidePortal.tsx',
    'components/SourcePortalShell.tsx',
  ]) {
    assert.doesNotMatch(source(path), /<main\b/);
  }
});

test('policy detail return state has a local suspense boundary and usable fallback link', () => {
  const detail = source('app/zhengce/[id]/page.tsx');

  assert.match(detail, /import \{ Suspense \} from 'react';/);
  assert.match(detail, /<Suspense fallback=\{<Link href="\/zhengce\/">← 返回政策咨询<\/Link>\}>\s*<PolicyReturnLink \/>\s*<\/Suspense>/);
});
