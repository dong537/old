import {
  isVerifiedSubjectDetailRecord, isVerifiedSubjectIndexRecord, validVerifiedSubjectManifest,
} from '../lib/verified-subject-search';
import type { VerifiedSubjectManifest } from '../lib/verified-subject-types';

const prefix = 'data/verified-subjects/';
const manifestPath = prefix + 'manifest.v1.json';
const indexPath = /^data\/verified-subjects\/(p-[0-9a-f]{12})\/(c-[0-9a-f]{12})\/index\.v1\.json$/;
const chunkPath = /^data\/verified-subjects\/(p-[0-9a-f]{12})\/(c-[0-9a-f]{12})\/(chunk-\d{3,}\.v1\.json)$/;
const phonePattern = /(?<!\d)1[3-9]\d{9}(?!\d)/;
const landlinePattern = /(?<!\d)0\d{2,3}[-\s]?\d{7,8}(?!\d)/;
const emailPattern = /[\w.%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;
const freeTextFields = ['name', 'subjectName', 'legalRepresentative', 'registeredAddress', 'facilityAddress'] as const;

function fail(reason: string): never {
  throw new Error('可信工商主体投影' + reason);
}

function object(value: unknown, where: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) fail('结构错误：' + where);
  return value as Record<string, unknown>;
}

function parse(content: string, where: string): Record<string, unknown> {
  let value: unknown;
  try {
    value = JSON.parse(content);
  } catch {
    fail('不是有效JSON：' + where);
  }
  return object(value, where);
}

function exactKeys(value: Record<string, unknown>, expected: string[], where: string): void {
  const keys = Object.keys(value).sort();
  const allowed = [...expected].sort();
  if (keys.length !== allowed.length || keys.some((key, index) => key !== allowed[index])) {
    fail('字段不在白名单：' + where);
  }
}

function container(raw: Record<string, unknown>, where: string, locked: VerifiedSubjectManifest,
  provinceSlug: string, citySlug: string): readonly unknown[] {
  exactKeys(raw, ['schemaVersion', 'snapshotId', 'provinceSlug', 'citySlug', 'records'], where);
  if (raw.schemaVersion !== 1) fail('数据版本无效：' + where);
  if (raw.snapshotId !== locked.snapshotId) fail('快照编号与清单不一致：' + where);
  if (raw.provinceSlug !== provinceSlug) fail('省份标识与路径不一致：' + where);
  if (raw.citySlug !== citySlug) fail('城市标识与路径不一致：' + where);
  if (!Array.isArray(raw.records)) fail('记录数组缺失：' + where);
  return raw.records;
}

/** Rejects a projection whose files, counts or record tiers disagree with its manifest. */
export function validateVerifiedSubjectsOutput(files: ReadonlyMap<string, string>): void {
  const manifestRaw = files.get(manifestPath);
  if (manifestRaw === undefined) fail('缺失清单：' + manifestPath);
  const manifest = parse(manifestRaw, manifestPath);
  if (!validVerifiedSubjectManifest(manifest)) fail('清单格式无效：' + manifestPath);
  const locked = manifest as VerifiedSubjectManifest;

  const cities = new Map<string, { province: string; city: string; count: number }>();
  for (const province of locked.provinces) {
    for (const city of province.cities) {
      const key = province.slug + '/' + city.slug;
      if (cities.has(key)) fail('清单城市重复：' + key);
      if (city.indexPath !== key + '/index.v1.json') fail('城市索引路径未经批准：' + city.indexPath);
      cities.set(key, { province: province.name, city: city.name, count: city.count });
    }
  }

  const indexFiles: { key: string; relative: string; content: string }[] = [];
  const chunkFiles: { key: string; relative: string; content: string }[] = [];
  for (const [relative, content] of files) {
    if (relative === manifestPath) continue;
    const indexMatch = relative.match(indexPath);
    if (indexMatch) {
      indexFiles.push({ key: indexMatch[1] + '/' + indexMatch[2], relative, content });
      continue;
    }
    const chunkMatch = relative.match(chunkPath);
    if (!chunkMatch) fail('目录含未经批准文件：' + relative);
    chunkFiles.push({ key: chunkMatch[1] + '/' + chunkMatch[2], relative, content });
  }

  const indexIds = new Map<string, Set<string>>();
  const expectedChunks = new Map<string, Set<string>>();
  for (const file of indexFiles) {
    const location = cities.get(file.key);
    if (!location) fail('索引文件不属于清单中的城市：' + file.relative);
    const [provinceSlug, citySlug] = file.key.split('/');
    const records = container(parse(file.content, file.relative), file.relative, locked, provinceSlug, citySlug);
    if (records.length !== location.count) fail('城市索引条数与清单不一致：' + file.relative);
    const ids = new Set<string>();
    const chunks = new Set<string>();
    for (const record of records) {
      if (!isVerifiedSubjectIndexRecord(record)) fail('索引记录格式无效：' + file.relative);
      if (ids.has(record.id)) fail('索引记录标识重复：' + file.relative);
      ids.add(record.id);
      chunks.add(record.chunk);
    }
    if (indexIds.has(file.key)) fail('城市索引重复：' + file.relative);
    indexIds.set(file.key, ids);
    expectedChunks.set(file.key, chunks);
  }
  if (indexIds.size !== cities.size) fail('城市索引数量与清单不一致');

  let rows = 0;
  let verifiedRows = 0;
  for (const file of chunkFiles) {
    const location = cities.get(file.key);
    if (!location) fail('分块文件不属于清单中的城市：' + file.relative);
    const filename = file.relative.slice(file.relative.lastIndexOf('/') + 1);
    if (!expectedChunks.get(file.key)?.has(filename)) fail('分块未被城市索引引用：' + file.relative);
    const [provinceSlug, citySlug] = file.key.split('/');
    const records = container(parse(file.content, file.relative), file.relative, locked, provinceSlug, citySlug);
    const ids = new Set<string>();
    for (const record of records) {
      if (!isVerifiedSubjectDetailRecord(record)) fail('详情记录格式无效：' + file.relative);
      if (!indexIds.get(file.key)?.has(record.id)) fail('详情记录不在城市索引中：' + file.relative + ' / ' + record.id);
      if (ids.has(record.id)) fail('详情记录标识重复：' + file.relative);
      ids.add(record.id);
      if (record.province !== location.province) fail('详情省份与清单不一致：' + file.relative);
      if (record.city !== location.city) fail('详情城市与清单不一致：' + file.relative);
      for (const field of freeTextFields) {
        const value = record[field];
        if (typeof value !== 'string') continue;
        if (phonePattern.test(value) || landlinePattern.test(value) || emailPattern.test(value)) {
          fail('详情含未脱敏的联系方式：' + file.relative + ' / ' + field);
        }
      }
      if (record.trust === 'verified') verifiedRows++;
      rows++;
    }
  }

  if (rows !== locked.rowCount) fail('详情总条数与清单不一致：' + rows);
  if (verifiedRows !== locked.verifiedCount) fail('可信档案条数与清单不一致：' + verifiedRows);
}
