import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { InstitutionArticle, InstitutionArticleParagraph } from '../lib/institution-articles';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import type { McaCatalogCsvDetail, McaCatalogCsvFields } from '../lib/mca-catalog-types';
import { MCA_CATALOG_ID_PATTERN } from '../lib/mca-catalog-release-source';

/** Only new platform IDs receive a new article. Existing articles remain historical evidence. */
export interface NewSnapshotRow {
  mcaId: string;
  csvUpdatedAtLocal: string;
  detail: McaCatalogCsvDetail;
}

const slug = 'csv-snapshot-review';
const sourceId = 'mca-csv';
const byline = '本站资料整理';
const publicationDate = '2026-11-25';
const articleRoot = path.join(process.cwd(), 'content', 'institution-articles');
const idPattern = MCA_CATALOG_ID_PATTERN;
const localTimePattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;
const directContactPattern = /(?:1[3-9]\d{9}|0\d{2,3}[-\s]?\d{7,8}|400[-\s]?\d{3}[-\s]?\d{4}|\d{7,}|@|微信|二维码|联系电话|联系方式)/;
const timeSignalPattern = /(?:24\s*(?:小时|h)|全天|每日|每天|全年无休|周[一二三四五六日天]|星期[一二三四五六日天]|(?:[01]?\d|2[0-3])[:：][0-5]\d|上午|下午|夜间|工作日)/i;

function date(value: string, label: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      Number.isNaN(Date.parse(value + 'T00:00:00Z')) ||
      new Date(value + 'T00:00:00Z').toISOString().slice(0, 10) !== value) {
    throw new Error(label + '日期无效：' + value);
  }
  return value;
}

function observedDate(value: string): string {
  if (!localTimePattern.test(value)) throw new Error('采集时间格式无效：' + value);
  const day = date(value.slice(0, 10), '采集');
  const hour = Number(value.slice(11, 13));
  const minute = Number(value.slice(14, 16));
  const second = Number(value.slice(17, 19));
  if (hour > 23 || minute > 59 || second > 59) throw new Error('采集时间无效：' + value);
  return day;
}

function number(value: number | null, label: string, integer = false): string | null {
  if (value === null) return null;
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 ||
      (integer && !Number.isSafeInteger(value))) throw new Error(label + '数值无效');
  return value.toLocaleString('zh-CN');
}

function paragraph(text: string): InstitutionArticleParagraph {
  return { text, sourceIds: [sourceId] };
}

function bedText(fields: McaCatalogCsvFields): string {
  const total = number(fields.total_beds, '总床位', true);
  const nursing = number(fields.nursing_beds, '护理型床位', true);
  const base = total === null
    ? '本次快照未列示总床位数，不能把缺项理解为 0 床。'
    : '来源列示总床位 ' + total + ' 张。' +
      (fields.total_beds === 0 ? '原值为 0，需核对其含义。' : '') +
      '这是列示床位，不是实时空床。';
  return base + (nursing === null ? '' :
    '来源另列示护理型床位 ' + nursing + ' 张；该数值也不是实时可入住床位。');
}

function monthlyFeeText(fields: McaCatalogCsvFields): string {
  const min = number(fields.fee_month_min, '月费下限');
  const max = number(fields.fee_month_max, '月费上限');
  if (min === null && max === null) return '本次快照未列示月费区间，不能从缺项推断免费或价格。';
  const zero = fields.fee_month_min === 0 || fields.fee_month_max === 0
    ? '来源原值含 0，不代表免费。' : '';
  if (min !== null && max !== null) {
    return '来源列示月费为 ' + min + (min === max ? '' : ' 元至 ' + max) + ' 元。' +
      (fields.fee_month_min! > fields.fee_month_max! ? '上下限顺序异常，需核对原页。' : '') +
      zero + '这不是当前报价，具体费用和包含项目应向机构核实。';
  }
  return '来源只列示月费' + (min !== null ? '下限 ' + min : '上限 ' + max) +
    ' 元，不能据此补出完整区间。' +
    (zero ? '原值为 0，不代表免费。' : '') + '这不是当前报价。';
}

