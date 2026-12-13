# SEO and Frontend Optimizations

## Goal

Apply the verified SEO and frontend audit findings to the public eldercare site while preserving its routes, data meaning, and existing red/teal visual identity.

## Scope

- Use the existing public site name, `养老信源`, consistently in the logo, footer, and Organization JSON-LD.
- Move the shared institution detail directory below the summary and make it sticky across Guangzhou, Guangdong, reference, and national official detail pages.
- Offset detail anchors for both the sticky site navigation and detail directory.
- Add a useful page-specific meta description to the Guangzhou institution directory.
- Replace the large PNG background references with a generated WebP asset and preload it on the three routes that use it above the fold.
- Announce the selected province through a persistent polite live region when the homepage province control changes.
- Expose the homepage province selector as a named group for assistive technology.
- Mark the query-loaded nationwide reference detail shell `noindex, follow` because its selected record is absent from initial static HTML.
- Set the sticky detail directory to 60px and include its height in anchor clearance.

## Verification

- Update regression tests for directory order, sticky behavior, anchor offset, branding, metadata, and province announcements.
- Run the focused tests, TypeScript checks, and production build using an isolated export directory.
- Verify the homepage and representative institution detail routes in the running browser at desktop and mobile widths, including anchor visibility and province selection.

## Follow-up Finding

The nationwide reference detail route uses query parameters and client-side loading for a 41,955-record dataset. Its initial static HTML does not identify the selected record, so the route uses `noindex, follow`. Generating one static page per record would materially change export size and routing. Keep that as a separate information-architecture decision pending an export and crawl budget review.

## Constraints

- Keep existing data and route contracts intact.
- Preserve the original PNG source asset and existing palette.
- Do not commit or push as part of this task.
