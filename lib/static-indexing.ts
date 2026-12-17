const HTML_COMMENT = /<!--[\s\S]*?-->/g;
const HTML_SCRIPT_OR_STYLE = /<(?:script|style)\b[\s\S]*?<\/(?:script|style)\s*>/gi;
const META_TAG = /<meta\b[^>]*>/gi;
const LINK_TAG = /<link\b[^>]*>/gi;
const ATTRIBUTE = /([:\w-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;

function withoutNonMetadataMarkup(html: string): string {
  return html.replace(HTML_COMMENT, match => ' '.repeat(match.length))
    .replace(HTML_SCRIPT_OR_STYLE, match => match.replace(/[^\r\n]/g, ' '));
}

function attributes(tag: string): Map<string, string> {
  const result = new Map<string, string>();
  const body = tag.slice(1, -1);
  ATTRIBUTE.lastIndex = 0;
  for (let match = ATTRIBUTE.exec(body); match; match = ATTRIBUTE.exec(body)) {
    result.set(match[1].toLowerCase(), match[2] ?? match[3] ?? match[4] ?? '');
  }
  return result;
}

/** Return true only when a real robots meta tag contains the noindex token. */
export function hasNoindexRobotsMeta(html: string): boolean {
  const source = withoutNonMetadataMarkup(html);
  for (const match of source.matchAll(META_TAG)) {
    const attrs = attributes(match[0]);
    const name = attrs.get('name')?.trim().toLowerCase();
    if (name !== 'robots' && name !== 'googlebot') continue;
    const tokens = (attrs.get('content') ?? '').toLowerCase().split(/[\s,]+/).filter(Boolean);
    if (tokens.includes('noindex')) return true;
  }
  return false;
}

function encodeSegment(segment: string): string {
  return encodeURIComponent(segment).replace(/[!'()*]/g, (char) =>
    `%${char.charCodeAt(0).toString(16).toUpperCase()}`);
}

/** Convert an exported index.html path to its canonical route path. */
export function routeFromHtml(relativePath: string, basePath: string): string | null {
  if (relativePath === '404.html' || relativePath === '404/index.html') return null;
  const directory = relativePath === 'index.html' ? '' : relativePath.endsWith('/index.html')
    ? relativePath.slice(0, -'/index.html'.length) : null;
  if (directory === null) return null;
  const segments = directory.split('/').filter(Boolean).map(encodeSegment);
  const suffix = segments.length ? `${segments.join('/')}/` : '';
  return `${basePath}/${suffix}`;
}

function escapeAttribute(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function canonicalLink(canonicalUrl: string): string {
  return `<link rel="canonical" href="${escapeAttribute(canonicalUrl)}"/>`;
}

function replaceHref(tag: string, canonicalUrl: string): string {
  const escaped = escapeAttribute(canonicalUrl);
  if (/\bhref\s*=\s*/i.test(tag)) {
    return tag.replace(/(\bhref\s*=\s*)("[^"]*"|'[^']*'|[^\s"'=<>`]+)/i,
      `$1"${escaped}"`);
  }
  return tag.replace(/\s*\/?\s*>$/, ` href="${escaped}"/>`);
}

function isCanonicalLink(tag: string): boolean {
  const rel = attributes(tag).get('rel');
  return rel?.toLowerCase().split(/[\s,]+/).includes('canonical') ?? false;
}

/** Add or normalize one self-canonical link without disturbing other head markup. */
export function ensureSelfCanonical(html: string, canonicalUrl: string): string {
  const source = withoutNonMetadataMarkup(html);
  let firstCanonicalStart = -1;
  const canonicalRanges: Array<[number, number]> = [];
  for (const match of source.matchAll(LINK_TAG)) {
    if (!isCanonicalLink(match[0]) || match.index === undefined) continue;
    const start = match.index;
    const end = start + match[0].length;
    canonicalRanges.push([start, end]);
    if (firstCanonicalStart === -1) firstCanonicalStart = start;
  }
  if (firstCanonicalStart >= 0) {
    let result = html;
    for (let index = canonicalRanges.length - 1; index >= 0; index -= 1) {
      const [start, end] = canonicalRanges[index];
      result = index === 0
        ? result.slice(0, start) + replaceHref(result.slice(start, end), canonicalUrl) + result.slice(end)
        : result.slice(0, start) + result.slice(end);
    }
    return result;
  }

  const link = canonicalLink(canonicalUrl);
  const headEnd = /<\/head\s*>/i.exec(html);
  if (headEnd?.index !== undefined) {
    return html.slice(0, headEnd.index) + link + html.slice(headEnd.index);
  }
  const htmlOpen = /<html\b[^>]*>/i.exec(html);
  if (htmlOpen?.index !== undefined) {
    const end = htmlOpen.index + htmlOpen[0].length;
    return html.slice(0, end) + `<head>${link}</head>` + html.slice(end);
  }
  return `<head>${link}</head>${html}`;
}


export function hasMetaRefreshRedirect(html: string): boolean {
  for (const match of withoutNonMetadataMarkup(html).matchAll(META_TAG)) {
    const attrs=attributes(match[0]);
    if (attrs.get('http-equiv')?.trim().toLowerCase()==='refresh' && /^\s*\d+(?:\.\d+)?\s*;\s*url\s*=/i.test(attrs.get('content')??'')) return true;
  }
  return false;
}