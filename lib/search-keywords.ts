/** Fold keyboard width and casing without joining separate source fields. */
export function compactSearchText(value: string | null | undefined): string {
  return (value ?? '').normalize('NFKC').replace(/\s+/gu, '').toLowerCase();
}

export function searchTerms(query: string): string[] {
  return [...new Set(query.normalize('NFKC').trim().split(/\s+/u).map(compactSearchText).filter(Boolean))];
}

export function matchesSearchFields(
  terms: readonly string[],
  fields: readonly (string | null | undefined)[],
): boolean {
  if (!terms.length) return true;
  const normalized = fields.map(compactSearchText);
  return terms.every(term => normalized.some(field => field.includes(term)));
}
