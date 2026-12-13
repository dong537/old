# Seed Upload Context Regression

Date: 2026-12-13

## Finding

The importer reused one mutable context object for all Payload `create` calls. The Payload cloud-storage `afterChange` hook uploads a file, then performs a nested `req.payload.update` to persist storage metadata. That nested Local API call runs `createLocalReq`, which shallow-copies a non-empty request context. The hook sets `skipCloudStorage` on the nested request context and deletes it there in `finally`. The original context object supplied by the importer still retains `skipCloudStorage: true`.

The next `references.create` reuses that original object. The cloud-storage `afterChange` hook sees the stale flag and returns before calling the S3 adapter. Payload still saves the reference record, so three database records can coexist with only the first object in S3.

Source evidence from installed Payload 3.96.0:

- `node_modules/@payloadcms/plugin-cloud-storage/dist/hooks/afterChange.js` sets `req.context.skipCloudStorage = true` before the nested metadata update, then deletes it from the current request context in `finally`.
- `node_modules/payload/dist/utilities/createLocalReq.js` shallow-copies an existing non-empty request context when creating the nested request.
- The same cloud-storage hook skips the upload when `req.context.skipCloudStorage` is already true.

## Change

`cms/scripts/seed-initial-content.ts` now creates a fresh `{ initialContentSeed: true }` context for every Payload `create`. `importInitialContent` contains the import flow separately from environment guards and client cleanup, allowing the behavior to be tested without starting a database or object-storage service.

The focused regression test installs the actual cloud-storage plugin hooks and exercises the actual Payload `createLocalReq` context behavior. Its upload adapter captures bytes in memory. With the shared context, the test failed with one stored file instead of three. With per-create contexts, all three distinct PDF buffers reach the upload adapter.

## Verification

- `npx tsx --test tests/initial-content.test.ts` passed, 5/5 tests.
- `npm run typecheck` passed.
- No database or object-storage service was accessed by this test.
- The root agent will re-run apply against the local test database and storage to verify the full integration path.
