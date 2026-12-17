import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const home = readFileSync('components/HomeChannelPanel.tsx', 'utf8');
const nav = readFileSync('components/SiteHeader.tsx', 'utf8');

test('reading, official transactions, and policy news have distinct direct entry points', () => {
  assert.match(nav, /href: '\/lanmu\/kepu\/', name: '养老指南'/);
  assert.match(nav, /href: '\/quanguo\/banshi\/#org-items', name: '机构办事事项'/);
  assert.match(home, /id="home-guide"[^>]*>[\s\S]*?<HomeGuideArticles\b[^>]*\/>\s*<\/section>/);
  assert.match(home, /id="home-institutions"[^>]*>[\s\S]*?<HomeOnlineTabs\s*\/>\s*<\/section>/);
  assert.match(home, /\/zhengce\/\?type=zixun/);
  assert.doesNotMatch(home, /\/zhengce\/\?type=all/);
});