import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
const read = (p: string) => readFileSync(new URL('../' + p, import.meta.url), 'utf8');

test('national catalogue replaces both overlapping menu entries with one national source', () => {
  const header = read('components/SiteHeader.tsx');
  assert.match(header, /href: '\/quanguo\/pingtai\/', name: '全国机构名录'/);
  assert.doesNotMatch(header, /name: '广州机构名录'|name: '全国机构查询'/);
  const page = read('app/quanguo/pingtai/page.tsx');
  assert.match(page, /<h1>全国机构名录<\/h1>/);
  assert.match(page, /不代表全国全量或当前在营/);
  const legacy = read('app/guangzhou/jigou/page.tsx');
  assert.match(legacy, /\/quanguo\/pingtai\/[\s\S]{0,100}全国机构名录/);
});

test('initial HTML and hydrated results share the same compact source-aware card', () => {
  for (const path of ['McaPublicDirectoryView', 'McaPublicDirectoryFallback']) {
    assert.match(read('components/' + path + '.tsx'), /<NationalInstitutionCard /);
  }
  const card = read('components/NationalInstitutionCard.tsx');
  assert.match(card, /<h3>[\s\S]*displayName[\s\S]*参考月费[\s\S]*平台床位/);
  assert.match(card, /<details[\s\S]*<summary>[\s\S]*displayAddress[\s\S]*官网原页/);
  assert.match(card, /data-return-card/);
  assert.match(card, /费用资料有冲突/);
  assert.match(card, /原表列示为 0|批量整理来源|费用含原值 0/);
  assert.match(read('components/InstitutionList.tsx'), /<details[\s\S]*联系与来源/);
});