function serviceCategories(fields: McaCatalogCsvFields): string[] {
  return Array.isArray(fields.services)
    ? fields.services.filter((value): value is string =>
      typeof value === 'string' && value.trim().length > 0 && value.length <= 80 &&
      !directContactPattern.test(value)).slice(0, 12)
    : [];
}

function serviceText(fields: McaCatalogCsvFields): string {
  const categories = serviceCategories(fields);
  return categories.length > 0
    ? '来源列示的服务类别包括：' + categories.join('、') + '。类别标签不能证明服务当前可约或具有相应资质。'
    : '本次快照未列示可确认的服务类别，不能据此判断机构不提供服务。';
}

/** A short source value is useful; long or contact-bearing prose is not reduced to a promise. */
function serviceTimeExcerpt(value: string | null): string | null {
  if (typeof value !== 'string' || !value.trim()) return null;
  const clean = value.replace(/\s+/g, ' ').trim();
  if (directContactPattern.test(clean)) return null;
  const firstClause = clean.split(/[。；;！!？?]/, 1)[0].trim();
  return firstClause && firstClause.length <= 55 ? firstClause : null;
}

function serviceTimeText(value: string | null): string | null {
  if (typeof value !== 'string' || !value.trim()) return null;
  const excerpt = serviceTimeExcerpt(value);
  return excerpt
    ? '来源的服务时间字段记录：“' + excerpt + '”。这是历史快照中的文字，当前安排请向机构核实。'
    : '来源另列服务时间说明；本站不据此承诺全天可约，具体时段请核对原页。';
}

function homeProjectLabels(value: string | null): string[] {
  if (typeof value !== 'string' || !value.trim()) return [];
  return [...new Set(value.split(/[,，、;；\n]/).map(item => item.trim())
    .filter(item => item.length > 0 && item.length <= 30 && !directContactPattern.test(item)))].slice(0, 6);
}

function homeProjectText(value: string | null): string | null {
  if (typeof value !== 'string' || !value.trim()) return null;
  const labels = homeProjectLabels(value);
  return labels.length
    ? '来源列示的上门照护项目包括：' + labels.join('、') + '。项目名称不代表目前可以预约，覆盖范围和资质仍需核实。'
    : '来源另有上门照护项目说明；具体项目及当前可约情况请核对原页。';
}

/** Only material details beyond identity, address and generic institution-service labels count. */
export function substantiveDetailCount(fields: McaCatalogCsvFields): number {
  const beds = (fields.total_beds ?? 0) > 0 || (fields.nursing_beds ?? 0) > 0;
  const monthlyFee = (fields.fee_month_min ?? 0) > 0 || (fields.fee_month_max ?? 0) > 0;
  const specificService = serviceCategories(fields)
    .some(label => !['机构服务', '机构养老服务', '养老服务'].includes(label.trim()));
  const homeProject = homeProjectLabels(fields.home_service_project).length > 0;
  const time = serviceTimeExcerpt(fields.service_time);
  const specificTime = time !== null && timeSignalPattern.test(time);
  return [beds, monthlyFee, specificService, homeProject, specificTime]
    .filter(Boolean).length;
}

/** Topic labels describe words in source self-description, not verified facility claims. */
function selfDescriptionText(fields: McaCatalogCsvFields): string {
  const raw = [fields.intro, fields.service_detail, fields.service_team]
    .filter((value): value is string => typeof value === 'string' && value.trim().length > 0).join(' ');
  if (!raw) return '本次快照未列示机构介绍或服务说明；本站不据此推断服务质量、资质或医疗能力。';
  const topics = ['餐厅', '活动室', '助餐', '日托', '上门', '生活照料', '失能照护',
    '认知症', '康复', '护理', '阅览室', '书画', '喘息服务']
    .filter(topic => raw.includes(topic)).slice(0, 5);
  return topics.length
    ? '来源文字涉及的主题有：' + topics.join('、') +
      '。这只概括原文主题，不证明相关设施、服务或资质目前存在；请查看原页核对。'
    : '来源另有机构自述；本站未复述未经核实的服务、设施或资质宣称，请查看原页。';
}

