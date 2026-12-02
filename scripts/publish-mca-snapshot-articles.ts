import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { listPublishedArticlePaths, type InstitutionArticle } from '../lib/institution-articles';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import type { McaCatalogCsvDetail } from '../lib/mca-catalog-types';
import { planSnapshotPublication } from './prepare-mca-snapshot-articles';

const root = process.cwd();
const articleRoot = path.join(root, 'content', 'institution-articles');
const previewPath = path.join(root, 'output', 'mca-snapshot-article-candidates-2026-11-24.json');
const backupRoot = path.join(root, 'output', 'article-backups', 'mca-csv-originals-2026-11-24');
const publishedAt = '2026-11-24';
const byline = '本站资料整理';
const filenamePattern = /^mca-csv-[A-Za-z0-9_-]+\.json$/;

function digest(bytes: Buffer): string {
  return createHash('sha256').update(bytes).digest('hex');
}

function run(): void {
  if (!existsSync(previewPath)) throw new Error('候选文件缺失，拒绝发布。');
  const manifest = mcaCatalogLoader.getManifest();
  const drafts: InstitutionArticle[] = [];
  const details = new Map<string, McaCatalogCsvDetail>();
  const filenames = new Map<string, string>();
  const originals = new Map<string, Buffer>();
  const otherFiles: string[] = [];
  for (const entry of readdirSync(articleRoot, { withFileTypes: true })) {
    if (!entry.name.endsWith('.json')) continue;
    if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('文章目录含非普通 JSON 文件：' + entry.name);
    if (!filenamePattern.test(entry.name)) { otherFiles.push(entry.name); continue; }
    const bytes = readFileSync(path.join(articleRoot, entry.name));
    const draft = JSON.parse(bytes.toString('utf8')) as InstitutionArticle;
    const detail = mcaCatalogLoader.getCsvDetail(draft.institutionId);
    if (!detail || filenames.has(draft.institutionId)) throw new Error('草稿缺少详情或机构 ID 重复：' + entry.name);
    drafts.push(draft);
    details.set(draft.institutionId, detail);
    filenames.set(draft.institutionId, entry.name);
    originals.set(entry.name, bytes);
  }
  if (drafts.length !== 3496 || otherFiles.length !== 1 ||
      drafts.length + otherFiles.length !== manifest.csvRowCount) {
    throw new Error('草稿、已有文章与锁定 CSV 的数量不一致。');
  }
  const plan = planSnapshotPublication(drafts, details, { byline, publishedAt, exportDate: manifest.csvExportDate });
  const preview = JSON.parse(readFileSync(previewPath, 'utf8')) as InstitutionArticle[];
  const planned = new Map(plan.candidates.map(candidate => [candidate.institutionId, candidate]));
  if (!Array.isArray(preview) || preview.length !== drafts.length || planned.size !== drafts.length ||
      preview.some(candidate => !planned.has(candidate.institutionId) ||
        JSON.stringify(candidate) !== JSON.stringify(planned.get(candidate.institutionId)))) {
    throw new Error('候选预览与当前源数据或草稿不一致，拒绝覆盖。');
  }

  const stage = mkdtempSync(path.join(os.tmpdir(), 'mca-snapshot-articles-'));
  try {
    for (const name of otherFiles) copyFileSync(path.join(articleRoot, name), path.join(stage, name));
    for (const candidate of preview) {
      const name = filenames.get(candidate.institutionId)!;
      writeFileSync(path.join(stage, name), JSON.stringify(candidate, null, 2) + '\n', 'utf8');
    }
    const paths = listPublishedArticlePaths(stage);
    if (paths.length !== manifest.csvRowCount ||
        new Set(paths.map(item => item.id + '/' + item.slug)).size !== paths.length) {
      throw new Error('发布候选的文章仓储校验或路由总数不通过。');
    }
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }

  const backupManifest: { filename: string; sha256: string }[] = [];
  if (!existsSync(backupRoot)) {
    mkdirSync(backupRoot);
    for (const [name, bytes] of originals) {
      const dest = path.join(backupRoot, name);
      copyFileSync(path.join(articleRoot, name), dest);
      if (!lstatSync(dest).isFile() || digest(readFileSync(dest)) !== digest(bytes)) {
        throw new Error('原稿备份校验失败：' + name);
      }
      backupManifest.push({ filename: name, sha256: digest(bytes) });
    }
    writeFileSync(path.join(backupRoot, 'manifest.json'), JSON.stringify(backupManifest, null, 2) + '\n');
  } else {
    const previous = JSON.parse(readFileSync(path.join(backupRoot, 'manifest.json'), 'utf8')) as
      { filename: string; sha256: string }[];
    if (!Array.isArray(previous) || previous.length !== originals.size ||
        previous.some(item => !originals.has(item.filename) ||
          digest(originals.get(item.filename)!) !== item.sha256 ||
          digest(readFileSync(path.join(backupRoot, item.filename))) !== item.sha256)) {
      throw new Error('已有备份与原稿不符，拒绝重试。');
    }
    backupManifest.push(...previous);
  }

  try {
    for (const candidate of preview) {
      const name = filenames.get(candidate.institutionId)!;
      const target = path.join(articleRoot, name);
      writeFileSync(target, JSON.stringify(candidate, null, 2) + '\n', 'utf8');
    }
    const paths = listPublishedArticlePaths();
    if (paths.length !== manifest.csvRowCount) throw new Error('发布后公开路由总数不一致。');
  } catch (error) {
    for (const [name] of originals) copyFileSync(path.join(backupRoot, name), path.join(articleRoot, name));
    throw error;
  }
  console.log(JSON.stringify({ published: preview.length, totalPublished: manifest.csvRowCount,
    backup: backupRoot, sparse: plan.sparseCount, stale: plan.staleCount }));
}

run();
