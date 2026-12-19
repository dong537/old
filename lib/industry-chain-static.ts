import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { industryChainFactKeys, industryChainIdPattern, industryChainKinds, type IndustryChainRecord, type IndustryChainSource } from './industry-chain';

const snapshotPath = path.join(process.cwd(), 'public', 'data', 'industry-chain', 'records.v1.json');
const datePattern = /^\d{4}-\d{2}-\d{2}$/;
const observedAtPattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$/;

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isText(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function isDate(value: unknown): value is string {
  if (typeof value !== 'string' || !datePattern.test(value)) return false;
  const date = new Date(value + 'T00:00:00Z');
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function isSourceUrl(value: unknown): value is string {
  if (!isText(value)) return false;
  try {
    const url = new URL(value);
    return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password;
  } catch {
    return false;
  }
}

function readSource(value: unknown): IndustryChainSource {
  if (!isObject(value) || !isText(value.sourceId) || !isText(value.name) || !isSourceUrl(value.url) ||
    typeof value.observedAt !== 'string' || !observedAtPattern.test(value.observedAt) || !isDate(value.observedAt.slice(0, 10)) ||
    !Number.isFinite(Date.parse(value.observedAt))) {
    throw new Error('养老产业链资料来源或观察时间无效。');
  }
  const { sourceId, name, url, observedAt } = value;
  return { sourceId, name, url, observedAt };
}

function readRecord(value: unknown): IndustryChainRecord {
  if (!isObject(value) || !isText(value.id) || !industryChainIdPattern.test(value.id) || !isText(value.kind) ||
    !Object.hasOwn(industryChainKinds, value.kind) || !isText(value.name) || !isText(value.status) ||
    (value.region !== null && !isText(value.region)) || (value.publishedAt !== null && !isDate(value.publishedAt)) ||
    !Array.isArray(value.sources) || value.sources.length === 0 || !Array.isArray(value.itemIds) ||
    !value.itemIds.every((id: unknown) => typeof id === 'number' && Number.isInteger(id) && id >= 1 && id <= 63)) {
    throw new Error('养老产业链资料字段或记录标识无效。');
  }
  const { id, name, region, publishedAt, status, itemIds } = value;
  const record: IndustryChainRecord = { id, kind: value.kind as IndustryChainRecord['kind'], name, region, publishedAt, status,
    itemIds, sources: value.sources.map(readSource) };
  for (const key of industryChainFactKeys) {
    const fact = value[key];
    if (fact === undefined) continue;
    if (!isText(fact)) throw new Error('养老产业链资料的可选字段无效。');
    record[key] = fact;
  }
  return record;
}

export function parseIndustryChainSnapshot(value: unknown): IndustryChainRecord[] {
  if (!isObject(value) || value.schemaVersion !== 1 || !Array.isArray(value.records)) {
    throw new Error('养老产业链资料快照版本或结构无效。');
  }
  const records = value.records.map(readRecord);
  if (new Set(records.map(record => record.id.toLowerCase())).size !== records.length) {
    throw new Error('养老产业链资料快照包含重复记录标识。');
  }
  return records.sort((a, b) => (b.publishedAt ?? '').localeCompare(a.publishedAt ?? '') ||
    a.name.localeCompare(b.name, 'zh-CN') || a.id.localeCompare(b.id));
}

let snapshot: IndustryChainRecord[] | undefined;

export function publishedIndustryChainRecords(): readonly IndustryChainRecord[] {
  if (process.env.NODE_ENV === 'production' && snapshot) return snapshot;
  const records = existsSync(snapshotPath)
    ? parseIndustryChainSnapshot(JSON.parse(readFileSync(snapshotPath, 'utf8')) as unknown)
    : [];
  if (process.env.NODE_ENV === 'production') snapshot = records;
  return records;
}

export function getPublishedIndustryChainRecord(id: string): IndustryChainRecord | undefined {
  return publishedIndustryChainRecords().find(record => record.id === id);
}
