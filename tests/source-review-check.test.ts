import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const root = path.resolve(fileURLToPath(new URL('..', import.meta.url)));
const script = path.join(root, 'scripts', 'check-source-reviews.mjs');
const original = JSON.parse(readFileSync(path.join(root, 'data', 'source-review-register.json'), 'utf8'));

function manifestHash(manifestPath: string): string {
  return createHash('sha256').update(readFileSync(path.join(root, manifestPath))).digest('hex');
}

function run(register: unknown, asOf = '2026-11-23', extra: string[] = []) {
  const folder = mkdtempSync(path.join(tmpdir(), 'eldercare-source-review-'));
  try {
    const registerFile = path.join(folder, 'register.json');
    const summaryFile = path.join(folder, 'summary.md');
    writeFileSync(registerFile, JSON.stringify(register), 'utf8');
    const result = spawnSync(process.execPath, [script, '--register', registerFile, '--as-of', asOf, '--json', '--strict', '--summary-file', summaryFile, ...extra], { cwd: root, encoding: 'utf8' });
    return { status: result.status, stdout: result.stdout, stderr: result.stderr,
      summary: existsSync(summaryFile) ? readFileSync(summaryFile, 'utf8') : null };
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

test('来源台账真实标记十六组未复核，不冒称未指派或已经核验', () => {
  const result = run(original);
  assert.equal(result.status, 2);
  const report = JSON.parse(result.stdout);
  assert.equal(report.sourceCount, 16);
  assert.equal(report.pendingCount, 16);
  assert.equal(report.rows[0].ownerRole, '项目所有者（用户本人）');
  assert.deepEqual(report.rows[0].issues, ['未复核']);
  const topicBank = original.sources.find((source: { id: string }) => source.id === 'topic-bank');
  assert.ok(topicBank);
  assert.equal(topicBank.revisionField, 'snapshotId');
  assert.equal(topicBank.lastReviewedOn, null);
  assert.equal(topicBank.reviewedRevision, null);
  assert.deepEqual(topicBank.evidenceRefs, []);
  const industryChain = original.sources.find((source: { id: string }) => source.id === 'industry-chain');
  assert.ok(industryChain);
  assert.equal(industryChain.manifestPath, 'public/data/industry-chain/manifest.v1.json');
  assert.equal(industryChain.revisionField, 'generatedAt');
  assert.equal(industryChain.lastReviewedOn, null);
  assert.equal(industryChain.reviewedRevision, null);
  assert.deepEqual(industryChain.evidenceRefs, []);
  assert.ok(result.summary);
  assert.match(result.summary, /不证明逐家机构当前在营/);
  assert.match(result.summary, /2026-11-30/);
});

test('实际复核且版本一致时清除该组待办，其他组仍保留', () => {
  const register = structuredClone(original);
  const record = register.sources[0];
  const manifest = JSON.parse(readFileSync(path.join(root, record.manifestPath), 'utf8'));
  record.lastReviewedOn = '2026-11-23';
  record.reviewedRevision = manifest.snapshotId;
  record.reviewedManifestSha256 = manifestHash(record.manifestPath);
  record.evidenceRefs = ['review-case:2026-11-23-001'];
  record.decision = 'no_change';
  const result = run(register, '2026-11-24');
  assert.equal(result.status, 2);
  const report = JSON.parse(result.stdout);
  assert.equal(report.pendingCount, original.sources.length - 1);
  assert.deepEqual(report.rows[0].issues, []);
});

test('来源版本漂移及日期逾期分别提醒，不能静默当作已核', () => {
  const register = structuredClone(original);
  const record = register.sources[0];
  record.lastReviewedOn = '2026-11-20';
  record.nextReviewDueOn = '2026-11-22';
  record.reviewedRevision = 'old-source-version';
  record.reviewedManifestSha256 = manifestHash(record.manifestPath);
  record.evidenceRefs = ['review-case:2026-11-20-001'];
  record.decision = 'no_change';
  const result = run(register);
  assert.equal(result.status, 2);
  assert.deepEqual(JSON.parse(result.stdout).rows[0].issues, ['已逾期', '来源版本已变化']);
});

test('伪造已复核但无证据会报结构错误，不能靠改日期消除待办', () => {
  const register = structuredClone(original);
  register.sources[0].lastReviewedOn = '2026-11-23';
  const result = run(register);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /已复核但缺少版本、结论或证据/);
});

test('来源路径不得越过公开数据目录', () => {
  const register = structuredClone(original);
  register.sources[0].manifestPath = 'public/data/../../data/private/example.json';
  const result = run(register);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /manifestPath/);
});

test('来源版本未变但内容哈希变化仍列待办', () => {
  const register = structuredClone(original);
  const record = register.sources[0];
  const manifest = JSON.parse(readFileSync(path.join(root, record.manifestPath), 'utf8'));
  record.lastReviewedOn = '2026-11-23';
  record.reviewedRevision = manifest.snapshotId;
  record.reviewedManifestSha256 = '0'.repeat(64);
  record.evidenceRefs = ['review-case:2026-11-23-002'];
  record.decision = 'no_change';
  const result = run(register, '2026-11-24');
  assert.equal(result.status, 2);
  assert.deepEqual(JSON.parse(result.stdout).rows[0].issues, ['来源内容已变化']);
});

test('新增公开来源族未加入台账时报告错误', () => {
  const register = structuredClone(original);
  register.sources = register.sources.filter((source: { id: string }) => source.id !== 'policy-content');
  const result = run(register);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /新增公开来源族未纳入复核台账：policy-content/);
});

test('撤除或暂缓决定保持可见待办', () => {
  const register = structuredClone(original);
  const record = register.sources[0];
  const manifest = JSON.parse(readFileSync(path.join(root, record.manifestPath), 'utf8'));
  record.lastReviewedOn = '2026-11-23';
  record.reviewedRevision = manifest.snapshotId;
  record.reviewedManifestSha256 = manifestHash(record.manifestPath);
  record.evidenceRefs = ['review-case:2026-11-23-003'];
  record.decision = 'withheld';
  const result = run(register, '2026-11-24');
  assert.equal(result.status, 2);
  assert.deepEqual(JSON.parse(result.stdout).rows[0].issues, ['待撤除或复核']);
});
