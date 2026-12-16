export type TopicBankCategoryKey =
  | 'general-knowledge'
  | 'province-policy'
  | 'city-articles'
  | 'district-queries'
  | 'institution-services'
  | 'policy-news';

export interface TopicBankRecord {
  title: string;
  question?: string;
  topic?: string;
  province?: string;
  city?: string;
  district?: string;
}

export interface TopicBankShard {
  schemaVersion: 'topic-bank.v1';
  category: TopicBankCategoryKey;
  categoryLabel: string;
  recordCount: number;
  records: TopicBankRecord[];
}

export interface TopicBankCategory {
  key: TopicBankCategoryKey;
  label: string;
  count: number;
  file: string;
}

export interface TopicBankManifest {
  schemaVersion: 'topic-bank-manifest.v1';
  snapshotId: string;
  datasetId: string;
  title: string;
  description: string;
  source: {
    label: string;
    categoryCount: number;
  };
  totalCount: number;
  categories: TopicBankCategory[];
}
