# Public Dataset Metadata And Indexing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the public MCA dataset self-describing and ensure sitemap and canonical signals agree with each page's indexability.

**Architecture:** Extend the existing versioned `mca-catalog` manifest and its importer, loader, and release validator with a small public metadata contract. Add JSON-LD at the dataset page and site layout. Generate self-canonical links and build sitemap entries from exported HTML only when the page does not declare `noindex`.

**Tech Stack:** Next.js 15 static export, TypeScript, Node test runner, JSON-LD, Schema.org vocabulary.

## Global Constraints

- Keep `public/data/mca-observed` and private collection inputs unchanged.
- Preserve the existing `mca-catalog` source lock, snapshot IDs, counts, and typed field projection.
- `images_json` remains private and is not included in the public manifest field dictionary.
- `updated_at` remains a collector-local timestamp without a timezone and is not presented as source publication time.
- Redistribution authorization is not established, so the manifest records `not-stated` and Dataset JSON-LD omits `license`.
- Sitemap URLs must correspond to real exported `index.html` pages without `noindex` metadata.
- Root deployment and `/eldercare` base-path deployment must produce correct URLs.

---

### Task 1: Define and validate public dataset metadata

**Files:**
- Modify: `lib/mca-catalog-types.ts`
- Modify: `scripts/import-mca-catalog.ts`
- Modify: `lib/mca-catalog-static.ts`
- Modify: `scripts/check-mca-catalog-output.ts`
- Modify: `tests/mca-catalog-output.test.ts`
- Modify: `public/data/mca-catalog/manifest.v1.json`

**Interfaces:**
- `McaCatalogManifest` exposes `metadata` with field definitions, coverage/measurement notes, distribution files, license status, and release history.
- The importer emits that metadata from constants tied to the existing locked source batch.
- The loader and release checker reject missing, extra, or inconsistent metadata.

- [x] Add a fixture assertion that a valid manifest requires the new metadata object and that `images_json` is absent from its public field definitions.
- [x] Confirm the fixture rejects missing metadata and keeps `images_json` out of the public field definitions.
- [x] Add the typed metadata contract and importer constants. Use the existing field labels and research contract to describe null/zero semantics, source dates, collector status, and the 2026-11-23, 2026-11-25, and 2026-11-30 release history.
- [x] Update loader and output validation to enforce exact keys, counts, distribution paths, and `licenseStatus: "not-stated"`.
- [x] Regenerate the checked-in manifest without changing index/detail data.
- [x] Run catalog tests and the public output check.

### Task 2: Add Dataset and Organization JSON-LD

**Files:**
- Modify: `app/quanguo/pingtai/page.tsx`
- Modify: `app/layout.tsx`
- Add or reuse: `lib/site-path.ts`

**Interfaces:**
- The dataset page emits one `Dataset` object using the manifest snapshot, counts, distributions, and stable page URL.
- The root layout emits one `Organization` object using the visible site name and stable home URL.

- [x] Add tests or source assertions for dataset name, temporal coverage, distribution URLs, and organization URL.
- [x] Render JSON-LD with `JSON.stringify` inside `script[type="application/ld+json"]` and use `sitePath` for base-path correctness.
- [x] Omit `license` from Dataset JSON-LD while manifest authorization remains `not-stated`.
- [x] Run the focused page/metadata tests and typecheck.

### Task 3: Align canonical and sitemap indexability

**Files:**
- Modify: `scripts/generate-sitemap.ts`
- Modify: `tests/sitemap.test.ts`
- Add: `lib/static-indexing.ts`

**Interfaces:**
- `static-indexing` derives a route URL from an exported HTML relative path, reads robots meta from the HTML, and returns a self-canonical URL for indexable routes.
- Sitemap generation excludes `404` and any HTML containing a `noindex` robots directive.

- [x] Add a failing sitemap fixture with one `noindex` page and assert it is absent while normal pages remain.
- [x] Add a failing canonical assertion for root and `/eldercare` base paths.
- [x] Implement strict HTML metadata parsing for `name="robots"` and `content` tokens, ignoring scripts and unrelated text.
- [x] Write self-canonical links into exported HTML during sitemap generation, preserving existing head content and base-path URL encoding.
- [x] Generate sitemap entries only after canonical/indexability checks.
- [x] Run sitemap tests for root and `/eldercare` paths, then validate an isolated `/eldercare` export.

### Task 4: Release verification

**Files:**
- No production file additions beyond Tasks 1–3.

- [x] Run focused tests, full TypeScript typecheck, and the existing public output validation.
- [x] Build in an isolated export directory so the user's existing `out/` and unrelated worktree changes are untouched.
- [x] Inspect the generated `/eldercare` output and the root/base-path sitemap fixtures for canonical tags, Dataset/Organization JSON-LD, and sitemap URL sets.
- [x] Confirm deployment status is local-only; production has not been updated.
