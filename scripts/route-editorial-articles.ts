import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, renameSync } from 'node:fs';
import path from 'node:path';
import { editorialArticleDirectoryByKind, inferEditorialArticleKind, type EditorialContentKind } from '../lib/editorial-content';

type PlannedMove = { source: string; destination: string; kind: EditorialContentKind };

function parseKind(raw: string): { value: unknown; body: string } {
  try {
    const value = JSON.parse(raw) as unknown;
    return { value, body: typeof value === 'string' ? value : raw };
  } catch {
    return { value: null, body: raw };
  }
}

function routeSlug(filename: string): string {
  const base = path.basename(filename, path.extname(filename));
  const slug = base.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 100).replace(/-+$/g, '');
  return slug || 'article-' + createHash('sha256').update(path.resolve(filename)).digest('hex').slice(0, 12);
}

export function collectEditorialInboxFiles(root: string): string[] {
  if (!existsSync(root)) return [];
  const stat = lstatSync(root);
  if (!stat.isDirectory() || stat.isSymbolicLink()) throw new Error('投稿入口不是普通目录：' + root);
  const files: string[] = [];
  for (const entry of readdirSync(root, { withFileTypes: true }).sort((left, right) => left.name.localeCompare(right.name))) {
    const filename = path.join(root, entry.name);
    if (entry.isSymbolicLink()) continue;
    if (entry.isDirectory()) {
      files.push(...collectEditorialInboxFiles(filename));
    } else if (entry.isFile() && entry.name.toLowerCase() !== 'readme.md' && /\.(?:json|md|markdown|txt)$/iu.test(entry.name)) {
      files.push(filename);
    }
  }
  return files;
}

function planMoves(files: readonly string[], articleRoot: string): PlannedMove[] {
  const planned: PlannedMove[] = [];
  const destinations = new Set<string>();
  for (const source of files) {
    const raw = readFileSync(source, 'utf8');
    const parsed = parseKind(raw);
    const kind = inferEditorialArticleKind(parsed.value, parsed.body);
    const directory = editorialArticleDirectoryByKind[kind];
    const extension = path.extname(source).toLowerCase();
    const baseDestination = path.join(articleRoot, directory, routeSlug(source));
    let destination = baseDestination + extension;
    if (destinations.has(destination) || existsSync(destination)) {
      const contentHash = createHash('sha256').update(raw).digest('hex').slice(0, 10);
      let suffix = contentHash;
      let attempt = 2;
      while (destinations.has(baseDestination + '-' + suffix + extension) || existsSync(baseDestination + '-' + suffix + extension)) {
        suffix = contentHash + '-' + attempt;
        attempt += 1;
      }
      destination = baseDestination + '-' + suffix + extension;
    }
    destinations.add(destination);
    planned.push({ source, destination, kind });
  }
  return planned;
}

export function routeEditorialArticles(options: { inboxRoot: string; articleRoot: string; write: boolean }): PlannedMove[] {
  const planned = planMoves(collectEditorialInboxFiles(options.inboxRoot), options.articleRoot);
  if (!options.write) return planned;
  for (const move of planned) {
    mkdirSync(path.dirname(move.destination), { recursive: true });
    renameSync(move.source, move.destination);
  }
  return planned;
}

function main(): void {
  const args = new Set(process.argv.slice(2));
  if (![...args].every(arg => arg === '--write' || arg === '--check')) {
    throw new Error('用法：tsx scripts/route-editorial-articles.ts [--check|--write]');
  }
  const write = args.has('--write');
  const planned = routeEditorialArticles({
    inboxRoot: path.join(process.cwd(), 'content', 'editorial-inbox'),
    articleRoot: path.join(process.cwd(), 'content', 'editorial-articles'),
    write,
  });
  for (const move of planned) {
    console.log(`${move.kind} -> ${path.relative(process.cwd(), move.destination)}`);
  }
  console.log(write ? `已按内容分类归档：${planned.length} 篇。` : `待归档文章：${planned.length} 篇。`);
}

if (path.basename(process.argv[1] ?? '') === 'route-editorial-articles.ts') main();
