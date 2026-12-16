import type { CommunityFacilityRecord } from './community-facility-types';

function normalize(value: string): string {
  return value.trim().replace(/\s+/gu, '').toLocaleLowerCase('zh-CN');
}

export function filterCommunityFacilities(
  records: CommunityFacilityRecord[],
  query: string,
): CommunityFacilityRecord[] {
  const normalizedQuery = normalize(query);
  if (!normalizedQuery) return records;

  return records.filter(record => normalize(
    [record.name, record.address, record.district].filter(Boolean).join(''),
  ).includes(normalizedQuery));
}

export function pageCommunityFacilities<T>(records: T[], page: number, pageSize: number): T[] {
  if (!Number.isSafeInteger(page) || page < 1) throw new RangeError('page must be a positive integer');
  if (!Number.isSafeInteger(pageSize) || pageSize < 1) throw new RangeError('pageSize must be a positive integer');
  return records.slice((page - 1) * pageSize, page * pageSize);
}
