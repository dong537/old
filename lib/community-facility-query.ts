import type { CommunityFacilityRecord } from './community-facility-types';
import { matchesSearchFields, searchTerms } from './search-keywords';

export function filterCommunityFacilities(
  records: CommunityFacilityRecord[],
  query: string,
): CommunityFacilityRecord[] {
  const terms = searchTerms(query);
  if (!terms.length) return records;
  return records.filter(record => matchesSearchFields(terms, [
    record.name, record.addressStatus === 'suspect' ? null : record.address,
    record.province, record.city, record.district,
  ]));
}

export function pageCommunityFacilities<T>(records: T[], page: number, pageSize: number): T[] {
  if (!Number.isSafeInteger(page) || page < 1) throw new RangeError('page must be a positive integer');
  if (!Number.isSafeInteger(pageSize) || pageSize < 1) throw new RangeError('pageSize must be a positive integer');
  return records.slice((page - 1) * pageSize, page * pageSize);
}
