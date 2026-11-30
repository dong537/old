import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { buildEnterpriseArticle, isEnterpriseArticle, isValidEnterpriseCreditCode } from '../lib/enterprise-article-copy';
import type { QccNationalDetailRecord, QccNationalManifest } from '../lib/qcc-national-types';
import { checkEnterpriseArticlesOutput } from '../scripts/check-enterprise-articles-output';
import { generateEnterpriseArticlesOutput, planEnterpriseArticles, type EnterpriseArticleSourceLock } from '../scripts/generate-enterprise-articles';

const characters = '0123456789ABCDEFGHJKLMNPQRTUWXY';
const weights = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];
function creditCode(body: string): string {
  const sum = weights.reduce((total, weight, at) => total + characters.indexOf(body[at]) * weight, 0);
  return body + characters[(31 - sum % 31) % 31];
}
const firstCode = creditCode('91440101MA0000001');
const secondCode = creditCode('91440101MA0000002');
const source = { id: 'qcc-source-' + 'a'.repeat(16), filename: '已核对工商资料.xlsx', sha256: 'a'.repeat(64), rowCount: 4 };
const sourceSnapshotId = 'v1-enterprise-test';
const context = { source, sourceSnapshotId, exportedAt: '2026-11-16' };
const provinceSlug = 'p-111111111111';
const citySlug = 'c-222222222222';
const directory = `${provinceSlug}/${citySlug}`;
const lock: EnterpriseArticleSourceLock = { snapshotId: sourceSnapshotId, exportedAt: '2026-11-16', sourceFiles: 1,
  sourceRows: 4, total: 2, missing: 1, invalid: 1 };

function record(rowNumber = 3): QccNationalDetailRecord {
  return { id: 'qcc-n-' + String(rowNumber).padStart(20, '0'), rowNumber, name: `资料主体${rowNumber}`,
    province: '广东省', city: '广州', district: null, subjectType: '有限责任公司', registrationStatus: '注销',
    sourceId: source.id, sourceFields: { 企业简介: '全球领先、专家审核、实地体验的优质养老机构。', 邮箱: '[已遮蔽]' },
    creditCode: firstCode, codeValidity: 'valid', legalRepresentative: '张某', establishedAt: '2012-03-15',
    registeredCapital: '123.456万元', organizationCode: null, registrationNo: null, taxId: null,
    businessTerm: '2012-03-15 至 无固定期限', insuredPersons: '0', insuredYear: '2024年报', nationalIndustry: '软件和信息技术服务业',
    address: '登记路123号', mailingAddress: null, businessScope: '软件开发；养老服务。（依法须经批准的项目，经相关部门批准后方可开展经营活动）',
    formerName: '资料主体旧名称,\n原旧名称', englishName: null, companySize: null };
}

async function fixture() {
  const root = await mkdtemp(path.join(tmpdir(), 'enterprise-articles-'));
  const sourceRoot = path.join(root, 'data', 'qcc-national');
  const cityRoot = path.join(sourceRoot, directory);
  await mkdir(cityRoot, { recursive: true });
  const records = [record(3), { ...record(4), codeValidity: 'missing', creditCode: null },
    { ...record(5), codeValidity: 'invalid_checksum', creditCode: firstCode.slice(0, -1) + (firstCode.endsWith('0') ? '1' : '0') },
    { ...record(6), registrationStatus: '存续', creditCode: secondCode }];
  const manifest: QccNationalManifest = { schemaVersion: 1, snapshotId: sourceSnapshotId, exportedAt: '2026-11-16',
    rowCount: 4, sourceFiles: [{ ...source }], provinces: [{ slug: provinceSlug, name: '广东省', count: 4,
      cities: [{ slug: citySlug, name: '广州', count: 4, indexPath: `${directory}/index.v1.json` }] }] };
  const index = { schemaVersion: 1, snapshotId: sourceSnapshotId, provinceSlug, citySlug,
    records: records.map(item => ({ id: item.id, rowNumber: item.rowNumber, name: item.name, province: item.province,
      city: item.city, district: item.district, subjectType: item.subjectType, registrationStatus: item.registrationStatus,
      sourceId: item.sourceId, chunk: 'chunk-001.v1.json' })) };
  const chunk = { schemaVersion: 1, snapshotId: sourceSnapshotId, provinceSlug, citySlug, records };
  async function write() {
    await writeFile(path.join(sourceRoot, 'manifest.v1.json'), JSON.stringify(manifest));
    await writeFile(path.join(cityRoot, 'index.v1.json'), JSON.stringify(index));
    await writeFile(path.join(cityRoot, 'chunk-001.v1.json'), JSON.stringify(chunk));
  }
  await write();
  return { root, manifest, index, chunk, write, output: path.join(root, 'data', 'enterprise-articles') };
}

