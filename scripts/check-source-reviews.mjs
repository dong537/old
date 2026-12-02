import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const projectRoot = path.resolve(fileURLToPath(new URL('..', import.meta.url)));

const defaultRegister = path.join(projectRoot, 'data', 'source-review-register.json');
const recordKeys = [
  'id', 'label', 'manifestPath', 'revisionField', 'reviewScope', 'ownerRole',
  'lastReviewedOn', 'nextReviewDueOn', 'reviewedRevision', 'reviewedManifestSha256', 'evidenceRefs',
  'decision', 'releaseSha',
];
const decisions = new Set(['no_change', 'update_pending', 'updated', 'withheld']);
// 关联投影由已登记的原始来源族生成，不单列复核任务。
const derivedPublicGroups = new Set(['qcc-institution-links', 'qcc-institution-registry-links']);

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function isDay(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value + 'T00:00:00Z');
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function readJson(file) {
  let raw;
  try { raw = readFileSync(file, 'utf8'); }
  catch (error) { throw new Error('无法读取 ' + file + '：' + error.message); }
  try { return JSON.parse(raw); }
  catch (error) { throw new Error('JSON 无效 ' + file + '：' + error.message); }
}

function validateRecord(record, index, root, asOf) {
  const where = 'sources[' + index + ']';
  assert(record && typeof record === 'object' && !Array.isArray(record), where + ' 必须是对象');
  assert(Object.keys(record).length === recordKeys.length && recordKeys.every(key => Object.hasOwn(record, key)), where + ' 字段缺失或多余');
  assert(typeof record.id === 'string' && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(record.id), where + ' id 无效');
  assert(typeof record.label === 'string' && record.label.trim().length > 0 && record.label.length <= 100, where + ' label 无效');
  assert(typeof record.reviewScope === 'string' && record.reviewScope.trim().length > 0 && record.reviewScope.length <= 300, where + ' reviewScope 无效');
  assert(typeof record.manifestPath === 'string' && /^public\/data\/[a-zA-Z0-9/_.-]+\.json$/.test(record.manifestPath), where + ' manifestPath 无效');
  const manifestFile = path.resolve(root, record.manifestPath);
  assert(manifestFile.startsWith(path.join(root, 'public', 'data') + path.sep) && !record.manifestPath.split('/').includes('..'), where + ' manifestPath 越界');
  assert(record.revisionField === 'snapshotId' || record.revisionField === 'capturedAt', where + ' revisionField 无效');
  assert(record.ownerRole === null || typeof record.ownerRole === 'string' && record.ownerRole.trim().length > 0 && record.ownerRole.length <= 100, where + ' ownerRole 无效');
  assert(record.lastReviewedOn === null || isDay(record.lastReviewedOn), where + ' lastReviewedOn 无效');
  assert(record.nextReviewDueOn === null || isDay(record.nextReviewDueOn), where + ' nextReviewDueOn 无效');
  assert(record.reviewedRevision === null || typeof record.reviewedRevision === 'string' && record.reviewedRevision.length > 0, where + ' reviewedRevision 无效');
  assert(record.reviewedManifestSha256 === null || typeof record.reviewedManifestSha256 === 'string' && /^[a-f0-9]{64}$/.test(record.reviewedManifestSha256), where + ' reviewedManifestSha256 无效');
  assert(Array.isArray(record.evidenceRefs) && record.evidenceRefs.every(item => typeof item === 'string' && item.trim().length > 0 && item.length <= 300), where + ' evidenceRefs 无效');
  assert(record.decision === null || decisions.has(record.decision), where + ' decision 无效');
  assert(record.releaseSha === null || typeof record.releaseSha === 'string' && /^[a-f0-9]{40}$/.test(record.releaseSha), where + ' releaseSha 无效');
  if (record.lastReviewedOn === null) {
    assert(record.reviewedRevision === null && record.reviewedManifestSha256 === null && record.decision === null && record.evidenceRefs.length === 0 && record.releaseSha === null, where + ' 未复核却填写了审核结果');
  } else {
    assert(record.lastReviewedOn <= asOf, where + ' 复核日期晚于检查日');
    assert(record.reviewedRevision !== null && record.reviewedManifestSha256 !== null && record.decision !== null && record.evidenceRefs.length > 0, where + ' 已复核但缺少版本、结论或证据');
  }
  if (record.lastReviewedOn !== null && record.nextReviewDueOn !== null) {
    assert(record.nextReviewDueOn > record.lastReviewedOn, where + ' 下次复核日期须晚于实际复核日期');
  }
  if (record.decision === 'updated') assert(record.releaseSha !== null, where + ' 已发布更新缺 releaseSha');
  const manifest = readJson(manifestFile);
  const currentManifestSha256 = createHash('sha256').update(readFileSync(manifestFile)).digest('hex');
  const currentRevision = manifest && typeof manifest === 'object' ? manifest[record.revisionField] : null;
  assert(typeof currentRevision === 'string' && currentRevision.length > 0, where + ' 来源文件没有有效版本字段 ' + record.revisionField);
  const issues = [];
  if (record.ownerRole === null) issues.push('未指派');
  if (record.lastReviewedOn === null) issues.push('未复核');
  if (record.nextReviewDueOn === null) issues.push('未排期');
  else if (record.nextReviewDueOn < asOf) issues.push('已逾期');
  else if (record.nextReviewDueOn === asOf) issues.push('今日到期');
  if (record.reviewedRevision !== null && record.reviewedRevision !== currentRevision) issues.push('来源版本已变化');
  if (record.reviewedManifestSha256 !== null && record.reviewedManifestSha256 !== currentManifestSha256) issues.push('来源内容已变化');
  if (record.decision === 'update_pending') issues.push('待发布更新');
  if (record.decision === 'withheld') issues.push('待撤除或复核');
  return { id: record.id, label: record.label, manifestPath: record.manifestPath,
    currentRevision, currentManifestSha256, reviewedRevision: record.reviewedRevision, ownerRole: record.ownerRole,
    lastReviewedOn: record.lastReviewedOn, nextReviewDueOn: record.nextReviewDueOn,
    decision: record.decision, issues };
}

