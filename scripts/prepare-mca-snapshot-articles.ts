import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mcaCatalogLoader } from '../lib/mca-catalog-static';
import type { McaCatalogCsvDetail } from '../lib/mca-catalog-types';
import type { InstitutionArticle, InstitutionArticleParagraph, InstitutionArticleSection } from '../lib/institution-articles';
import { createSnapshotArticleDraft } from './generate-mca-article-drafts';

export interface SnapshotPublicationOptions {
  byline: string;
  publishedAt: string;
  exportDate: string;
}

export interface SnapshotPublicationPlan {
  candidates: InstitutionArticle[];
  sparseCount: number;
  duplicateTitleCount: number;
  staleCount: number;
}

function validDate(value: string, label: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      Number.isNaN(Date.parse(value + 'T00:00:00Z')) ||
      new Date(value + 'T00:00:00Z').toISOString().slice(0, 10) !== value) {
    throw new Error(label + '日期无效：' + value);
  }
  return value;
}

function number(value: number): string {
  return value.toLocaleString('zh-CN');
}

function sourceParagraph(text: string): InstitutionArticleParagraph {
  return { text, sourceIds: ['mca-csv'] };
}

function sourceRange(label: string, min: number | null, max: number | null, unit: string): string | null {
  if (min === null && max === null) return null;
  const values = min !== null && max !== null
    ? (min === max ? '原值 ' + number(min) : '下限 ' + number(min) + '、上限 ' + number(max))
    : min !== null ? '下限 ' + number(min) : '上限 ' + number(max as number);
  return label + '（' + unit + '）' + values +
    (min === 0 || max === 0 ? '；原值为 0 不代表免费' : '') + '。';
}

function structuredFieldsSection(detail: McaCatalogCsvDetail): InstitutionArticleSection | null {
  const f = detail.fields;
  const paragraphs: InstitutionArticleParagraph[] = [];
  if (f.building_area !== null) {
    paragraphs.push(sourceParagraph('平台快照列示建筑面积 ' + number(f.building_area) +
      ' 平方米；这不是实地测绘或当前可使用面积。'));
  }
  const monthly = [
    sourceRange('床位费', f.fee_bed_min, f.fee_bed_max, '元/月'),
    sourceRange('护理费', f.fee_care_min, f.fee_care_max, '元/月'),
    sourceRange('餐费', f.fee_meal_min, f.fee_meal_max, '元/月'),
  ].filter((value): value is string => value !== null);
  if (monthly.length) paragraphs.push(sourceParagraph('平台快照另列分项费用：' + monthly.join('') +
    '分项不能直接相加为当前报价，收费口径请向机构核实。'));

  const resp = [
    f.cx_beds === null ? null : '床位 ' + number(f.cx_beds) + ' 张',
    f.cx_nursing_beds === null ? null : '护理型床位 ' + number(f.cx_nursing_beds) + ' 张',
  ].filter((value): value is string => value !== null);
  const respPrice = sourceRange('喘息服务费用', f.cx_fee_day_min, f.cx_fee_day_max, '元/天');
  if (resp.length || respPrice) paragraphs.push(sourceParagraph('喘息服务快照列示：' +
    (resp.length ? resp.join('、') + '；列示床位不是实时空床。' : '') +
    (respPrice ?? '') + '具体服务及收费须另行核实。'));

  const day = [
    f.rt_beds === null ? null : '床位 ' + number(f.rt_beds) + ' 张',
    f.rt_nursing_beds === null ? null : '护理型床位 ' + number(f.rt_nursing_beds) + ' 张',
  ].filter((value): value is string => value !== null);
  const dayPrice = sourceRange('日托服务费用', f.rt_fee_day_min, f.rt_fee_day_max, '元/天');
  if (day.length || dayPrice) paragraphs.push(sourceParagraph('日托服务快照列示：' +
    (day.length ? day.join('、') + '；列示床位不是实时空床。' : '') +
    (dayPrice ?? '') + '具体服务及收费须另行核实。'));

  const homePrice = sourceRange('上门服务费用', f.home_fee_time_min, f.home_fee_time_max, '元/次');
  if (homePrice) paragraphs.push(sourceParagraph('平台快照列示' + homePrice +
    '这不代表上门服务当前可约或覆盖所在地区。'));

  const assessment = [
    f.assess_fee_home === null ? null : '上门能力评估费 ' + number(f.assess_fee_home) + ' 元',
    f.assess_fee_site === null ? null : '站点能力评估费 ' + number(f.assess_fee_site) + ' 元',
  ].filter((value): value is string => value !== null);
  if (assessment.length) paragraphs.push(sourceParagraph('平台快照列示' + assessment.join('、') +
    '；金额为原值，并非当前收费承诺。'));
  return paragraphs.length ? { heading: '其他列示字段', paragraphs } : null;
}

