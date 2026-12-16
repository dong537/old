export interface CommunityFacilityCity {
  slug: string;
  name: string | null;
  label: string;
  count: number;
  url: string;
}

export interface CommunityFacilityProvince {
  slug: string;
  name: string;
  count: number;
  cities: CommunityFacilityCity[];
}

export interface CommunityFacilityManifest {
  schemaVersion: string;
  datasetId: string;
  snapshotId: string;
  recordCount: number;
  source: {
    id: string;
    publisher: string;
    title: string;
    url: string;
    asOf: string;
    license: string;
  };
  provinces: CommunityFacilityProvince[];
}

export interface CommunityFacilityRecord {
  id: string;
  name: string;
  province: string;
  city: string | null;
  district: string | null;
  address: string | null;
  addressStatus?: string | null;
  facilityClass: string;
  source: {
    publisher: string;
    title: string;
    url: string;
    asOf: string;
    license: string;
  };
}

export interface CommunityFacilityCityIndex {
  schemaVersion: string;
  province: string;
  city: string | null;
  recordCount: number;
  records: CommunityFacilityRecord[];
}
