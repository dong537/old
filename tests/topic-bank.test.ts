import assert from 'node:assert/strict';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { scanPublicOutput } from '../scripts/check-public-output';
import {
  isTopicBankShard,
  queryTopicBank,
  topicBankCategory,
  topicBankDataPath,
  type TopicBankManifest,
  type TopicBankRecord,
} from '../lib/topic-bank';

const records: TopicBankRecord[] = [
  {
    title: '第一次给父母找养老院，先核对哪几项资料？', question: '我该先看什么？',
    topic: '养老机构选择', province: '广东省',
  },
  {
    title: '养老院月费怎么比较？', question: '两家养老院费用怎么比较？',
    topic: '价格与合同', city: '广州市',
  },
];

test('topic bank searches title, question, topic and region', () => {
  const result = queryTopicBank(records, { q: '广东 省' });
  assert.equal(result.total, 1);
  assert.equal(result.items[0].title, '第一次给父母找养老院，先核对哪几项资料？');
  assert.equal(queryTopicBank(records, { q: '费用' }).items[0].title, '养老院月费怎么比较？');
  assert.equal(queryTopicBank(records, { q: '不存在' }).total, 0);
});

test('topic bank clamps invalid pages and rejects an invalid page size', () => {
  const result = queryTopicBank(records, { page: 99 }, 1);
  assert.equal(result.page, 2);
  assert.equal(result.pageCount, 2);
  assert.throws(() => queryTopicBank(records, {}, 0), RangeError);
});

test('topic bank shard validation requires its versioned public shape', () => {
  assert.equal(isTopicBankShard({
    schemaVersion: 'topic-bank.v1', category: 'general-knowledge', categoryLabel: '全国通用科普',
    recordCount: 0, records: [],
  }), true);
  assert.equal(isTopicBankShard({
    schemaVersion: 'topic-bank.v1', category: 'general-knowledge', categoryLabel: '全国通用科普',
    recordCount: 1, records: [{ title: '有效选题', status: '内部状态' }],
  }), false);
  assert.equal(isTopicBankShard({ schemaVersion: 1, category: 'general-knowledge', recordCount: 0, records: [] }), false);
});

test('topic bank uses manifest file paths and defaults unknown categories to the first category', () => {
  const manifest: TopicBankManifest = {
    schemaVersion: 'topic-bank-manifest.v1', snapshotId: 'topic-bank-public-test', datasetId: 'topic-bank', title: '选题库', description: '',
    source: { label: '选题工作簿', categoryCount: 2 }, totalCount: 2,
    categories: [
      { key: 'general-knowledge', label: '全国通用科普', count: 1, file: 'general-knowledge.v1.json' },
      { key: 'policy-news', label: '政策资讯', count: 1, file: 'policy-news.v1.json' },
    ],
  };
  assert.equal(topicBankDataPath(manifest.categories[1]), '/data/topic-bank/policy-news.v1.json');
  assert.equal(topicBankCategory(manifest, 'unknown'), manifest.categories[0]);
});

test('public output validates the topic-bank projection and rejects internal workbook fields', async () => {
  const root = await mkdtemp(path.join(tmpdir(), 'topic-bank-output-'));
  const directory = path.join(root, 'data', 'topic-bank');
  const categories = [
    ['general-knowledge', '全国通用科普'],
    ['province-policy', '省级政策与指南'],
    ['city-articles', '城市级文章'],
    ['district-queries', '区县级查询'],
    ['institution-services', '机构与服务介绍'],
    ['policy-news', '政策资讯'],
  ] as const;

  try {
    await mkdir(directory, { recursive: true });
    const manifest = {
      schemaVersion: 'topic-bank-manifest.v1',
      snapshotId: 'topic-bank-public-test',
      datasetId: 'national-eldercare-article-topic-bank',
      title: '全国文章选题库',
      description: '规划数据',
      source: { label: '选题工作簿', categoryCount: categories.length },
      totalCount: categories.length,
      categories: categories.map(([key, label], index) => ({
        key, label, count: 1, file: `${key}.v1.json`,
      })),
    };
    await writeFile(path.join(directory, 'manifest.v1.json'), JSON.stringify({ ...manifest, source: { ...manifest.source, filename: 'private.xlsx' } }));
    await assert.rejects(scanPublicOutput(root), /选题库manifest字段不在白名单/);
    await writeFile(path.join(directory, 'manifest.v1.json'), JSON.stringify({ ...manifest, snapshotId: '' }));
    await assert.rejects(scanPublicOutput(root), /选题库manifest结构错误/);
    await writeFile(path.join(directory, 'manifest.v1.json'), JSON.stringify(manifest));
    for (const [index, [key, label]] of categories.entries()) {
      await writeFile(path.join(directory, `${key}.v1.json`), JSON.stringify({
        schemaVersion: 'topic-bank.v1', category: key, categoryLabel: label, recordCount: 1,
        records: [{ title: `有效选题 ${index + 1}`, topic: '主题' }],
      }));
    }

    assert.equal((await scanPublicOutput(root)).filesScanned, categories.length + 1);
    await writeFile(path.join(directory, `${categories[0][0]}.v1.json`), JSON.stringify({
      schemaVersion: 'topic-bank.v1', category: categories[0][0], categoryLabel: categories[0][1], recordCount: 1,
      records: [{ title: '选题', status: '内部状态' }],
    }));
    await assert.rejects(scanPublicOutput(root), /选题库记录含无效或非公开字段/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
