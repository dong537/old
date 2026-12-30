import { getHomeServiceDirectorySummary, getNationalHomeServices } from '@/lib/national-home-services-static';
import { HOME_SERVICE_SHARD_SIZE, homeServicePageFile, homeServiceShardRow } from '@/lib/national-home-services-directory';

export const dynamic = 'force-static';
export const dynamicParams = false;

export function generateStaticParams() {
  const summary = getHomeServiceDirectorySummary();
  const pageFiles = Array.from({ length: Math.ceil(summary.total / HOME_SERVICE_SHARD_SIZE) }, (_, index) => homeServicePageFile(index + 1));
  return ['national.v1.json', ...summary.regions.map(region => region.file), ...pageFiles].map(file => ({ file }));
}

export async function GET(_request: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  const catalog = getNationalHomeServices();
  const summary = getHomeServiceDirectorySummary();
  const region = summary.regions.find(region => region.file === file);
  const block = Number(/^page-([1-9]\d*)\.v1\.json$/.exec(file)?.[1]);
  const start = (block - 1) * HOME_SERVICE_SHARD_SIZE;
  let records = catalog.records;
  if (region) records = records.filter(record => record.province === region.name);
  else if (start >= 0 && start < records.length) records = records.slice(start, start + HOME_SERVICE_SHARD_SIZE);
  else if (file !== 'national.v1.json') return new Response(null, { status: 404 });
  return Response.json({ schemaVersion: 1, snapshotId: catalog.snapshotId, file, records: records.map(homeServiceShardRow) });
}
