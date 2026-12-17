import { matchesSearchFields, searchTerms } from './search-keywords';
import { policySections, type PolicyItem, type PolicySectionKey } from './policy-content-types';

export type PolicyDirectoryType = 'all' | (typeof policySections)[number];

export interface PolicyDirectoryItem {
  id: string;
  title: string;
  section: PolicySectionKey;
  sections: PolicySectionKey[];
  source?: string;
  docNo?: string;
  releaseTime?: string;
  theme?: string;
  standardType?: string;
  fileName?: string;
  fileId?: string;
  excerpt?: string;
}

export interface PolicyDirectoryQuery {
  type?: string;
  q?: string;
  page?: string | number;
}

export interface PolicyDirectoryResult {
  type: PolicyDirectoryType;
  q: string;
  page: number;
  pageCount: number;
  total: number;
  items: PolicyDirectoryItem[];
}

const allowedTypes = new Set<PolicyDirectoryType>(['all', ...policySections]);

function stripMarkup(value = ''): string {
  return value
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;|&#160;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/\s+/g, ' ')
    .trim();
}

function factualExcerpt(content?: string, maxLength = 150): string | undefined {
  const text = stripMarkup(content);
  if (!text) return undefined;
  return text.length > maxLength ? `${text.slice(0, maxLength).trimEnd()}…` : text;
}

export function buildPolicyDirectoryItems(items: PolicyItem[]): PolicyDirectoryItem[] {
  return items.map((item) => ({
    id: item.id,
    title: item.title,
    section: item.section,
    sections: [item.section],
    source: item.source,
    docNo: item.docNo,
    releaseTime: item.releaseTime,
    theme: item.theme,
    standardType: item.standardType,
    fileName: item.fileName,
    fileId: item.fileId,
    excerpt: factualExcerpt(item.content),
  }));
}

function mergeForAllView(items: PolicyDirectoryItem[]): PolicyDirectoryItem[] {
  const grouped = new Map<string, PolicyDirectoryItem>();
  for (const item of items) {
    const current = grouped.get(item.id);
    if (!current) {
      grouped.set(item.id, { ...item, sections: [...item.sections] });
      continue;
    }
    current.sections = policySections.filter((section) =>
      new Set([...current.sections, ...item.sections]).has(section),
    );
    current.source ||= item.source;
    current.docNo ||= item.docNo;
    current.releaseTime ||= item.releaseTime;
    current.excerpt ||= item.excerpt;
  }
  return [...grouped.values()];
}

function normalizedType(value?: string): PolicyDirectoryType {
  return value && allowedTypes.has(value as PolicyDirectoryType)
    ? (value as PolicyDirectoryType)
    : 'zhengce';
}

function normalizeDocumentBrackets(value: string): string {
  return value.replace(/[〔【［]/gu, '[').replace(/[〕】］]/gu, ']');
}

export function queryPolicyDirectory(
  sourceItems: PolicyDirectoryItem[],
  query: PolicyDirectoryQuery,
  pageSize = 10,
): PolicyDirectoryResult {
  const type = normalizedType(query.type);
  const q = String(query.q ?? '').trim().slice(0, 80);
  const categoryItems = type === 'all'
    ? mergeForAllView(sourceItems)
    : sourceItems.filter((item) => item.section === type);
  const terms = searchTerms(normalizeDocumentBrackets(q));
  const filtered = terms.length
    ? categoryItems.filter((item) => matchesSearchFields(terms, [
        item.title, item.source, normalizeDocumentBrackets(item.docNo ?? ''),
        item.theme, item.standardType, item.excerpt,
      ]))
    : categoryItems;
  const sorted = [...filtered].sort((a, b) => {
    const dateOrder = (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '');
    return dateOrder || a.title.localeCompare(b.title, 'zh-CN');
  });
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const requestedPage = Number.parseInt(String(query.page ?? 1), 10);
  const page = Number.isFinite(requestedPage)
    ? Math.min(Math.max(requestedPage, 1), pageCount)
    : 1;
  const start = (page - 1) * pageSize;

  return {
    type,
    q,
    page,
    pageCount,
    total: sorted.length,
    items: sorted.slice(start, start + pageSize),
  };
}

export function sourceLooksSuspicious(source?: string): boolean {
  if (!source) return false;
  return /ADDDFGG|信息来源信息来源|\b(?:undefined|null)\b/i.test(source);
}

export function officialPolicyLink(item: Pick<PolicyItem, 'id' | 'section'>): {
  href: string;
  label: string;
  exact: boolean;
} {
  const id = encodeURIComponent(item.id);
  if (item.section === 'zhengce') {
    return {
      href: `https://yanglao.mca.gov.cn/#/index/policeDocumentDetail?id=${id}`,
      label: '查看官方原文',
      exact: true,
    };
  }
  if (item.section === 'fagui') {
    return {
      href: `https://yanglao.mca.gov.cn/#/index/lawDetail?id=${id}`,
      label: '查看官方原文',
      exact: true,
    };
  }
  if (item.section === 'zixun') {
    return {
      href: `https://yanglao.mca.gov.cn/#/index/newLasterDetail?id=${id}`,
      label: '查看官方原文',
      exact: true,
    };
  }
  return {
    href: 'https://yanglao.mca.gov.cn/#/index/policyCompilationManage',
    label: '到官方栏目核对',
    exact: false,
  };
}
