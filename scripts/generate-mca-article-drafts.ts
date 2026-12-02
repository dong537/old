import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'csv-parse/sync';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import { MCA_CSV_COLUMNS, type McaCatalogCsvDetail, type McaCatalogCsvFields } from '../lib/mca-catalog-types';
import type { InstitutionArticle, InstitutionArticleParagraph } from '../lib/institution-articles';

type SnapshotManifest = { sourceCsvSha256: string; csvRowCount: number };
type CsvRow = Record<string, string>;

export interface ReviewRow {
  institutionId: string;
  name: string;
  observedAt: string;
  hasIntro: boolean;
  hasBeds: boolean;
  hasMonthlyFee: boolean;
  collectorStatus: 'ok' | 'stale';
  needs: string[];
}

export interface DraftPlan {
  drafts: InstitutionArticle[];
  existingCount: number;
  reviewRows: ReviewRow[];
}

const sourceId = 'mca-csv';
const slug = 'csv-snapshot-review';
const idPattern = /^(?:[A-Za-z0-9_-]{7,64}|[0-9]{4,6})$/;
const dateTimePattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;

function observedDate(fields: McaCatalogCsvFields): string {
  if (!dateTimePattern.test(fields.updated_at)) throw new Error('CSV 采集时间无效：' + fields.org_id);
  const date = fields.updated_at.slice(0, 10);
  if (Number.isNaN(Date.parse(date + 'T00:00:00Z'))) throw new Error('CSV 采集日期无效：' + fields.org_id);
  return date;
}

function money(value: number): string {
  return value.toLocaleString('zh-CN') + ' 元';
}

function monthlyFeeText(fields: McaCatalogCsvFields): string {
  const min = fields.fee_month_min;
  const max = fields.fee_month_max;
  if (min === null && max === null) return '这次快照未列示月费区间，不能从缺项推断免费或价格。';
  const unit = '（元/月）';
  if (min !== null && max !== null) {
    const range = min === max ? money(min) : money(min) + '至' + money(max);
    return '平台快照列示的月费' + unit + '为' + range + '。' +
      (min > max ? '上下限顺序异常，需核对原页。' : '') +
      (min === 0 || max === 0 ? '来源原值含 0，不代表免费。' : '') +
      '这不是当前报价，具体费用和包含项目需向机构核实。';
  }
  return '平台快照只列示月费' + (min !== null ? '下限 ' + money(min) : '上限 ' + money(max as number)) +
    '，不能据此补出完整区间。' + ((min ?? max) === 0 ? '来源原值为 0，不代表免费。' : '') +
    '这不是当前报价。';
}

function hasDirectContact(value: string): boolean {
  return /(?:1[3-9]\d{9}|0\d{2,3}[-\s]?\d{7,8}|400[-\s]?\d{3}[-\s]?\d{4}|\d{7,}|@|微信|联系方式|联系电话|电话|二维码)/.test(value);
}

function safeSelfDescription(fields: McaCatalogCsvFields): string | null {
  const raw = fields.intro?.trim() || fields.service_detail?.trim() || '';
  // Contacts and account handles are deliberately excluded from generated prose.
  if (raw.length < 30 || hasDirectContact(raw)) return null;
  return raw.slice(0, 180) + (raw.length > 180 ? '……' : '');
}

function paragraph(text: string, cited = true): InstitutionArticleParagraph {
  return { text, sourceIds: cited ? [sourceId] : [] };
}