/** Produce a source-only candidate without mutating its review draft. */
export function prepareSnapshotArticle(
  draft: InstitutionArticle, detail: McaCatalogCsvDetail, options: SnapshotPublicationOptions,
): InstitutionArticle {
  if (!options.byline.trim()) throw new Error('发布预演需要公开署名。');
  const publishedAt = validDate(options.publishedAt, '发布');
  const exportDate = validDate(options.exportDate, '导出');
  const observedAt = validDate(detail.fields.updated_at.slice(0, 10), '采集');
  if (publishedAt < observedAt || publishedAt < exportDate) throw new Error('发布日期早于采集或导出日期。');
  if (detail.sourceKind !== 'csv' || detail.mcaId !== detail.fields.org_id ||
      (detail.fields.status !== 'ok' && detail.fields.status !== 'stale')) {
    throw new Error('公开详情来源或机构 ID 无效。');
  }
  const expected = createSnapshotArticleDraft(detail.fields);
  if (draft.status !== 'draft' || JSON.stringify(draft) !== JSON.stringify(expected)) {
    throw new Error('草稿与锁定来源不一致或已编辑，拒绝自动转换：' + draft.institutionId);
  }
  const sections = draft.sections.map(section => ({
    heading: section.heading,
    paragraphs: section.paragraphs.filter(paragraph => !paragraph.text.startsWith('[NEED:'))
      .map(paragraph => ({ text: paragraph.text, sourceIds: [...paragraph.sourceIds] })),
  }));
  const selfDescriptionSection = sections.find(section => section.heading === '服务线索与来源自述');
  if (!selfDescriptionSection || selfDescriptionSection.paragraphs.length !== 2) {
    throw new Error('来源自述段落结构已变化，拒绝自动转换：' + draft.institutionId);
  }
  selfDescriptionSection.heading = '服务类别与来源说明';
  const hasDescription = [detail.fields.intro, detail.fields.service_detail, detail.fields.service_team]
    .some(value => Boolean(value?.trim()));
  selfDescriptionSection.paragraphs[1] = sourceParagraph(hasDescription
    ? '原页另有机构自述，本文未独立核实其资质及服务质量，请查看原页。'
    : '本次快照未列示机构介绍或服务说明；本站不据此推断服务质量、资质或医疗能力。');
  const structured = structuredFieldsSection(detail);
  if (structured) sections.splice(sections.length - 1, 0, structured);
  if (sections.some(section => section.paragraphs.length === 0 ||
      section.paragraphs.some(paragraph => paragraph.sourceIds.length === 0))) {
    throw new Error('转换后的段落缺少来源：' + draft.institutionId);
  }
  const name = detail.fields.name.trim();
  return {
    ...draft,
    status: 'published',
    title: name + '：' + exportDate + ' 平台采集快照资料说明',
    summary: '依据全国养老服务信息平台 ' + exportDate + ' 导出数据整理的历史快照。采集记录时间为 ' +
      observedAt + '；机构当前在营、空床、服务与收费请向机构或主管部门核实。',
    authorLabel: options.byline.trim(),
    publishedAt,
    updatedAt: publishedAt,
    evidenceAsOf: observedAt,
    sections,
    sources: draft.sources.map(source => ({ ...source })),
  };
}

/** Refuse missing details, edited drafts, and duplicate IDs before producing candidates. */
export function planSnapshotPublication(
  drafts: readonly InstitutionArticle[], details: ReadonlyMap<string, McaCatalogCsvDetail>,
  options: SnapshotPublicationOptions,
): SnapshotPublicationPlan {
  const seen = new Set<string>();
  const candidates: InstitutionArticle[] = [];
  let sparseCount = 0;
  let staleCount = 0;
  const names = new Map<string, number>();
  for (const draft of drafts) {
    if (seen.has(draft.institutionId)) throw new Error('草稿机构 ID 重复：' + draft.institutionId);
    seen.add(draft.institutionId);
    const detail = details.get(draft.institutionId);
    if (!detail) throw new Error('缺少公开详情：' + draft.institutionId);
    const name = detail.fields.name.trim();
    names.set(name, (names.get(name) ?? 0) + 1);
    if (detail.fields.total_beds === null && detail.fields.fee_month_min === null &&
        detail.fields.fee_month_max === null) sparseCount++;
    if (detail.fields.status === 'stale') staleCount++;
    candidates.push(prepareSnapshotArticle(draft, detail, options));
  }
  const titles = new Set<string>();
  for (const candidate of candidates) {
    const detail = details.get(candidate.institutionId)!;
    const name = detail.fields.name.trim();
    if ((names.get(name) ?? 0) > 1) {
      const region = detail.fields.area.trim();
      candidate.title = name + '（' + (region || candidate.institutionId) + '）：' +
        options.exportDate + ' 平台采集快照资料说明';
    }
    if (titles.has(candidate.title)) {
      candidate.title = name + '（' + candidate.institutionId + '）：' +
        options.exportDate + ' 平台采集快照资料说明';
    }
    titles.add(candidate.title);
  }
  return { candidates, sparseCount, staleCount,
    duplicateTitleCount: [...names.values()].filter(count => count > 1).length };
}

