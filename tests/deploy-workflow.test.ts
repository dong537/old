import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';

test('preview deployment runs for main pushes and opted-in manual dispatches', async () => {
  const workflow = await readFile('.github/workflows/deploy-preview.yml', 'utf8');

  assert.match(workflow, /push:\s+branches:\s+- main/);
  assert.match(workflow, /if: github\.event_name == 'push' \|\| inputs\.deploy == true/);
  assert.match(workflow, /if \[\[ "\$GITHUB_REF" != refs\/heads\/main \]\]/);
  assert.match(workflow, /artifact-ids: \$\{\{ needs\.build\.outputs\.artifact_id \}\}/);
  assert.match(workflow, /merge-multiple: true/);
});
