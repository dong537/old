export interface ProvinceHistoryAssociation {
  referenceId: string;
  status: 'verified' | 'address-unavailable' | 'address-different';
  creditCodeMatch: 'match';
  addressMatch: 'match' | 'reference-missing' | 'official-missing' | 'different';
}

export interface ProvinceOfficialHistoryRecord {
  recordId: string;
  name: string;
  city: string;
  sourceUrl: string;
  sourceTitle: string;
  sourcePublishedAt: string | null;
  sourceAsOf: string | null;
  sourceSha256: string;
  sourceHashRole: 'original-document' | 'frozen-projection';
  sourceRow: string;
  address: string | null;
  district: string | null;
  institutionNature: string | null;
  starLevel: string | null;
  statusAsPublished: string | null;
  medicalCareIntegration: string | null;
  designatedMedicalInsurance: string | null;
  creditCode: string | null;
  filingNumber: string | null;
  totalBeds: number | null;
  nursingBeds: number | null;
  residentCount: number | null;
  vacantBeds: number | null;
  buildingAreaSquareMeters: number | null;
  associations: ProvinceHistoryAssociation[];
}

export interface ProvinceOfficialHistoryCatalog {
  schemaVersion: 1;
  snapshotId: string;
  sourceSnapshotId: string;
  referenceSnapshotId: string;
  records: ProvinceOfficialHistoryRecord[];
}