/** A source-bound editorial draft, never a published institutional assessment. */
export function createSnapshotArticleDraft(fields: McaCatalogCsvFields): InstitutionArticle {
  const id = fields.org_id;
  if (!idPattern.test(id) || !fields.name.trim()) throw new Error('机构 ID 或名称无效：' + id);
  const date = observedDate(fields);
  const hasBeds = fields.total_beds !== null;
  const hasFee = fields.fee_month_min !== null || fields.fee_month_max !== null;
  const titleFocus = hasBeds && hasFee ? '床位、费用与来源核对' : hasBeds ? '床位与来源核对' : '机构资料与来源核对';
  const institution = fields.name.trim();
  const region = fields.area.trim() || '地区未列示';
  const sourcePage = 'https://yanglao.mca.gov.cn/?#/index/orgServicesDetail?axbe0001=' +
    encodeURIComponent(id) + '&parentRoute=institutionList&tagValue=3';
  const identityParts = ['全国养老服务信息平台的采集快照将“' + institution + '”列在' + region + '。'];
  if (fields.org_type.trim()) identityParts.push('来源列示机构类型为“' + fields.org_type.trim() + '”。');
  if (fields.address?.trim() && !hasDirectContact(fields.address)) {
    identityParts.push('来源列示地址为“' + fields.address.trim() + '”。');
  }
  identityParts.push('采集器记录时间为 ' + fields.updated_at + '（本地时间，时区未注明），不等于来源发布日期。');

  const beds = fields.total_beds === null
    ? '本次快照未列示总床位数，不能把缺项理解为 0 床。'
    : '来源列示总床位 ' + fields.total_beds.toLocaleString('zh-CN') + ' 张。' +
      (fields.total_beds === 0 ? '来源原值为 0，需核对其含义。' : '') +
      '这是列示床位，不是实时空床。';
  const nursing = fields.nursing_beds === null ? '' :
    '来源还列示护理型床位 ' + fields.nursing_beds.toLocaleString('zh-CN') + ' 张；该数字同样需要按原页口径核对。';
  const serviceCategories = fields.services?.filter(value => value.trim() && value.length <= 80 && !hasDirectContact(value)).slice(0, 12) ?? [];
  const serviceText = serviceCategories.length
    ? '来源的服务类别原文包括：' + serviceCategories.join('、') + '。类别标签不能证明具体服务当前可约或具有相应资质。'
    : '本次快照未列示可供确认的服务类别；不能从缺项推断机构不提供服务。';
  const excerpt = safeSelfDescription(fields);
  const limits = fields.status === 'stale'
    ? '采集状态原值为 stale，表示该条资料待刷新，不代表机构停业或注销。当前在营、可入住床位、收费和服务内容均须另行核实。'
    : '采集状态原值为 ok，只表示采集记录状态，不代表机构当前在营。当前可入住床位、收费和服务内容均须另行核实。';

  return {
    schemaVersion: 1,
    slug,
    institutionId: id,
    status: 'draft',
    title: institution + '：' + titleFocus + '（资料待审）',
    summary: institution + '的 ' + date + ' 采集快照资料待审稿：' +
      (hasBeds ? '列示床位与' : '机构身份与') + (hasFee ? '月费，' : '来源，') + '当前状态仍需核对。',
    authorLabel: '',
    publishedAt: '',
    updatedAt: '',
    evidenceAsOf: date,
    sections: [
      { heading: '机构与来源时点', paragraphs: [paragraph(identityParts.join(''))] },
      { heading: '床位与月费怎样读', paragraphs: [paragraph(beds + nursing), paragraph(monthlyFeeText(fields))] },
      { heading: '服务线索与来源自述', paragraphs: [
        paragraph(serviceText),
        paragraph(excerpt
          ? '来源自述节选（未经本站独立核验）：“' + excerpt + '”'
          : '来源介绍或服务说明未形成可直接引用的简短段落；本站不据此推断服务质量、资质或医疗能力。'),
      ] },
      { heading: '仍需核对', paragraphs: [
        paragraph(limits),
        paragraph('[NEED: 真人作者与审核人署名、机构当前状态和最新收费证据；逐句核验来源自述、资质与服务项目后方可发布。]', false),
      ] },
    ],
    sources: [{ id: sourceId, title: '全国养老服务信息平台机构详情采集快照', url: sourcePage, observedAt: date }],
  };
}

function parseLockedCsv(bytes: Buffer, manifest: SnapshotManifest): CsvRow[] {
  const hash = createHash('sha256').update(bytes).digest('hex');
  if (hash !== manifest.sourceCsvSha256) throw new Error('CSV SHA-256 与公开目录清单不符，停止生成。');
  const rows = parse(bytes, {
    bom: true,
    columns: (headers: string[]) => {
      if (headers.length !== MCA_CSV_COLUMNS.length ||
          headers.some((header, index) => header !== MCA_CSV_COLUMNS[index])) {
        throw new Error('CSV 字段与锁定表头不符。');
      }
      return headers;
    },
    skip_empty_lines: true,
  }) as CsvRow[];
  if (rows.length !== manifest.csvRowCount) throw new Error('CSV 行数与公开目录清单不符。');
  return rows;
}

export function planArticleDrafts(
  csvBytes: Buffer,
  manifest: SnapshotManifest,
  details: ReadonlyMap<string, McaCatalogCsvDetail>,
  existingIds: ReadonlySet<string>,
): DraftPlan {
  const rows = parseLockedCsv(csvBytes, manifest);
  if (details.size !== rows.length) throw new Error('CSV 行数与公开详情数量不符。');
  const seen = new Set<string>();
  const drafts: InstitutionArticle[] = [];
  const reviewRows: ReviewRow[] = [];
  let existingCount = 0;
  for (const row of rows) {
    const id = row.org_id;
    if (!idPattern.test(id) || seen.has(id)) throw new Error('CSV ID 无效或重复：' + id);
    seen.add(id);
    const detail = details.get(id);
    if (!detail || detail.sourceKind !== 'csv' || detail.mcaId !== id || detail.fields.org_id !== id ||
        detail.fields.name !== row.name || detail.fields.updated_at !== row.updated_at ||
        detail.fields.status !== row.status) throw new Error('CSV ID 与公开机构详情不匹配：' + id);
    const fields = detail.fields;
    const needs = ['真人作者与审核人', '当前在营和可入住状态证据', '来源自述及资质逐条核对'];
    if (fields.total_beds === null) needs.push('床位口径证据');
    if (fields.fee_month_min === null && fields.fee_month_max === null) needs.push('最新收费证据');
    if (fields.status === 'stale') needs.push('重新采集与时效核对');
    reviewRows.push({
      institutionId: id, name: fields.name, observedAt: observedDate(fields),
      hasIntro: Boolean(fields.intro?.trim() || fields.service_detail?.trim()),
      hasBeds: fields.total_beds !== null,
      hasMonthlyFee: fields.fee_month_min !== null || fields.fee_month_max !== null,
      collectorStatus: fields.status, needs,
    });
    if (existingIds.has(id)) existingCount++;
    else drafts.push(createSnapshotArticleDraft(fields));
  }
  return { drafts, existingCount, reviewRows };
}

