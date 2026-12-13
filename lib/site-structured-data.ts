import type { McaCatalogManifest } from './mca-catalog-types';
import { mcaPublicLoader } from './mca-public-static';
import { SITE_ORIGIN, sitePath } from './site-path';
import { SITE_NAME } from './site-brand';

export function serializeJsonLd(value: unknown): string {
  const escaped: Record<string, string> = {
    '<': '\\u003c',
    '>': '\\u003e',
    '&': '\\u0026',
    '\u2028': '\\u2028',
    '\u2029': '\\u2029',
  };
  return JSON.stringify(value).replace(/[<>&\u2028\u2029]/g, character => escaped[character]);
}

export function mcaCatalogDatasetSchema(manifest: McaCatalogManifest) {
  const datasetUrl = new URL(sitePath('/quanguo/pingtai/'), SITE_ORIGIN).href;
  const organizationUrl = new URL(sitePath('/'), SITE_ORIGIN).href;
  const snapshotDates = [
    mcaPublicLoader.getManifest().snapshotCapturedAtUtc.slice(0, 10),
    manifest.csvExportDate,
  ].sort();
  return {
    '@context': 'https://schema.org',
    '@type': 'Dataset',
    '@id': datasetUrl + '#dataset',
    name: '全国养老服务信息平台机构资料快照',
    description: `${manifest.metadata.description} 当前版本含 ${manifest.recordCount} 条去重机构记录，其中 ${manifest.detailCount} 条有详情。全国数据未确认完整，机构当前状态未核实。`,
    url: datasetUrl,
    identifier: manifest.snapshotId,
    version: manifest.snapshotId,
    dateModified: manifest.generatedAtUtc,
    temporalCoverage: snapshotDates[0] === snapshotDates[1]
      ? snapshotDates[0]
      : `${snapshotDates[0]}/${snapshotDates[1]}`,
    publisher: { '@id': organizationUrl + '#organization' },
    isBasedOn: 'https://yanglao.mca.gov.cn/?#/index/institutionList',
    variableMeasured: manifest.metadata.fieldDefinitions.map(field => ({
      '@type': 'PropertyValue',
      name: field.name,
      description: `${field.description} ${field.semantics}${field.nullable ? ' 缺失值为 null。' : ''}`,
    })),
    measurementTechnique: manifest.metadata.coverage.notes,
    distribution: manifest.metadata.distributions
      .filter(item => item.path !== 'details/{sha256(mcaId)}.v1.json')
      .map(item => ({
        '@type': 'DataDownload',
        name: item.path,
        description: item.description,
        encodingFormat: item.mediaType,
        contentUrl: new URL(sitePath('/data/mca-catalog/' + item.path), SITE_ORIGIN).href,
      })),
  };
}

export function organizationSchema() {
  const url = new URL(sitePath('/'), SITE_ORIGIN).href;
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    '@id': url + '#organization',
    name: SITE_NAME,
    url,
    description: '独立养老资料整理项目。',
  };
}
