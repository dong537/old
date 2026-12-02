import { copyFileSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { listPublishedArticlePaths, type InstitutionArticle } from '../lib/institution-articles';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import type { McaCatalogCsvDetail } from '../lib/mca-catalog-types';
import { planSnapshotPublication } from './prepare-mca-snapshot-articles';

const root = process.cwd();
const articleRoot = path.join(root, 'content', 'institution-articles');
const backupRoot = path.join(root, 'output', 'article-backups', 'mca-csv-originals-2026-11-24');
const previousPreview = path.join(root, 'output', 'mca-snapshot-article-candidates-2026-11-24.json');
const revisedPreview = path.join(root, 'output', 'mca-snapshot-article-candidates-2026-11-24-revised.json');
const pattern = /^mca-csv-[A-Za-z0-9_-]+\.json$/;

const drafts: InstitutionArticle[] = [];
const details = new Map<string, McaCatalogCsvDetail>();
const names = new Map<string, string>();
for (const entry of readdirSync(backupRoot, { withFileTypes: true })) {
  if (!pattern.test(entry.name)) continue;
  if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('原稿备份不是普通文件：' + entry.name);
  const draft = JSON.parse(readFileSync(path.join(backupRoot, entry.name), 'utf8')) as InstitutionArticle;
  const detail = mcaCatalogLoader.getCsvDetail(draft.institutionId);
  if (!detail || names.has(draft.institutionId)) throw new Error('原稿详情缺失或 ID 重复：' + entry.name);
  drafts.push(draft);
  details.set(draft.institutionId, detail);
  names.set(draft.institutionId, entry.name);
}
if (drafts.length !== 3496) throw new Error('原稿备份数量不正确。');
const manifest = mcaCatalogLoader.getManifest();
const plan = planSnapshotPublication(drafts, details, {
  byline: '本站资料整理', publishedAt: '2026-11-24', exportDate: manifest.csvExportDate,
});
const old = JSON.parse(readFileSync(previousPreview, 'utf8')) as InstitutionArticle[];
const oldById = new Map(old.map(article => [article.institutionId, article]));
if (old.length !== 3496 || oldById.size !== old.length || plan.candidates.length !== old.length) {
  throw new Error('旧预览或新稿数量不一致。');
}
const originalPublished = new Map<string, Buffer>();
let missingDescription = 0;
for (const candidate of plan.candidates) {
  const name = names.get(candidate.institutionId)!;
  const oldArticle = oldById.get(candidate.institutionId);
  const bytes = readFileSync(path.join(articleRoot, name));
  if (!oldArticle || JSON.stringify(JSON.parse(bytes.toString('utf8'))) !== JSON.stringify(oldArticle)) {
    throw new Error('已发布稿与锁定预览不一致，拒绝批量覆盖：' + name);
  }
  originalPublished.set(name, bytes);
  const description = [details.get(candidate.institutionId)!.fields.intro,
    details.get(candidate.institutionId)!.fields.service_detail,
    details.get(candidate.institutionId)!.fields.service_team].some(value => Boolean(value?.trim()));
  if (!description) {
    missingDescription++;
    if (!JSON.stringify(candidate).includes('本次快照未列示机构介绍或服务说明')) {
      throw new Error('缺失自述机构的新稿文案不正确：' + name);
    }
  }
}
if (missingDescription !== 674) throw new Error('缺少自述的机构数量漂移。');

const stage = mkdtempSync(path.join(os.tmpdir(), 'mca-snapshot-article-revision-'));
try {
  for (const entry of readdirSync(articleRoot, { withFileTypes: true })) {
    if (entry.name.endsWith('.json') && !pattern.test(entry.name)) {
      copyFileSync(path.join(articleRoot, entry.name), path.join(stage, entry.name));
    }
  }
  for (const candidate of plan.candidates) {
    writeFileSync(path.join(stage, names.get(candidate.institutionId)!),
      JSON.stringify(candidate, null, 2) + '\n', 'utf8');
  }
  if (listPublishedArticlePaths(stage).length !== manifest.csvRowCount) {
    throw new Error('修订稿路由与文章仓储校验失败。');
  }
} finally {
  rmSync(stage, { recursive: true, force: true });
}

try {
  for (const candidate of plan.candidates) {
    writeFileSync(path.join(articleRoot, names.get(candidate.institutionId)!),
      JSON.stringify(candidate, null, 2) + '\n', 'utf8');
  }
  if (listPublishedArticlePaths().length !== manifest.csvRowCount) {
    throw new Error('修订后文章仓储校验失败。');
  }
  writeFileSync(revisedPreview, JSON.stringify(plan.candidates, null, 2) + '\n', { encoding: 'utf8', flag: 'wx' });
} catch (error) {
  for (const [name, bytes] of originalPublished) writeFileSync(path.join(articleRoot, name), bytes);
  throw error;
}
console.log(JSON.stringify({ revised: plan.candidates.length, missingDescription, totalPublished: manifest.csvRowCount }));
