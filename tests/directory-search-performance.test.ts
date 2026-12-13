import assert from 'node:assert/strict';
import { performance } from 'node:perf_hooks';
import test from 'node:test';
import { searchQccRecords } from '../lib/qcc-search';
import type { QccIndexRecord } from '../lib/qcc-types';

const records: QccIndexRecord[] = Array.from({ length: 30_000 }, (_, at) => ({
  id: 'qcc-' + at,
  rowNumber: at + 2,
  name: 'ABC养老服务公司' + at,
  city: '广州',
  district: '白云区',
  subjectType: '企业',
  registrationStatus: '存续',
  chunk: 'chunk-001.v1.json',
}));

function bestQueryTime(query: () => unknown): number {
  const timings = Array.from({ length: 3 }, () => {
    const started = performance.now();
    query();
    return performance.now() - started;
  });
  return Math.min(...timings);
}

test('subject search keeps large empty, keyword and pagination queries within an interactive calculation budget', () => {
  for (const params of [{ page: 2 }, { q: 'abc 养老 白云', page: 2 }]) {
    const result = searchQccRecords(records, params);
    const elapsed = bestQueryTime(() => searchQccRecords(records, params));
    assert.equal(result.total, records.length);
    assert.equal(result.pageCount, 1_500);
    assert.deepEqual(result.items, records.slice(20, 40));
    assert.deepEqual(result.issues, []);
    assert.ok(elapsed < 150, '30,000 subject rows took ' + elapsed.toFixed(1) + 'ms; expected less than 150ms');
  }
});

test('subject search retains Unicode case folding, removed field whitespace and separate field boundaries', () => {
  const names = ['ÄPFEL', 'İSTANBUL', 'ΣΟΣ', '𐐀', '中文 ＡＢＣ'];
  const subjects = names.map((name, at) => ({ ...records[at], name, city: '广 州', district: '白 云' }));
  for (const [at, name] of names.entries()) {
    const q = name.toLocaleLowerCase('zh-CN').replace(/\s+/gu, '') + ' 广州 白云';
    assert.deepEqual(searchQccRecords(subjects, { q }).items.map(record => record.id), [subjects[at].id]);
  }
  assert.equal(searchQccRecords(subjects, { q: '广州白云' }).total, 0);
});
