import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = (path: string) => readFileSync(new URL('../' + path, import.meta.url), 'utf8');

test('topic results are grouped as responsive cards without implying published articles', () => {
  const records = source('components/TopicBankDirectory.tsx');
  const style = source('app/content-pages.css');
  assert.match(records, /<li className="topic-result-card"/);
  assert.match(records, /<h3[^>]*>\{record\.title\}<\/h3>/);
  assert.match(style, /\.topic-result-list\s*\{[^}]*display:\s*grid[^}]*repeat\(2,/s);
  assert.match(style, /@media\s*\(max-width:\s*760px\)[\s\S]*?\.topic-result-list\s*\{[^}]*grid-template-columns:\s*minmax\(0,1fr\)/);
});

test('service guide shows facts first and keeps full guidance in semantic disclosures', () => {
  const page = source('app/quanguo/banshi/page.tsx');
  assert.match(page, /id="org-items"/);
  assert.match(page, /id="personal-items"/);
  assert.match(page, /id="guide-method"/);
  assert.match(page, /<dl className="banshi-facts">/);
  assert.match(page, /<details className="banshi-detail">[\s\S]*?<summary>[\s\S]*?办理说明[\s\S]*?item\.guidance\.map/);
  assert.match(page, /item\.officialMissing\.join/);
  assert.match(page, /personGuideSnapshot\.sourceUrl/);
});