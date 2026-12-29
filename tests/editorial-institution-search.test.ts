import assert from 'node:assert/strict';
import test from 'node:test';
import {
  confirmEditorialInstitutionCandidate,
  EDITORIAL_INSTITUTION_CANDIDATE_LIMIT,
  findEditorialInstitutionCandidates,
  normalizeInstitutionName,
} from '../lib/editorial-institution-search';

const records = [
  {
    mcaId: 'beijing-a', name: '北京 安康养老院', regionLabel: '北京市', regionPath: '北京市/朝阳区',
    address: '朝阳区甲路 1 号', detailPath: 'details/a.v1.json',
  },
  {
    mcaId: 'beijing-b', name: '北京安康养老院', regionLabel: '北京市', regionPath: '北京市/海淀区',
    address: '海淀区乙路 2 号', detailPath: 'details/b.v1.json',
  },
  {
    mcaId: 'beijing-no-detail', name: '北京安康养老院', regionLabel: '北京市', regionPath: '北京市/西城区',
    address: '西城区丙路 3 号', detailPath: null,
  },
] as const;

test('normalizes punctuation and whitespace without changing substantive name text', () => {
  assert.equal(normalizeInstitutionName(' 北京（安康）养老院 '), '北京安康养老院');
});

test('returns all public same-name candidates and requires explicit confirmation', () => {
  const result = findEditorialInstitutionCandidates(records, '北京安康养老院');
  assert.equal(result.candidates.length, 2);
  assert.deepEqual(result.candidates.map(candidate => candidate.institutionId), ['beijing-a', 'beijing-b']);
  assert.ok(result.candidates.every(candidate => candidate.match === 'exact'));
  assert.equal(result.requiresConfirmation, true);
  assert.equal(result.candidates[0].detailHref, '/quanguo/pingtai/beijing-a/');
});

test('does not treat a partial name as an automatic institution binding', () => {
  const result = findEditorialInstitutionCandidates(records, '安康');
  assert.equal(result.candidates.length, 2);
  assert.ok(result.candidates.every(candidate => candidate.match === 'contains'));
  assert.equal(confirmEditorialInstitutionCandidate(result, 'beijing-b').institutionId, 'beijing-b');
  assert.throws(() => confirmEditorialInstitutionCandidate(result, 'unknown-id'), /不在本次名称检索候选/);
});

test('rejects empty and control-character queries with a structured issue', () => {
  const empty = findEditorialInstitutionCandidates(records, '');
  assert.deepEqual(empty.candidates, []);
  assert.equal(empty.total, 0);
  assert.match(empty.issues[0], /机构名称/);
  const control = findEditorialInstitutionCandidates(records, '北京\u0000安康');
  assert.deepEqual(control.candidates, []);
  assert.match(control.issues[0], /控制字符/);
});

test('excludes records without a public detail page', () => {
  const result = findEditorialInstitutionCandidates(records, '北京安康养老院');
  assert.ok(!result.candidates.some(candidate => candidate.institutionId === 'beijing-no-detail'));
});

test('truncates an overlong query and reports the normalized query', () => {
  const query = '北京安康养老院' + 'x'.repeat(130);
  const result = findEditorialInstitutionCandidates(records, query);
  assert.equal([...result.query].length, 120);
  assert.equal(result.normalizedQuery, normalizeInstitutionName(result.query));
  assert.match(result.issues[0], /120/);
});

test('limits the candidate payload while retaining the total match count', () => {
  const many = Array.from({ length: EDITORIAL_INSTITUTION_CANDIDATE_LIMIT + 2 }, (_, index) => ({
    mcaId: 'candidate-' + String(index).padStart(2, '0'), name: '安康养老院',
    regionLabel: '北京市', regionPath: '北京市/朝阳区', address: null, detailPath: 'details/' + index + '.json',
  }));
  const result = findEditorialInstitutionCandidates(many, '安康养老院');
  assert.equal(result.total, EDITORIAL_INSTITUTION_CANDIDATE_LIMIT + 2);
  assert.equal(result.candidates.length, EDITORIAL_INSTITUTION_CANDIDATE_LIMIT);
  assert.equal(result.truncated, true);
});