export function persistDrafts(drafts: readonly InstitutionArticle[], root: string): { written: number; unchanged: number } {
  const files = drafts.map(article => ({
    filename: path.join(root, 'mca-csv-' + article.institutionId + '.json'),
    value: JSON.stringify(article, null, 2) + '\n',
  }));
  for (const file of files) {
    if (!existsSync(file.filename)) continue;
    if (!lstatSync(file.filename).isFile() || readFileSync(file.filename, 'utf8') !== file.value) {
      throw new Error('已有文章草稿冲突，拒绝覆盖：' + file.filename);
    }
  }
  mkdirSync(root, { recursive: true });
  let written = 0;
  let unchanged = 0;
  for (const file of files) {
    if (existsSync(file.filename)) { unchanged++; continue; }
    writeFileSync(file.filename, file.value, { encoding: 'utf8', flag: 'wx' });
    written++;
  }
  return { written, unchanged };
}

function existingArticleIds(root: string): Set<string> {
  const ids = new Set<string>();
  if (!existsSync(root)) return ids;
  if (!lstatSync(root).isDirectory()) throw new Error('文章目录不是普通目录：' + root);
  for (const entry of readdirSync(root, { withFileTypes: true })) {
    if (!entry.name.endsWith('.json')) continue;
    if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('文章文件不是普通 JSON 文件：' + entry.name);
    const article = JSON.parse(readFileSync(path.join(root, entry.name), 'utf8')) as { institutionId?: unknown };
    if (typeof article.institutionId !== 'string' || !idPattern.test(article.institutionId)) {
      throw new Error('现有文章 ID 无效：' + entry.name);
    }
    ids.add(article.institutionId);
  }
  return ids;
}

function csvCell(value: string): string {
  return '"' + value.replaceAll('"', '""') + '"';
}

export function serializeReviewQueue(rows: readonly ReviewRow[]): string {
  const header = ['org_id', 'name', 'observed_at', 'has_intro', 'has_beds', 'has_monthly_fee', 'collector_status', 'needs'];
  return '\uFEFF' + header.join(',') + '\n' + rows.map(row => [
    row.institutionId, row.name, row.observedAt, row.hasIntro ? 'yes' : 'no',
    row.hasBeds ? 'yes' : 'no', row.hasMonthlyFee ? 'yes' : 'no', row.collectorStatus, row.needs.join('；'),
  ].map(csvCell).join(',')).join('\n') + '\n';
}

function cli(): void {
  const args = process.argv.slice(2);
  const csvArg = args.indexOf('--csv');
  if (csvArg < 0 || !args[csvArg + 1] || args.some(arg => !['--csv', '--write', '--dry-run', args[csvArg + 1]].includes(arg)) ||
      (args.includes('--write') && args.includes('--dry-run'))) {
    throw new Error('用法：tsx scripts/generate-mca-article-drafts.ts --csv <锁定CSV路径> [--dry-run|--write]');
  }
  const csvPath = path.resolve(args[csvArg + 1]);
  const root = path.join(process.cwd(), 'content', 'institution-articles');
  const manifest = mcaCatalogLoader.getManifest();
  const details = new Map<string, McaCatalogCsvDetail>();
  for (const record of mcaCatalogLoader.getIndex().records) {
    if (record.sourceKind !== 'csv') continue;
    const detail = mcaCatalogLoader.getCsvDetail(record.mcaId);
    if (!detail) throw new Error('公开机构详情缺失：' + record.mcaId);
    details.set(record.mcaId, detail);
  }
  const plan = planArticleDrafts(readFileSync(csvPath), manifest, details, existingArticleIds(root));
  console.log(JSON.stringify({ csvRows: plan.reviewRows.length, existing: plan.existingCount,
    draftsToCreate: plan.drafts.length, stale: plan.reviewRows.filter(row => row.collectorStatus === 'stale').length }));
  if (!args.includes('--write')) return;
  const queue = serializeReviewQueue(plan.reviewRows);
  const queuePath = path.join(root, 'REVIEW-QUEUE.csv');
  if (existsSync(queuePath) && readFileSync(queuePath, 'utf8') !== queue) {
    throw new Error('复核队列已修改，拒绝覆盖：' + queuePath);
  }
  const result = persistDrafts(plan.drafts, root);
  if (!existsSync(queuePath)) writeFileSync(queuePath, queue, { encoding: 'utf8', flag: 'wx' });
  console.log(JSON.stringify({ ...result, reviewQueue: queuePath }));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) cli();
