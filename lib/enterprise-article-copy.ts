import type { QccNationalDetailRecord, QccNationalSourceFile } from './qcc-national-types';
import type { EnterpriseArticle, EnterpriseArticleSection } from './enterprise-article-types';

export const ENTERPRISE_ARTICLE_PUBLISHED_AT = '2026-11-30';
const creditCharacters = '0123456789ABCDEFGHJKLMNPQRTUWXY';
const creditWeights = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28];

export function isValidEnterpriseCreditCode(value: unknown): value is string {
  if (typeof value !== 'string' || !/^[0-9A-HJ-NPQRTUWXY]{18}$/.test(value) || /^0{18}$/.test(value)) return false;
  const sum = creditWeights.reduce((total, weight, at) => total + creditCharacters.indexOf(value[at]) * weight, 0);
  return value[17] === creditCharacters[(31 - sum % 31) % 31];
}

export interface EnterpriseArticleContext {
  source: QccNationalSourceFile;
  sourceSnapshotId: string;
  exportedAt: string;
  publishedAt?: string;
}

function fact(value: string | null, label: string): string {
  return value === null ? `${label}未提供` : `${label}记录为“${value}”`;
}

/** Content uses only the reviewed normalized projection; sourceFields (including AI profiles) are never read. */
export function buildEnterpriseArticle(record: QccNationalDetailRecord, context: EnterpriseArticleContext): EnterpriseArticle {
  if (record.codeValidity !== 'valid' || !isValidEnterpriseCreditCode(record.creditCode)) {
    throw new Error(`文章主体统一社会信用代码无效：${record.id}`);
  }
  if (record.sourceId !== context.source.id || !Number.isSafeInteger(record.rowNumber) || record.rowNumber < 3 ||
    record.rowNumber > context.source.rowCount + 2 || !/^qcc-n-[0-9a-f]{20}$/.test(record.id) ||
    !record.name || !record.province || !record.city || !context.sourceSnapshotId ||
    !/^\d{4}-\d{2}-\d{2}$/.test(context.exportedAt)) throw new Error(`文章来源定位无效：${record.id}`);
  const normalizedFields = ['district', 'subjectType', 'registrationStatus', 'legalRepresentative', 'establishedAt',
    'registeredCapital', 'businessTerm', 'insuredPersons', 'insuredYear', 'nationalIndustry', 'address',
    'businessScope', 'formerName'] as const;
  for (const key of normalizedFields) {
    if (record[key] !== null && (typeof record[key] !== 'string' || record[key] === '')) {
      throw new Error(`文章来源字段类型无效：${record.id}/${key}`);
    }
  }
  const publishedAt = context.publishedAt ?? ENTERPRISE_ARTICLE_PUBLISHED_AT;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(publishedAt) || publishedAt < context.exportedAt) throw new Error('文章整理日期无效。');
  const status = record.registrationStatus === null ? '登记状态未提供' : `登记状态为“${record.registrationStatus}”`;
  const identity = [`${record.name}的统一社会信用代码为${record.creditCode}。${fact(record.subjectType, '主体类型')}，${status}。`];
  if (record.registrationStatus && /注销|吊销|撤销|停业|清算/.test(record.registrationStatus)) {
    identity.push(`注意：本快照标记该主体为“${record.registrationStatus}”。请先核实当前登记情况，不能将本条记录作为仍在营业或可以办理入住的依据。`);
  }
  const sections: EnterpriseArticleSection[] = [
    { heading: '登记身份与状态', paragraphs: identity },
    { heading: '成立、资本与期限', paragraphs: [
      `${fact(record.establishedAt, '成立日期')}；${fact(record.registeredCapital, '注册资本')}；${fact(record.businessTerm, '营业期限')}；${fact(record.legalRepresentative, '法定代表人')}。`,
      '注册资本属于登记信息，不能据此判断实际投入、经营实力或服务质量。',
    ] },
    { heading: '登记地区与地址', paragraphs: [
      `本条记录归属${record.province} · ${record.city}，${fact(record.district, '区县')}。${fact(record.address, '注册地址')}。登记地址不代表已经核实的养老服务场所。`,
    ] },
    { heading: '行业与经营范围', paragraphs: [
      `${fact(record.nationalIndustry, '国标行业')}。行业分类和经营范围用于理解登记事项，不能据此确认具体服务项目已经开展或已取得所需许可。`,
      record.businessScope === null ? '本快照未提供经营范围。' : `经营范围原文：${record.businessScope}`,
    ] },
    { heading: '参保记录', paragraphs: [
      `${fact(record.insuredPersons, '参保人数')}；${fact(record.insuredYear, '参保人数所属年报')}。` +
        (record.insuredPersons === '0' ? '其中“0”是该快照的记录值，不能直接推断为没有员工。' : ''),
      '参保人数不等于护理人员或实际在岗人数；年报年份也不代表当前人员情况。',
    ] },
  ];
  if (record.formerName !== null) sections.push({ heading: '曾用名', paragraphs: [`曾用名原文：${record.formerName}`] });
  const missing = [
    ['subjectType', '主体类型'], ['registrationStatus', '登记状态'], ['establishedAt', '成立日期'],
    ['registeredCapital', '注册资本'], ['businessTerm', '营业期限'], ['legalRepresentative', '法定代表人'],
    ['district', '区县'], ['address', '注册地址'], ['nationalIndustry', '国标行业'],
    ['businessScope', '经营范围'], ['insuredPersons', '参保人数'], ['insuredYear', '参保人数所属年报'],
  ].filter(([key]) => record[key as keyof QccNationalDetailRecord] === null).map(([, label]) => label);
  sections.push({ heading: '资料来源与核验边界', paragraphs: [
    `本文由本站资料整理，依据企查查登记资料导出文件《${context.source.filename}》第${record.rowNumber}行编写。资料快照日期为${context.exportedAt}，文章整理日期为${publishedAt}；这些资料不是实时登记查询。`,
    missing.length ? `本条快照未提供以下字段：${missing.join('、')}。未提供不等于不存在，也不能按零值理解。` : '本文所列登记字段在本条快照中均有记录，但不代表已核实当前状态。',
    '本快照未提供当前备案、服务资质及机构运营关系的核验材料。不能仅凭企业名称、行业或经营范围，将登记主体认定为养老机构或实际运营方。本文不包含实地走访、服务评测、专家审核或医疗建议；如需选择服务，请另行核对当前登记、备案与许可、实际服务场所及合同相对方。',
  ] });
  return {
    id: record.id, name: record.name, creditCode: record.creditCode,
    province: record.province, city: record.city, district: record.district,
    registrationStatus: record.registrationStatus,
    title: `${record.name}登记资料：登记状态、经营范围与来源核验`,
    summary: `${record.name}的登记地区为${record.province} · ${record.city}，${status}。本文整理${context.exportedAt}登记资料快照中的主体类型、成立与资本、登记地址、经营范围和参保记录，并说明资料缺项及核验边界。`,
    authorLabel: '本站资料整理', publishedAt, updatedAt: publishedAt, evidenceAsOf: context.exportedAt,
    sections, source: { sourceId: context.source.id, filename: context.source.filename, sha256: context.source.sha256, rowNumber: record.rowNumber },
    sourceSnapshotId: context.sourceSnapshotId,
  };
}

