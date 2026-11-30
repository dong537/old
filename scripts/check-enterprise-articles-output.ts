import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { enterpriseArticleCityFiles, ENTERPRISE_ARTICLE_SOURCE_LOCK, listEnterpriseArticleFiles,
  planEnterpriseArticles, type EnterpriseArticleSourceLock } from './generate-enterprise-articles';

/** Rebuilds every article from the same exported root, rather than trusting a local public directory. */
export async function checkEnterpriseArticlesOutput(
  root: string,
  lock: Readonly<EnterpriseArticleSourceLock> = ENTERPRISE_ARTICLE_SOURCE_LOCK,
): Promise<{ total: number; filesChecked: number; contentSha256: string; snapshotId: string }> {
  const manifest = await planEnterpriseArticles(root, lock);
  const articleRoot = path.join(root, 'data', 'enterprise-articles');
  const expected = new Set<string>();
  async function compare(relative: string, content: string): Promise<void> {
    expected.add(relative);
    let actual: string;
    try { actual = await readFile(path.join(articleRoot, relative), 'utf8'); }
    catch (error) { throw new Error(`企业文章输出缺失或无法读取：${relative}`, { cause: error }); }
    if (actual !== content) throw new Error(`企业文章输出与安全来源重建结果不一致：${relative}`);
  }
  await compare('manifest.v1.json', JSON.stringify(manifest) + '\n');
  const second = await planEnterpriseArticles(root, lock, async batch => {
    for (const [relative, content] of enterpriseArticleCityFiles(batch, manifest.snapshotId)) await compare(relative, content);
  });
  if (JSON.stringify(second) !== JSON.stringify(manifest)) throw new Error('核验过程中源数据发生变更。');
  const actualFiles = await listEnterpriseArticleFiles(articleRoot);
  if (actualFiles.length !== expected.size || actualFiles.some(filename => !expected.has(filename))) throw new Error('企业文章输出包含未批准或多余文件。');
  return { total: manifest.total, filesChecked: expected.size, contentSha256: manifest.contentSha256, snapshotId: manifest.snapshotId };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  checkEnterpriseArticlesOutput(path.resolve(process.argv[2] ?? 'public')).then(result => console.log(JSON.stringify(result)))
    .catch(error => { console.error(error); process.exitCode = 1; });
}