export function checkSourceReviews(register, asOf, root = projectRoot) {
  assert(isDay(asOf), '检查日期须为真实 YYYY-MM-DD 日期');
  assert(register && typeof register === 'object' && !Array.isArray(register) &&
    Object.keys(register).length === 2 && register.schemaVersion === 1 && Array.isArray(register.sources) && register.sources.length > 0,
    '复核台账结构无效');
  const seen = new Set();
  const rows = register.sources.map((record, index) => {
    const row = validateRecord(record, index, root, asOf);
    assert(!seen.has(row.id), '复核台账存在重复 ID：' + row.id);
    seen.add(row.id);
    return row;
  });
  const registeredGroups = new Set(rows.map(row => row.manifestPath.split('/')[2]));
  const publicDataDir = path.join(root, 'public', 'data');
  for (const entry of readdirSync(publicDataDir, { withFileTypes: true })) {
    if (entry.name.startsWith('.')) continue;
    if (!entry.isDirectory() && !entry.isFile()) continue;
    if (!registeredGroups.has(entry.name) && !derivedPublicGroups.has(entry.name)) {
      throw new Error('新增公开来源族未纳入复核台账：' + entry.name);
    }
  }
  return { asOf, sourceCount: rows.length, pendingCount: rows.filter(row => row.issues.length > 0).length, rows };
}

function markdown(report) {
  const clean = value => String(value ?? '未填写').replaceAll('|', '\\|').replaceAll('\n', ' ');
  const lines = [
    '# 资料来源复核提醒',
    '',
    '检查日期：' + report.asOf + '。来源族 ' + report.sourceCount + ' 组；待处理 ' + report.pendingCount + ' 组。此检查只读取台账和公开快照版本，不证明逐家机构当前在营。',
    '',
    '| 来源族 | 当前快照版本 | 责任角色 | 实际复核日 | 下次复核日 | 待办 |',
    '| --- | --- | --- | --- | --- | --- |',
    ...report.rows.map(row => '| ' + clean(row.label) + ' | ' + clean(row.currentRevision) + ' | ' + clean(row.ownerRole) + ' | ' + clean(row.lastReviewedOn) + ' | ' + clean(row.nextReviewDueOn) + ' | ' + clean(row.issues.length ? row.issues.join('、') : '无') + ' |'),
    '',
    '处理办法：核对原始来源及投影，记录证据、结论和发布版本后，才更新台账；不能仅修改到期日消除待办。见 docs/operations/source-review.md。',
  ];
  return lines.join('\n') + '\n';
}

function options(argv) {
  const result = { register: defaultRegister, asOf: new Date().toISOString().slice(0, 10), json: false, strict: false, summaryFile: null };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--json' || arg === '--strict') result[arg.slice(2)] = true;
    else if (arg === '--register' || arg === '--as-of' || arg === '--summary-file') {
      assert(i + 1 < argv.length, arg + ' 缺少参数');
      result[arg === '--register' ? 'register' : arg === '--as-of' ? 'asOf' : 'summaryFile'] = argv[++i];
    } else throw new Error('未知参数：' + arg);
  }
  return result;
}

function main(argv) {
  const opts = options(argv);
  const report = checkSourceReviews(readJson(opts.register), opts.asOf);
  const md = markdown(report);
  if (opts.summaryFile !== null) writeFileSync(opts.summaryFile, md, { encoding: 'utf8', flag: 'a' });
  process.stdout.write(opts.json ? JSON.stringify(report) + '\n' : md);
  if (opts.strict && report.pendingCount > 0) process.exitCode = 2;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { main(process.argv.slice(2)); }
  catch (error) { process.stderr.write(error.message + '\n'); process.exitCode = 1; }
}