import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { validateVerifiedSubjectsOutput } from '../scripts/check-verified-subjects-output';
import {
  factText, isRegistrationCaution, toVerifiedSubjectCard, toVerifiedSubjectDetail,
} from '../lib/verified-subject-dto';
import { searchVerifiedSubjects, validVerifiedSubjectManifest } from '../lib/verified-subject-search';
import type { VerifiedSubjectRecord } from '../lib/verified-subject-types';

const root = path.resolve(fileURLToPath(new URL('..', import.meta.url)));
const dataRoot = path.join(root, 'public', 'data', 'verified-subjects');

function readProjection(): Map<string, string> {
  const files = new Map<string, string>();
  const walk = (folder: string) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const file = path.join(folder, entry.name);
      if (entry.isDirectory()) { walk(file); continue; }
      files.set(path.relative(path.join(root, 'public'), file).replaceAll('\\', '/'), readFileSync(file, 'utf8'));
    }
  };
  walk(dataRoot);
  return files;
}

function record(overrides: Partial<VerifiedSubjectRecord> = {}): VerifiedSubjectRecord {
  return {
    id: 'vs-0123456789ab', rowNumber: 42, name: '示例颐养院', province: '浙江省', city: '杭州市',
    district: '桐庐县', creditCode: '91330122MA2B7X0Q1T', trust: 'verified',
    subjectName: '桐庐示例养老服务有限公司', subjectType: '企业', registrationStatus: '存续',
    legalRepresentative: '张三', registeredCapitalWan: 500, establishedAt: '2019-03-04',
    registeredAddress: '浙江省杭州市桐庐县城南街道示例路 1 号', insuredPersons: 12,
    matchLevel: 'A', matchBasis: 'A1 同一18位主体代码（代码直连，无推断）',
    geoConsistency: '区县', bedsTotal: 120, facilityAddress: '示例路 1 号',
    ...overrides,
  };
}

test('可信工商投影通过发布校验', () => {
  const files = readProjection();
  assert.ok(files.size > 100, '投影文件应包含清单、城市索引与分块');
  validateVerifiedSubjectsOutput(files);
  const manifest = JSON.parse(files.get('data/verified-subjects/manifest.v1.json')!);
  assert.ok(validVerifiedSubjectManifest(manifest));
  assert.equal(manifest.registryType, '工商');
  assert.equal(manifest.evidenceGate, '双源印证');
  assert.equal(manifest.verifiedCount + manifest.codeOnlyCount, manifest.rowCount);
  assert.equal(manifest.provinces.length, 30);
});

test('篡改条数或夹带未脱敏联系方式会被拦截', () => {
  const manifest = JSON.parse(readProjection().get('data/verified-subjects/manifest.v1.json')!);
  const broken = structuredClone(manifest);
  broken.rowCount += 1;
  const files = new Map<string, string>([['data/verified-subjects/manifest.v1.json', JSON.stringify(broken)]]);
  assert.throws(() => validateVerifiedSubjectsOutput(files), /可信工商主体投影/);

  const full = readProjection();
  const chunkKey = [...full.keys()].find(key => /\/chunk-\d{3}\.v1\.json$/.test(key));
  assert.ok(chunkKey);
  const chunk = JSON.parse(full.get(chunkKey!)!);
  chunk.records[0].facilityAddress = '示例路 1 号 联系电话 13812345678';
  full.set(chunkKey!, JSON.stringify(chunk));
  assert.throws(() => validateVerifiedSubjectsOutput(full), /未脱敏的联系方式/);
});

test('展示 DTO 不把未取得的档案字段写成空值', () => {
  const detail = toVerifiedSubjectDetail(record());
  assert.equal(detail.card.trust, 'verified');
  assert.equal(detail.card.hasProfile, true);
  assert.equal(detail.card.regionPath, '浙江省 · 杭州市 · 桐庐县');
  const capital = detail.profile.find(item => item.key === 'registeredCapitalWan')!;
  assert.equal(capital.state, 'recorded');
  assert.equal(capital.text, '500 万元');
  assert.equal(factText(capital), '500 万元');

  const codeOnly = toVerifiedSubjectDetail(record({
    trust: 'code-only', subjectName: null, subjectType: null, registrationStatus: null,
    legalRepresentative: null, registeredCapitalWan: null, establishedAt: null,
    registeredAddress: null, insuredPersons: null, matchLevel: 'E',
  }));
  assert.equal(codeOnly.card.hasProfile, false);
  const representative = codeOnly.profile.find(item => item.key === 'legalRepresentative')!;
  assert.equal(representative.state, 'missing');
  assert.equal(representative.text, null);
  assert.equal(factText(representative), '来源未提供');
  assert.match(codeOnly.notes.join(''), /未取得工商档案字段/);
});

test('注销与吊销状态在详情里先给出警示', () => {
  assert.equal(isRegistrationCaution('存续'), false);
  assert.equal(isRegistrationCaution('注销'), true);
  assert.equal(isRegistrationCaution(null), false);
  const detail = toVerifiedSubjectDetail(record({ registrationStatus: '吊销' }));
  assert.match(detail.notes[0], /吊销/);
});

test('城市索引检索按可信层级与关键词过滤', () => {
  const records = [
    { id: 'vs-0123456789ab', rowNumber: 2, name: '杭州市示例颐养院', district: '桐庐县',
      creditCode: '91330122MA2B7X0Q1T', trust: 'verified' as const, chunk: 'chunk-001.v1.json' },
    { id: 'vs-ba9876543210', rowNumber: 3, name: '杭州市仅有代码的护理院', district: null,
      creditCode: '91330122MA2B7X0Q2R', trust: 'code-only' as const, chunk: 'chunk-001.v1.json' },
  ];
  assert.equal(searchVerifiedSubjects(records, {}).total, 2);
  assert.equal(searchVerifiedSubjects(records, { trust: 'code-only' }).total, 1);
  assert.equal(searchVerifiedSubjects(records, { q: '护理' }).total, 1);
  assert.equal(searchVerifiedSubjects(records, { trust: 'bogus' }).trust, '');
  assert.match(searchVerifiedSubjects(records, { q: 'x'.repeat(80) }).issues.join(''), /最多 60 个字符/);
  assert.equal((toVerifiedSubjectCard(records[0])).hasProfile, true);
});
