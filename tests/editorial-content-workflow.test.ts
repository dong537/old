import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

test('direct editorial file submissions are validated without issue workflows', async () => {
  const workflow = await readFile('.github/workflows/validate-editorial-content.yml', 'utf8');
  const deployWorkflow = await readFile('.github/workflows/deploy-preview.yml', 'utf8');
  const publishingGuide = await readFile('docs/editorial-github-publishing.md', 'utf8');

  assert.match(workflow, /pull_request:/);
  assert.match(workflow, /content\/editorial-articles\/\*\*/);
  assert.match(workflow, /npm run editorial:check/);
  assert.doesNotMatch(workflow, /issues:/);
  assert.match(deployWorkflow, /push:\s+branches:\s+- main/);
  assert.match(deployWorkflow, /Fetch the artifact on the server and switch the release/);
  assert.match(publishingGuide, /不要通过 Issue 投稿/);
  assert.match(publishingGuide, /institutionId/);
  assert.match(publishingGuide, /deploy-preview\.yml/);
});
