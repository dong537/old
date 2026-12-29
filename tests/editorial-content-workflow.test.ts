import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

test('main-branch article uploads are routed and trigger deployment without editorial validation', async () => {
  const routeWorkflow = await readFile('.github/workflows/route-editorial-content.yml', 'utf8');
  const deployWorkflow = await readFile('.github/workflows/deploy-preview.yml', 'utf8');
  const publishingGuide = await readFile('docs/editorial-github-publishing.md', 'utf8');
  const inboxGuide = await readFile('content/editorial-inbox/README.md', 'utf8');
  const packageJson = await readFile('package.json', 'utf8');

  assert.match(routeWorkflow, /branches:\s+- main/);
  assert.match(routeWorkflow, /content\/editorial-inbox/);
  assert.match(routeWorkflow, /contents: write/);
  assert.match(routeWorkflow, /actions: write/);
  assert.match(routeWorkflow, /workflows\/deploy-preview\.yml\/dispatches/);
  assert.match(deployWorkflow, /paths:[\s\S]*!content\/editorial-inbox/);
  assert.doesNotMatch(packageJson, /editorial:check/);
  assert.match(publishingGuide, /`main` 分支/);
  assert.match(publishingGuide, /不需要开 Pull Request/);
  assert.match(inboxGuide, /无需填写固定 JSON 字段/);
  assert.match(inboxGuide, /merchant/);
  assert.match(inboxGuide, /science/);
  assert.match(inboxGuide, /consultation/);
});