/** A source-only Chinese explanation; no contact data, claims of visits, or current availability. */
export function buildNewSnapshotArticle(
  detail: McaCatalogCsvDetail, csvUpdatedAtLocal: string, publishedAt: string,
): InstitutionArticle {
  const fields = detail.fields;
  const id = detail.mcaId;
  if (detail.sourceKind !== 'csv' || !idPattern.test(id) || fields.org_id !== id ||
      !fields.name?.trim() || fields.status !== 'ok' && fields.status !== 'stale' ||
      fields.updated_at !== csvUpdatedAtLocal) {
    throw new Error('机构 ID、来源或采集时间不匹配：' + id);
  }
  const observedAt = observedDate(csvUpdatedAtLocal);
  const releaseDate = date(publishedAt, '发布');
  if (releaseDate < observedAt) throw new Error('发布日期早于采集日期：' + id);
  const publishable = substantiveDetailCount(fields) >= 2;
  const name = fields.name.trim();
  const region = fields.area?.trim() || '地区未列示';
  const identity = ['全国养老服务信息平台的采集快照将“' + name + '”列在' + region + '。'];
  if (fields.org_type?.trim()) identity.push('来源列示机构类型为“' + fields.org_type.trim() + '”。');
  if (fields.address?.trim() && !directContactPattern.test(fields.address)) {
    identity.push('来源列示地址为“' + fields.address.trim() + '”。');
  }
  identity.push('采集器记录时间为 ' + csvUpdatedAtLocal + '（本地时间，时区未注明），不是来源发布日期。');
  const serviceParagraphs = [serviceText(fields), serviceTimeText(fields.service_time),
    homeProjectText(fields.home_service_project), selfDescriptionText(fields)]
    .filter((value): value is string => value !== null).map(paragraph);
  const sourceUrl = 'https://yanglao.mca.gov.cn/?#/index/orgServicesDetail?axbe0001=' +
    encodeURIComponent(id) + '&parentRoute=institutionList&tagValue=3';

  return {
    schemaVersion: 1,
    slug,
    institutionId: id,
    status: publishable ? 'published' : 'draft',
    title: name + '：' + observedAt + ' 历史快照资料说明' + (publishable ? '' : '（资料待审）'),
    summary: '依据全国养老服务信息平台 ' + observedAt +
      ' 的采集记录整理的历史快照；机构当前在营、空床、服务与收费仍需核实。' +
      (publishable ? '' : ' 本次可核实的详情维度不足，暂不公开。'),
    authorLabel: publishable ? byline : '',
    publishedAt: publishable ? releaseDate : '',
    updatedAt: publishable ? releaseDate : '',
    evidenceAsOf: observedAt,
    sections: [
      { heading: '机构与来源时点', paragraphs: [paragraph(identity.join(''))] },
      { heading: '床位与月费怎样读', paragraphs: [
        paragraph(bedText(fields)), paragraph(monthlyFeeText(fields)),
      ] },
      { heading: '服务类别与来源说明', paragraphs: serviceParagraphs },
      { heading: '仍需核对', paragraphs: [paragraph(fields.status === 'stale'
        ? '采集状态为 stale，表示这条资料待刷新，不代表机构停业。当前在营、可入住床位、收费及服务内容均须另行核实。'
        : '采集状态为 ok，仅表示采集记录状态，不代表机构当前在营。当前可入住床位、收费及服务内容均须另行核实。')] },
    ],
    sources: [{ id: sourceId, title: '全国养老服务信息平台机构详情采集快照',
      url: sourceUrl, observedAt }],
  };
}

