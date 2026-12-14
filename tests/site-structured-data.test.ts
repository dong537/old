import assert from 'node:assert/strict';
import test from 'node:test';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { mcaCatalogDatasetSchema, organizationSchema, serializeJsonLd } from '../lib/site-structured-data';

test('public structured data names the dataset, version, fields, and base-path distributions', () => {
  const previousBasePath = process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
  process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = '/eldercare';
  try {
    const manifest = mcaCatalogLoader.getManifest();
    const dataset = mcaCatalogDatasetSchema(manifest);
    assert.equal(dataset['@type'], 'Dataset');
    assert.equal(dataset.identifier, manifest.snapshotId);
    assert.equal(dataset.temporalCoverage, '2026-11-20/2026-11-30');
    assert.match(dataset.description, /31582/);
    assert.equal(dataset.variableMeasured.length, 51);
    assert.ok(dataset.variableMeasured.some(field => field.name === 'updated_at' && field.description.includes('时区')));
    assert.equal(dataset.variableMeasured.some(field => String(field.name) === 'images_json'), false);
    assert.equal('license' in dataset, false);
    assert.deepEqual(dataset.distribution.map(item => item.contentUrl), [
      'https://yanglaoxy.com/eldercare/data/mca-catalog/manifest.v1.json',
      'https://yanglaoxy.com/eldercare/data/mca-catalog/index.v1.json',
      'https://yanglaoxy.com/eldercare/data/mca-catalog/search.v1.json',
      'https://yanglaoxy.com/eldercare/data/mca-catalog/pages/%7Bpage%7D.v1.json',
      'https://yanglaoxy.com/eldercare/data/mca-catalog/regions/%7Bregion%7D.v1.json',
    ]);
    assert.equal(organizationSchema().name, '养老信源');
    assert.equal(organizationSchema().url, 'https://yanglaoxy.com/eldercare/');
  } finally {
    if (previousBasePath === undefined) delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
    else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH = previousBasePath;
  }
});

test('JSON-LD serialization escapes HTML script delimiters', () => {
  const output = serializeJsonLd({ value: '</script><script>alert(1)</script>' });
  assert.doesNotMatch(output, /</);
  assert.match(output, /\\u003c\/script/);
});