test('文章使用登记事实、完整范围及来源定位，保留注销、零值与历史日期', () => {
  const input = record();
  const article = buildEnterpriseArticle(input, context);
  assert.equal(isEnterpriseArticle(article), true);
  assert.equal(article.id, input.id);
  assert.equal(article.creditCode, firstCode);
  assert.equal(article.registrationStatus, '注销');
  assert.equal(article.publishedAt, '2026-11-30');
  assert.equal(article.evidenceAsOf, '2026-11-16');
  assert.deepEqual(article.source, { sourceId: source.id, filename: source.filename, sha256: source.sha256, rowNumber: 3 });
  const prose = article.sections.flatMap(section => section.paragraphs).join('\n');
  assert.ok(prose.includes(input.businessScope!));
  assert.ok(prose.includes(input.formerName!));
  assert.match(prose, /注意：本快照标记该主体为“注销”/);
  assert.match(prose, /参保人数记录为“0”/);
  assert.match(prose, /不能直接推断为没有员工/);
  assert.match(prose, /参保人数不等于护理人员/);
  assert.match(prose, /不能仅凭企业名称、行业或经营范围/);
  assert.match(prose, /本条快照未提供以下字段：区县/);
  assert.doesNotMatch(prose, /全球领先|优质养老机构/);
  assert.equal(Object.hasOwn(article, 'sourceFields'), false);
  assert.equal(Object.hasOwn(article, 'businessScope'), false);
});

test('未知与缺项按原事实表述，不把缺项或未知改为零，也不新增无依据曾用名', () => {
  const article = buildEnterpriseArticle({ ...record(), insuredPersons: '未知', insuredYear: null,
    registeredCapital: null, businessScope: null, formerName: null }, context);
  const prose = article.sections.flatMap(section => section.paragraphs).join('\n');
  assert.match(prose, /参保人数记录为“未知”/);
  assert.match(prose, /参保人数所属年报未提供/);
  assert.match(prose, /注册资本未提供/);
  assert.match(prose, /本快照未提供经营范围/);
  assert.equal(article.sections.some(section => section.heading === '曾用名'), false);
  assert.equal(isEnterpriseArticle({ ...article, contact: '13800000000' }), false);
});

test('GB32100校验拒绝占位、错误码与valid误标，接受最后一条真实原表行号', () => {
  assert.equal(isValidEnterpriseCreditCode(firstCode), true);
  for (const code of ['000000000000000000', '13800000000', firstCode.slice(0, 17), firstCode.slice(0, 17) + 'Z']) {
    assert.equal(isValidEnterpriseCreditCode(code), false);
    assert.throws(() => buildEnterpriseArticle({ ...record(), creditCode: code }, context), /信用代码无效/);
  }
  assert.equal(buildEnterpriseArticle(record(6), context).source.rowNumber, source.rowCount + 2);
  assert.throws(() => buildEnterpriseArticle(record(7), context), /来源定位无效/);
});

test('整批生成严格排除缺失与错误码、保留最后一行且相同内容不重写', async () => {
  const files = await fixture();
  try {
    const generated = await generateEnterpriseArticlesOutput(files.root, lock);
    assert.equal(generated.total, 2);
    assert.equal(generated.written, 3);
    const manifestPath = path.join(files.output, 'manifest.v1.json');
    const before = (await stat(manifestPath)).mtimeMs;
    const manifest = JSON.parse(await readFile(manifestPath, 'utf8'));
    assert.deepEqual(manifest.excluded, { missing: 1, invalid: 1 });
    assert.equal(manifest.provinces[0].cities[0].count, 2);
    const checked = await checkEnterpriseArticlesOutput(files.root, lock);
    assert.equal(checked.total, 2);
    assert.equal(checked.filesChecked, 3);
    const rerun = await generateEnterpriseArticlesOutput(files.root, lock);
    assert.equal(rerun.written, 0);
    assert.equal(rerun.unchanged, 3);
    assert.equal((await stat(manifestPath)).mtimeMs, before);
    await assert.rejects(checkEnterpriseArticlesOutput(files.root), /已批准的完整批次/);
  } finally { await rm(files.root, { recursive: true, force: true }); }
});

