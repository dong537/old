import assert from 'node:assert/strict';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { scanPublicOutput } from '../scripts/check-public-output';

test('public scan rejects arbitrary files in the enterprise article namespace', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'enterprise-output-'));
  try {
    const articles = path.join(root, 'data', 'enterprise-articles');
    await mkdir(articles, { recursive: true });
    await writeFile(path.join(articles, 'unreviewed.json'), '{}');
    await assert.rejects(scanPublicOutput(root), /登记主体文章含未经批准的路径/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('public scan cannot publish article data without its complete source projection', async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), 'enterprise-output-'));
  try {
    const articles = path.join(root, 'data', 'enterprise-articles');
    await mkdir(articles, { recursive: true });
    await writeFile(path.join(articles, 'manifest.v1.json'), '{}');
    await assert.rejects(scanPublicOutput(root));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