export function isEnterpriseArticle(value: unknown): value is EnterpriseArticle {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false;
  const article = value as Record<string, unknown>;
  const keys = ['id', 'name', 'creditCode', 'province', 'city', 'district', 'registrationStatus', 'title', 'summary',
    'authorLabel', 'publishedAt', 'updatedAt', 'evidenceAsOf', 'sections', 'source', 'sourceSnapshotId'];
  if (Object.keys(article).length !== keys.length || keys.some(key => !Object.hasOwn(article, key)) ||
    !/^qcc-n-[0-9a-f]{20}$/.test(String(article.id)) || !isValidEnterpriseCreditCode(article.creditCode) ||
    article.authorLabel !== '本站资料整理') return false;
  if (['name', 'province', 'city', 'title', 'summary', 'sourceSnapshotId'].some(key => typeof article[key] !== 'string' || !article[key])) return false;
  if (['district', 'registrationStatus'].some(key => article[key] !== null && typeof article[key] !== 'string')) return false;
  if (['publishedAt', 'updatedAt', 'evidenceAsOf'].some(key => typeof article[key] !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(article[key] as string))) return false;
  if (!Array.isArray(article.sections) || article.sections.length < 6 || !article.sections.every(section =>
    section !== null && typeof section === 'object' && !Array.isArray(section) && Object.keys(section).length === 2 &&
    typeof section.heading === 'string' && section.heading.length > 0 && Array.isArray(section.paragraphs) && section.paragraphs.length > 0 &&
    section.paragraphs.every((paragraph: unknown) => typeof paragraph === 'string' && paragraph.length > 0))) return false;
  const source = article.source as Record<string, unknown> | null;
  return source !== null && typeof source === 'object' && !Array.isArray(source) && Object.keys(source).length === 4 &&
    typeof source.sourceId === 'string' && /^qcc-source-[0-9a-f]{16}$/.test(source.sourceId) &&
    typeof source.filename === 'string' && source.filename.endsWith('.xlsx') && !/[\\/]/.test(source.filename) &&
    typeof source.sha256 === 'string' && /^[0-9a-f]{64}$/.test(source.sha256) &&
    Number.isSafeInteger(source.rowNumber) && (source.rowNumber as number) >= 3;
}