test('源重复有效代码、源行重复、数量变更和未知代码状态全部报错', async () => {
  const files = await fixture();
  try {
    files.chunk.records[3].creditCode = firstCode;
    await files.write();
    await assert.rejects(planEnterpriseArticles(files.root, lock), /重复统一社会信用代码/);
    files.chunk.records[3].creditCode = secondCode;
    files.index.records[3].rowNumber = 3;
    await files.write();
    await assert.rejects(planEnterpriseArticles(files.root, lock), /重复记录/);
    files.index.records[3].rowNumber = 6;
    files.chunk.records[1].codeValidity = 'unrecognized';
    await files.write();
    await assert.rejects(planEnterpriseArticles(files.root, lock), /未知信用代码/);
    files.chunk.records[1].codeValidity = 'missing';
    await files.write();
    await assert.rejects(planEnterpriseArticles(files.root, { ...lock, total: 3 }), /批次数量变更/);
  } finally { await rm(files.root, { recursive: true, force: true }); }
});

test('每100篇分块，101个主体无遗漏且索引定位到正确分块', async () => {
  const files = await fixture();
  const largeLock = { ...lock, sourceRows: 101, total: 101, missing: 0, invalid: 0 };
  try {
    const records = Array.from({ length: 101 }, (_, at) => ({ ...record(at + 3),
      creditCode: creditCode('91440101MA' + String(at + 1).padStart(7, '0')) }));
    files.chunk.records = records;
    files.index.records = records.map(item => ({ id: item.id, rowNumber: item.rowNumber, name: item.name,
      province: item.province, city: item.city, district: item.district, subjectType: item.subjectType,
      registrationStatus: item.registrationStatus, sourceId: item.sourceId, chunk: 'chunk-001.v1.json' }));
    files.manifest.rowCount = 101;
    files.manifest.sourceFiles[0].rowCount = 101;
    files.manifest.provinces[0].count = 101;
    files.manifest.provinces[0].cities[0].count = 101;
    await files.write();
    const result = await generateEnterpriseArticlesOutput(files.root, largeLock);
    assert.equal(result.total, 101);
    const outputIndex = JSON.parse(await readFile(path.join(files.output, directory, 'index.v1.json'), 'utf8'));
    assert.equal(outputIndex.records.length, 101);
    assert.equal(outputIndex.records[99].chunk, 'chunk-001.v1.json');
    assert.equal(outputIndex.records[100].chunk, 'chunk-002.v1.json');
    assert.equal(JSON.parse(await readFile(path.join(files.output, directory, 'chunk-001.v1.json'), 'utf8')).records.length, 100);
    assert.equal(JSON.parse(await readFile(path.join(files.output, directory, 'chunk-002.v1.json'), 'utf8')).records.length, 1);
    assert.equal((await checkEnterpriseArticlesOutput(files.root, largeLock)).filesChecked, 4);
  } finally { await rm(files.root, { recursive: true, force: true }); }
});

test('整批核验逐篇比对正文、完整范围、来源和导出根，拒绝多余及缺失文件', async () => {
  const files = await fixture();
  try {
    await generateEnterpriseArticlesOutput(files.root, lock);
    const chunkPath = path.join(files.output, directory, 'chunk-001.v1.json');
    const original = await readFile(chunkPath, 'utf8');
    const chunk = JSON.parse(original);
    chunk.records[0].sections[0].paragraphs[0] = '伪造的服务评测';
    await writeFile(chunkPath, JSON.stringify(chunk) + '\n');
    await assert.rejects(checkEnterpriseArticlesOutput(files.root, lock), /重建结果不一致/);
    await writeFile(chunkPath, original);
    files.chunk.records[0].businessScope = '经过变更的完整范围';
    await files.write();
    await assert.rejects(checkEnterpriseArticlesOutput(files.root, lock), /重建结果不一致/);
    files.chunk.records[0].businessScope = record().businessScope;
    await files.write();
    await writeFile(path.join(files.output, 'extra.json'), '{}');
    await assert.rejects(checkEnterpriseArticlesOutput(files.root, lock), /未批准或多余文件/);
    await assert.rejects(generateEnterpriseArticlesOutput(files.root, lock), /旧文件/);
    await rm(path.join(files.output, 'extra.json'));
    await rm(chunkPath);
    await assert.rejects(checkEnterpriseArticlesOutput(files.root, lock), /输出缺失/);
  } finally { await rm(files.root, { recursive: true, force: true }); }
});
