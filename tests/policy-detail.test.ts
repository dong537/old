import assert from 'node:assert/strict';
import test from 'node:test';

import { relatedPolicyItems, sanitizePolicyHtml, sectionMemberships } from '../lib/policy-detail';
import type { PolicyItem } from '../lib/policy-content-types';

const items: PolicyItem[] = [
  { id: 'a', title: '同一资料', section: 'zhengce', releaseTime: '2026-02-01' },
  { id: 'a', title: '同一资料', section: 'zixun', releaseTime: '2026-02-01' },
  { id: 'b', title: '相关政策', section: 'zhengce', releaseTime: '2026-03-01' },
  { id: 'c', title: '另一政策', section: 'zhengce', releaseTime: '2025-03-01' },
];

test('policy HTML removes executable markup while preserving document structure', () => {
  const value = sanitizePolicyHtml('<h2>正文</h2><script>alert(1)</script><p onclick="bad()">内容</p><a href="javascript:bad()">危险</a><table><tr><td>字段</td></tr></table>');
  assert.match(value, /<h2>正文<\/h2>/);
  assert.match(value, /<table>/);
  assert.doesNotMatch(value, /script|onclick|javascript:/i);
  assert.match(value, /target="_blank"/);
  assert.match(value, /rel="noopener noreferrer"/);
});

test('policy HTML rejects entity-encoded and non-web link schemes', () => {
  const value = sanitizePolicyHtml(
    '<a href="java&#x73;cript:alert(1)">编码脚本</a>' +
    '<a href="data:text/html,alert(1)">数据链接</a>' +
    '<a href="https://example.com/policy">安全链接</a>' +
    '<img src="data:image/svg+xml,<svg onload=alert(1)>" onerror="bad()">',
  );

  assert.doesNotMatch(value, /javascript:|data:/i);
  assert.match(value, /编码脚本/);
  assert.match(value, /数据链接/);
  assert.match(value, /href="https:\/\/example\.com\/policy"/);
  assert.doesNotMatch(value, /onerror|onload/i);
});

test('detail reports every true section membership for duplicate IDs', () => {
  assert.deepEqual(sectionMemberships(items, 'a'), ['zhengce', 'zixun']);
});

test('related materials use real same-section records and exclude the current ID', () => {
  assert.deepEqual(relatedPolicyItems(items, items[0], 2).map((item) => item.id), ['b', 'c']);
});
