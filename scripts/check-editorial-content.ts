import { existsSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { listPublishedEditorialArticles } from '../lib/editorial-content';

const root = path.join(process.cwd(), 'content', 'editorial-articles');
const files = existsSync(root)
  ? readdirSync(root, { withFileTypes: true }).filter(entry =>
    entry.isFile() && entry.name.endsWith('.json') && !entry.isSymbolicLink())
  : [];
const published = listPublishedEditorialArticles();

console.log('Editorial content check passed:', files.length, 'JSON files,', published.length, 'published articles.');
