import assert from 'node:assert/strict';
import test from 'node:test';

import { officialSafetyLink, querySafetyDirectory } from '../lib/safety-directory';
import type { PolicyDirectoryItem } from '../lib/policy-directory';

const items: PolicyDirectoryItem[] = [
  { id: 'video', title: '养老机构消防安全公开课', section: 'anquan', sections: ['anquan'], releaseTime: '2026-01-02', fileId: 'lesson.mp4' },
  { id: 'file', title: '冬季用火安全提示', section: 'anquan', sections: ['anquan'], releaseTime: '2025-12-01', fileId: 'notice.pdf' },
];

test('safety directory searches titles and paginates real records', () => {
  const result = querySafetyDirectory(items, { q: '消防', page: '8' }, 10);
  assert.equal(result.total, 1);
  assert.equal(result.page, 1);
  assert.equal(result.items[0].id, 'video');
});

test('only known video records claim an exact official detail route', () => {
  assert.deepEqual(officialSafetyLink(items[0]), {
    href: 'https://yanglao.mca.gov.cn/#/index/fireSafetyPublicityDetail?id=video',
    label: '查看官方内容',
    exact: true,
  });
  assert.deepEqual(officialSafetyLink(items[1]), {
    href: 'https://yanglao.mca.gov.cn/#/index/safetyEducation',
    label: '到官方栏目核对',
    exact: false,
  });
});

test('safety directory permits spaced title terms without matching an unshown transcript', () => {
  assert.equal(querySafetyDirectory(items, { q: '消防 公开课' }).items[0]?.id, 'video');
  const withSummary = [{ ...items[0], excerpt: '仅出现在未展示的摘要中' }];
  assert.equal(querySafetyDirectory(withSummary, { q: '未展示的摘要' }).total, 0);
});