/** Preview is confined to a new file directly inside the caller's output directory. */
export function writePreview(candidates: readonly InstitutionArticle[], filename: string, outputRoot: string): void {
  const root = path.resolve(outputRoot);
  const target = path.resolve(filename);
  if (path.dirname(target) !== root) throw new Error('只能写入指定的 output 预览目录。');
  if (existsSync(root) && (!lstatSync(root).isDirectory() || lstatSync(root).isSymbolicLink())) {
    throw new Error('预览目录不是普通目录。');
  }
  if (existsSync(target)) throw new Error('预览文件已存在，拒绝覆盖：' + target);
  mkdirSync(root, { recursive: true });
  writeFileSync(target, JSON.stringify(candidates, null, 2) + '\n', { encoding: 'utf8', flag: 'wx' });
}

function cli(): void {
  const args = process.argv.slice(2);
  const bylineIndex = args.indexOf('--byline');
  const dateIndex = args.indexOf('--published-at');
  if (bylineIndex < 0 || dateIndex < 0 || !args[bylineIndex + 1] || !args[dateIndex + 1] ||
      args.some((arg, index) => arg.startsWith('--') && !['--byline', '--published-at', '--write-preview'].includes(arg)) ||
      args.filter(arg => arg === '--byline').length !== 1 || args.filter(arg => arg === '--published-at').length !== 1) {
    throw new Error('用法：tsx scripts/prepare-mca-snapshot-articles.ts --byline <真实署名> --published-at YYYY-MM-DD [--write-preview]');
  }
  const manifest = mcaCatalogLoader.getManifest();
  const root = path.join(process.cwd(), 'content', 'institution-articles');
  const drafts: InstitutionArticle[] = [];
  const details = new Map<string, McaCatalogCsvDetail>();
  const existingArticleIds = new Set<string>();
  for (const entry of readdirSync(root, { withFileTypes: true })) {
    if (!entry.name.endsWith('.json')) continue;
    if (!entry.isFile() || entry.isSymbolicLink()) throw new Error('草稿文件类型不安全：' + entry.name);
    const draft = JSON.parse(readFileSync(path.join(root, entry.name), 'utf8')) as InstitutionArticle;
    if (!/^mca-csv-[A-Za-z0-9_-]+\.json$/.test(entry.name)) {
      if (draft.status === 'published' && mcaCatalogLoader.getCsvDetail(draft.institutionId)) {
        existingArticleIds.add(draft.institutionId);
      }
      continue;
    }
    const detail = mcaCatalogLoader.getCsvDetail(draft.institutionId);
    if (!detail) throw new Error('草稿缺少公开详情：' + entry.name);
    drafts.push(draft);
    details.set(draft.institutionId, detail);
  }
  if (drafts.some(draft => existingArticleIds.has(draft.institutionId)) ||
      drafts.length + existingArticleIds.size !== manifest.csvRowCount || details.size !== drafts.length) {
    throw new Error('草稿数、详情数与锁定 CSV 行数不符。');
  }
  const plan = planSnapshotPublication(drafts, details, {
    byline: args[bylineIndex + 1], publishedAt: args[dateIndex + 1], exportDate: manifest.csvExportDate,
  });
  console.log(JSON.stringify({ candidates: plan.candidates.length, preexistingPublished: existingArticleIds.size,
    sparse: plan.sparseCount, stale: plan.staleCount,
    duplicateTitleGroups: plan.duplicateTitleCount, mode: 'dry-run' }));
  if (!args.includes('--write-preview')) return;
  const outputRoot = path.join(process.cwd(), 'output');
  const filename = path.join(outputRoot, 'mca-snapshot-article-candidates-' + args[dateIndex + 1] + '.json');
  writePreview(plan.candidates, filename, outputRoot);
  console.log(JSON.stringify({ preview: filename, publicationStateChanged: false }));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) cli();
