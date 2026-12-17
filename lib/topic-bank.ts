import { compactSearchText, matchesSearchFields, searchTerms } from './search-keywords';
import type { TopicBankCategoryKey, TopicBankManifest, TopicBankRecord, TopicBankShard } from './topic-bank-types';

export type { TopicBankCategoryKey, TopicBankManifest, TopicBankRecord, TopicBankShard } from './topic-bank-types';

export const TOPIC_BANK_PAGE_SIZE = 20;

export function topicBankDataPath(category: TopicBankManifest['categories'][number]): string {
  return `/data/topic-bank/${category.file}`;
}

export function normalizeTopicBankText(value: string | null | undefined): string {
  return compactSearchText(value);
}

export function topicBankRecordSearchText(record: TopicBankRecord): string {
  return [
    record.title,
    record.question,
    record.topic,
    record.province,
    record.city,
    record.district,
  ].filter(Boolean).join('\n');
}

export interface TopicBankQuery {
  q?: string;
  page?: string | number;
}

export interface TopicBankResult {
  items: TopicBankRecord[];
  total: number;
  page: number;
  pageCount: number;
  q: string;
}

function positivePage(value: string | number | undefined): number {
  const parsed = typeof value === 'number' ? value : Number(value ?? '1');
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : 1;
}

export function queryTopicBank(
  records: readonly TopicBankRecord[],
  query: TopicBankQuery = {},
  pageSize = TOPIC_BANK_PAGE_SIZE,
): TopicBankResult {
  if (!Number.isSafeInteger(pageSize) || pageSize < 1) throw new RangeError('pageSize must be a positive integer');
  const q = (query.q?.trim() ?? '').slice(0, 100);
  const terms = searchTerms(q);
  const filtered = terms.length ? records.filter(record => matchesSearchFields(terms, [
    record.title, record.question, record.topic, record.province, record.city, record.district,
  ])) : records;
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const page = Math.min(positivePage(query.page), pageCount);
  return {
    items: filtered.slice((page - 1) * pageSize, page * pageSize),
    total: filtered.length,
    page,
    pageCount,
    q,
  };
}

export function topicBankCategory(
  manifest: TopicBankManifest,
  key: string | null | undefined,
): TopicBankManifest['categories'][number] {
  return manifest.categories.find(category => category.key === key) ?? manifest.categories[0];
}

export function isTopicBankShard(value: unknown): value is TopicBankShard {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const candidate = value as Partial<TopicBankShard>;
  if (candidate.schemaVersion !== 'topic-bank.v1' ||
    typeof candidate.category !== 'string' || !categoryKey(candidate.category) ||
    typeof candidate.categoryLabel !== 'string' ||
    typeof candidate.recordCount !== 'number' ||
    !Array.isArray(candidate.records)) return false;

  const allowedEnvelopeFields = new Set(['schemaVersion', 'category', 'categoryLabel', 'recordCount', 'records']);
  if (Object.keys(candidate).some(key => !allowedEnvelopeFields.has(key))) return false;
  const allowedFields = new Set(['title', 'question', 'topic', 'province', 'city', 'district']);
  return candidate.records.every(record => {
    if (!record || typeof record !== 'object' || Array.isArray(record) || typeof record.title !== 'string' || !record.title.trim()) {
      return false;
    }
    return Object.entries(record).every(([key, field]) => allowedFields.has(key) && typeof field === 'string' && field.trim().length > 0);
  });
}

export function categoryKey(value: string): value is TopicBankCategoryKey {
  return ['general-knowledge', 'province-policy', 'city-articles', 'district-queries',
    'institution-services', 'policy-news'].includes(value);
}