/** Reject duplicate candidate IDs, then skip every ID that already has any article. */
export function planNewSnapshotArticles(
  rows: readonly NewSnapshotRow[], existingIds: ReadonlySet<string>, publishedAt: string,
): InstitutionArticle[] {
  const seen = new Set<string>();
  const articles: InstitutionArticle[] = [];
  const sourceById = new Map<string, NewSnapshotRow>();
  for (const row of rows) {
    if (!idPattern.test(row.mcaId) || seen.has(row.mcaId)) {
      throw new Error('新增机构 ID 无效或重复：' + row.mcaId);
    }
    seen.add(row.mcaId);
    if (existingIds.has(row.mcaId)) continue;
    if (row.detail.mcaId !== row.mcaId) throw new Error('详情 ID 与索引不匹配：' + row.mcaId);
    sourceById.set(row.mcaId, row);
    articles.push(buildNewSnapshotArticle(row.detail, row.csvUpdatedAtLocal, publishedAt));
  }
  const titleCounts = new Map<string, number>();
  for (const article of articles) titleCounts.set(article.title, (titleCounts.get(article.title) ?? 0) + 1);
  const titles = new Set<string>();
  for (const article of articles) {
    const source = sourceById.get(article.institutionId)!;
    if ((titleCounts.get(article.title) ?? 0) > 1) {
      const region = source.detail.fields.area?.trim() || article.institutionId;
      article.title = source.detail.fields.name.trim() + '（' + region + '）：' +
        article.evidenceAsOf + ' 历史快照资料说明';
    }
    if (titles.has(article.title)) {
      article.title = source.detail.fields.name.trim() + '（平台 ID ' + article.institutionId + '）：' +
        article.evidenceAsOf + ' 历史快照资料说明';
    }
    titles.add(article.title);
  }
  return articles;
}

/** Read all article statuses, so a private draft also prevents an accidental replacement. */
export function readExistingArticleIds(root: string): Set<string> {
  const ids = new Set<string>();
  if (!existsSync(root)) return ids;
  const stat = lstatSync(root);
  if (!stat.isDirectory() || stat.isSymbolicLink()) throw new Error('文章目录不是普通目录');
  for (const entry of readdirSync(root, { withFileTypes: true })) {
    if (!entry.name.endsWith('.json')) continue;
    if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('文章目录含非普通 JSON 文件：' + entry.name);
    const value = JSON.parse(readFileSync(path.join(root, entry.name), 'utf8')) as { institutionId?: unknown };
    if (typeof value.institutionId !== 'string' || !idPattern.test(value.institutionId)) {
      throw new Error('已有文章机构 ID 无效：' + entry.name);
    }
    ids.add(value.institutionId);
  }
  return ids;
}

/** Preflight every target before writing; a rerun must not edit existing articles. */
export function persistNewSnapshotArticles(articles: readonly InstitutionArticle[], root: string): number {
  const seen = new Set<string>();
  const files = articles.map(article => {
    if (!idPattern.test(article.institutionId) || seen.has(article.institutionId)) {
      throw new Error('待写文章机构 ID 无效或重复：' + article.institutionId);
    }
    seen.add(article.institutionId);
    const filename = path.join(root, 'mca-csv-' + article.institutionId + '.json');
    if (existsSync(filename)) throw new Error('拒绝覆盖已有文章：' + filename);
    return { filename, text: JSON.stringify(article, null, 2) + '\n' };
  });
  if (files.length === 0) return 0;
  mkdirSync(root, { recursive: true });
  for (const file of files) writeFileSync(file.filename, file.text, { encoding: 'utf8', flag: 'wx' });
  return files.length;
}

function cli(): void {
  const args = process.argv.slice(2);
  if (args.length > 1 || args.length === 1 && args[0] !== '--write') {
    throw new Error('用法：tsx scripts/generate-new-mca-snapshot-articles.ts [--write]');
  }
  const existingIds = readExistingArticleIds(articleRoot);
  const rows: NewSnapshotRow[] = [];
  for (const record of mcaCatalogLoader.getIndex().records) {
    if (record.sourceKind !== 'csv' || existingIds.has(record.mcaId)) continue;
    const detail = mcaCatalogLoader.getCsvDetail(record.mcaId);
    if (!detail) throw new Error('新增机构缺少公开 CSV 详情：' + record.mcaId);
    rows.push({ mcaId: record.mcaId, csvUpdatedAtLocal: record.csvUpdatedAtLocal, detail });
  }
  const articles = planNewSnapshotArticles(rows, existingIds, publicationDate);
  const result = { newArticles: articles.length,
    published: articles.filter(article => article.status === 'published').length,
    draft: articles.filter(article => article.status === 'draft').length,
    existingArticleIds: existingIds.size,
    mode: args[0] === '--write' ? 'write' : 'dry-run' };
  if (args[0] === '--write') {
    console.log(JSON.stringify({ ...result, written: persistNewSnapshotArticles(articles, articleRoot) }));
  } else console.log(JSON.stringify(result));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) cli();
