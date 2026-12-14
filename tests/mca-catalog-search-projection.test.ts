import assert from 'node:assert/strict';
import test from 'node:test';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { buildMcaCatalogShardProjection } from '../lib/mca-catalog-shards';

test('compact search projection preserves every directory result and filter field in source order', () => {
  const index = mcaCatalogLoader.getIndex();
  const projection = buildMcaCatalogShardProjection(index);
  assert.equal(projection.searchIndex.schemaVersion, 1);
  assert.equal(projection.searchIndex.snapshotId, index.snapshotId);
  assert.equal(projection.searchIndex.records.length, index.records.length);
  assert.equal(projection.directory.searchIndex.recordCount, index.records.length);
  assert.equal(projection.directory.searchIndex.path, 'search.v1.json');

  const first = index.records[0];
  assert.deepEqual(projection.searchIndex.records[0], [
    first.mcaId, first.detailPath, first.name, first.facilityTypeLabel, first.regionLabel,
    first.regionPath, first.address, first.listedBeds, first.nursingBeds,
    first.listedMonthlyFeeMin, first.listedMonthlyFeeMax, first.platformStarCode,
    first.evaluationCount, first.overallEvaluation, first.hasDetail, first.listObservationCount,
    first.detailObservationCount, first.conflictFields, first.serviceCategoryLabel,
    first.listObservedAtUtc, first.sourceKind, first.collectorStatus, first.csvUpdatedAtLocal,
  ]);
});

test('national keyword searches retain records whose names contain another region name', () => {
  const index = mcaCatalogLoader.getIndex();
  const projection = buildMcaCatalogShardProjection(index);
  const record = index.records.find(item => item.name === '东城区将官池老年公寓');
  assert.ok(record);
  const tuple = projection.searchIndex.records.find(item => item[0] === record.mcaId);
  assert.ok(tuple);
  assert.equal(tuple[2], record.name);
  assert.equal(tuple[5], record.regionPath);
});
