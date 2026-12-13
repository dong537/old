# Institution Knowledge And Draft Seeds

**Goal:** Add a private, source-traceable institution knowledge collection and seed three PDF-derived article drafts into the existing Payload CMS without publishing them.

**Architecture:** PostgreSQL through Payload remains the authority for draft articles and institution facts. Original PDFs remain in the private S3-compatible `references` collection. A checked-in seed manifest contains editorial content and stable import keys, while an explicit CLI validates local PDF inputs, previews changes by default, and creates only missing drafts and facts when `--apply` targets the local test database.

**Tech Stack:** Payload 3.96.0, Next.js 16.4.5, PostgreSQL 16, private S3-compatible storage, TypeScript, node:test.

## Data And Module Boundaries

- `news.contentKind` distinguishes `knowledge`, `news`, and `product`. Existing `category` remains a topic such as policy or care.
- `institution-knowledge` stores one claim per record with institution name, optional stable MCA ID, field key/value, source name/URL/date semantics/locator, verification status, internal review note, and private reference attachments.
- News and institution knowledge remain staff-only in Payload. Public reads continue to select only `_status=published` news through the existing projection whitelist. Institution knowledge has no anonymous read path.
- Stable MCA institution IDs are optional and validate as 32 lowercase hexadecimal characters. The Beijing star-list row ID is recorded only in a review note as supporting identity evidence. It is not used as a foreign key because the current MCA directory has no燕园 detail record.
- `scripts/seed-initial-content.ts` is the only initial data writer. Without `--apply`, it validates inputs and reports a summary. `--apply` is limited to a loopback database whose database name contains `test` and loopback object storage. Existing seed keys are verified and skipped, never overwritten.
- Reference PDFs are matched by stable seed key and SHA-256. If a previously imported key has a different hash, import fails before changing that reference.

## Seed Content

- Care explainer: `knowledge` kind and `care` topic. Preserve the distinction between official regulation and editorial comparison advice.
- Policy price article: `news` kind and `policy` topic. Keep the stated 2026-10-16 issue date and policy claims as unverified draft material until checked against the official source.
- Tai Kang Yan Yuan article: `product` kind and `service` topic. State that the draft uses brand materials and is not an on-site evaluation. Do not attach the source-specific Beijing star-list row ID as an MCA ID.
- The care PDF footer shows `2026.12.10` without identifying it as a review date, so its source date remains unknown. The policy and product PDFs explicitly label `2026-12-10` as a materials review date, which supports the observed dates on those drafts and the Yan Yuan facts.
- Create institution knowledge facts from only the Yan Yuan draft claims. Each fact points to its private source PDF and has `needs_review` status. The current fact records retain the institution name and leave stable MCA ID empty.
- The PDF input paths are CLI arguments, never persisted in the seed manifest or application configuration.

## Data Flow And Failure Behavior

```text
checked-in seed manifest + three user-selected PDFs
  -> validate fields, file size, PDF signature, and SHA-256
  -> dry-run summary by default
  -> on explicit local-test apply, upload missing private references
  -> create missing draft articles and needs-review facts
  -> existing public CMS projection remains published-only
```

- Before any apply write, validate all three PDFs and all seed entries. A missing, invalid, or oversized PDF stops the run before storage or database changes.
- Upload or create failures remain visible. A rerun reuses matching seed keys and resumes without replacing editor changes.
- No deployment database, production object storage, or public publication is part of this change.
- The CMS migration is applied only to an isolated loopback verification database named `eldercare_cms_seed_verified_test_20261213`; the existing `eldercare_cms_test` database was not modified.
- The verification object store is local S3rver. Its ACL and signature behavior do not prove production bucket privacy.
- Production migration is generated and reviewed but is not applied to production.

## Files And Verification

- Modify `cms/src/collections/News.ts`, `cms/src/features/news/projection.ts`, `cms/src/features/news/validation.ts`, `cms/src/collections/References.ts`, and `cms/src/payload.config.ts` for content kind, private notes, seed identity, and collection registration.
- Add `cms/src/collections/InstitutionKnowledge.ts` and focused validation tests for source and verification invariants.
- Add `cms/src/features/news/initial-content.ts` and `cms/scripts/seed-initial-content.ts` for static draft content and the idempotent importer.
- Generate `cms/src/payload-types.ts`, migration SQL and snapshot through the installed Payload tooling. Review every generated schema change.
- Add unit coverage for seed uniqueness, private projection boundaries, knowledge validation, dry-run defaults, and test-database apply guards.
- Run `npm run typecheck`, `npm test`, and `npm run build` from `cms/`. Run integration tests only with the explicitly configured local test PostgreSQL and S3rver.
- Run importer dry-run against all three supplied PDFs. Apply only to `eldercare_cms_seed_verified_test_20261213`, then verify the three news records are drafts, six knowledge facts are `needs_review`, all three original objects can be read back with matching SHA-256, and a second run skips existing records.
- Use the isolated CMS browser session to verify the article list and product draft relations, the knowledge list, and an authenticated preview. Verify anonymous news and knowledge APIs deny access, draft detail and preview return 404, and drafts are absent from the public directory and sitemap.

## Known Verification Limits

- The policy release date, title, issuers, price classifications, and disclosure requirements in the supplied PDF are not independently verified against the original government document.
- The Yan Yuan opening date, address, services, eligibility, and current fees are brand-material claims in the supplied PDF. They are not on-site findings.
- The current main institution directory has no Yan Yuan detail record. Article-to-detail integration remains pending a stable MCA record or an explicit cross-source entity mapping.
- Browser verification used a temporary owner in the isolated local database. The dev server is local only and uses that verification database, not the `.env.local` default database or production.
- One preview-page browser console error was a missing local `/favicon.ico` (404); article content and layout rendered. This was not changed as part of content seeding.
