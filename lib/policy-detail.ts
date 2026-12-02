import { policySections, type PolicyItem, type PolicySectionKey } from './policy-content-types';

export function sanitizePolicyHtml(html?: string): string {
  if (!html) return '';
  return html
    .replace(/<(script|style|iframe|object|embed)\b[\s\S]*?<\/\1>/gi, '')
    .replace(/<(script|style|iframe|object|embed)\b[^>]*\/?\s*>/gi, '')
    .replace(/\s+on\w+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '')
    .replace(/(href|src)\s*=\s*(["'])\s*javascript:[\s\S]*?\2/gi, '$1="#"')
    .replace(/<a\b([^>]*)>/gi, (_match, attributes: string) => {
      const clean = attributes
        .replace(/\s+target\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '')
        .replace(/\s+rel\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '');
      return `<a${clean} target="_blank" rel="noopener noreferrer">`;
    })
    .replace(/<img\b(?![^>]*\bloading=)([^>]*)>/gi, '<img loading="lazy"$1>');
}

export function sectionMemberships(items: PolicyItem[], id: string): PolicySectionKey[] {
  const actual = new Set(items.filter((item) => item.id === id).map((item) => item.section));
  return [...policySections, 'anquan' as const].filter((section) => actual.has(section));
}

export function relatedPolicyItems(items: PolicyItem[], current: PolicyItem, limit = 4): PolicyItem[] {
  const unique = new Map<string, PolicyItem>();
  for (const item of items) {
    if (item.section !== current.section || item.id === current.id || unique.has(item.id)) continue;
    unique.set(item.id, item);
  }
  return [...unique.values()]
    .sort((a, b) => (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '') || a.title.localeCompare(b.title, 'zh-CN'))
    .slice(0, limit);
}
