import { mcaPublicDetailHref } from './mca-public-ui';
import { compactSearchText, searchTerms } from './search-keywords';
import type { McaCatalogIndexRecord } from './mca-catalog-types';

/** The candidate list is intentionally small so a submitter must review it. */
export const EDITORIAL_INSTITUTION_CANDIDATE_LIMIT = 20;

export type EditorialInstitutionCandidateMatch = 'exact' | 'contains' | 'token';

export interface EditorialInstitutionCandidate {
  institutionId: string;
  name: string;
  region: string | null;
  address: string | null;
  detailHref: string;
  match: EditorialInstitutionCandidateMatch;
  score: number;
}

export interface EditorialInstitutionCandidateResult {
  query: string;
  normalizedQuery: string;
  total: number;
  truncated: boolean;
  candidates: EditorialInstitutionCandidate[];
  requiresConfirmation: true;
  issues: string[];
}

export type EditorialInstitutionRecord = Pick<McaCatalogIndexRecord,
  'mcaId' | 'name' | 'regionLabel' | 'regionPath' | 'address' | 'detailPath'>;

const MAX_QUERY_LENGTH = 120;
const CONTROL_CHARACTER_PATTERN = /[\u0000-\u001f\u007f]/u;
const NAME_SEPARATOR_PATTERN = /[\s\u3000\-—–_·・,，。.!！?？:：;；/\\()[\]{}（）【】「」『』<>《》"“”‘’'`]/gu;

/** Normalize presentation punctuation while keeping the institution's substantive name. */
export function normalizeInstitutionName(value: string): string {
  return compactSearchText(value).replace(NAME_SEPARATOR_PATTERN, '');
}

function cleanQuery(value: string, issues: string[]): { query: string; normalizedQuery: string } {
  const query = value.trim();
  if (!query) return { query: '', normalizedQuery: '' };
  if (CONTROL_CHARACTER_PATTERN.test(query)) {
    issues.push('机构名称不能包含控制字符。');
    return { query: '', normalizedQuery: '' };
  }
  const limited = [...query].slice(0, MAX_QUERY_LENGTH).join('');
  if (limited.length !== query.length) issues.push('机构名称最多 120 个字符，已截取。');
  return { query: limited, normalizedQuery: normalizeInstitutionName(limited) };
}

function nameTokens(value: string): string[] {
  return searchTerms(value);
}

function candidateFor(record: EditorialInstitutionRecord, query: string, normalizedQuery: string): EditorialInstitutionCandidate | null {
  if (!record.detailPath || typeof record.name !== 'string' || !record.name.trim()) return null;
  const normalizedName = normalizeInstitutionName(record.name);
  if (!normalizedName || !normalizedQuery) return null;

  let match: EditorialInstitutionCandidateMatch;
  let score: number;
  if (normalizedName === normalizedQuery) {
    match = 'exact';
    score = 100;
  } else if (normalizedName.includes(normalizedQuery) || normalizedQuery.includes(normalizedName)) {
    match = 'contains';
    score = 80;
  } else {
    const queryTokens = [...new Set(nameTokens(query))];
    const nameTokenText = nameTokens(record.name).join('');
    const matchedTokens = queryTokens.filter(token => nameTokenText.includes(token));
    if (!queryTokens.length || matchedTokens.length !== queryTokens.length) return null;
    match = 'token';
    score = Math.round(60 * matchedTokens.length / queryTokens.length);
  }

  return {
    institutionId: record.mcaId,
    name: record.name,
    region: record.regionPath ?? record.regionLabel,
    address: record.address,
    detailHref: mcaPublicDetailHref(record.mcaId),
    match,
    score,
  };
}

/**
 * Find public institutions that can be associated with an editorial article.
 * A name match is only a candidate. Callers must ask the submitter to confirm
 * the returned institutionId before writing the article file.
 */
export function findEditorialInstitutionCandidates(
  records: readonly EditorialInstitutionRecord[], value: string,
): EditorialInstitutionCandidateResult {
  const issues: string[] = [];
  const { query, normalizedQuery } = cleanQuery(value, issues);
  if (!normalizedQuery) {
    if (!issues.length) issues.push('请填写机构名称。');
    return { query, normalizedQuery, total: 0, truncated: false, candidates: [], requiresConfirmation: true, issues };
  }

  const matches = records
    .map(record => candidateFor(record, query, normalizedQuery))
    .filter((candidate): candidate is EditorialInstitutionCandidate => candidate !== null)
    .sort((left, right) => right.score - left.score || left.name.localeCompare(right.name, 'zh-CN') ||
      (left.region ?? '').localeCompare(right.region ?? '', 'zh-CN') || left.institutionId.localeCompare(right.institutionId));
  const total = matches.length;
  const truncated = total > EDITORIAL_INSTITUTION_CANDIDATE_LIMIT;
  const candidates = matches.slice(0, EDITORIAL_INSTITUTION_CANDIDATE_LIMIT);

  return { query, normalizedQuery, total, truncated, candidates, requiresConfirmation: true, issues };
}

/** Require an explicit candidate ID before an article is associated with an institution. */
export function confirmEditorialInstitutionCandidate(
  result: EditorialInstitutionCandidateResult,
  institutionId: string,
): EditorialInstitutionCandidate {
  const candidate = result.candidates.find(item => item.institutionId === institutionId);
  if (!candidate) throw new Error('机构 ID 不在本次名称检索候选中，请重新检索并确认。');
  return candidate;
}
