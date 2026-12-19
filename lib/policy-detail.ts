import sanitizeHtml from 'sanitize-html';
import { policySections, type PolicyItem, type PolicySectionKey } from './policy-content-types';

export function sanitizePolicyHtml(html?: string): string {
  if (!html) return '';
  return sanitizeHtml(html, {
    allowedTags: [...sanitizeHtml.defaults.allowedTags, 'img'],
    allowedAttributes: {
      '*': ['class', 'id', 'title'],
      a: ['href', 'name', 'target', 'rel'],
      img: ['src', 'alt', 'width', 'height', 'loading'],
      th: ['colspan', 'rowspan', 'scope'],
      td: ['colspan', 'rowspan'],
    },
    allowedSchemes: ['http', 'https', 'mailto', 'tel'],
    allowedSchemesByTag: { img: ['http', 'https'] },
    allowProtocolRelative: false,
    transformTags: {
      a: (_tagName, attributes) => ({
        tagName: 'a',
        attribs: { ...attributes, target: '_blank', rel: 'noopener noreferrer' },
      }),
      img: (_tagName, attributes) => ({
        tagName: 'img',
        attribs: { ...attributes, loading: 'lazy' },
      }),
    },
  });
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
