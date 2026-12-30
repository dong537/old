import React from 'react';
import Link from 'next/link';
import { InstitutionCitationPanel } from './InstitutionCitationPanel';
import { mcaPublicDetailHref } from '@/lib/mca-public-ui';
import { DetailCompareActions } from './McaCompareControls';
import type { McaPreviewResolved, McaPreviewSubServiceDto } from '@/lib/mca-preview-dto';
import type { McaPublicDetailRecord, McaPublicIndexRecord, McaPublicManifest } from '@/lib/mca-public-types';
import { mapMcaPublicDetailDisplay, type McaPublicDetailDisplayDto } from '@/lib/mca-public-detail-display';
import { mapMcaCatalogDisplay, type McaCatalogDisplayDto } from '@/lib/mca-catalog-display';
import type { McaCatalogCsvDetail, McaCatalogIndexRecord, McaCatalogManifest } from '@/lib/mca-catalog-types';
import { sitePath } from '@/lib/site-path';
import { correctionFormHref } from '@/lib/correction-channel';
import { McaBreadcrumbDirectoryLink, McaDetailReturnLink } from './McaDetailReturnLink';
import { editorialArticleHref, listPublishedEditorialArticlesForInstitution } from '@/lib/editorial-content';
import { portalBreadcrumbSchema, portalCanonical } from '@/lib/portal-seo';
import { serializeJsonLd } from '@/lib/site-structured-data';

function valueText<T>(field: McaPreviewResolved<T>, format: (value: T) => string): string {
  if (field.state === 'conflict') return '多次观察值冲突，待核对';
  if (field.value === null) return '采集快照未提供';
  return format(field.value);
}

function numberText(value: number): string { return value.toLocaleString('zh-CN') + ' 个'; }
function moneyRange(range: [number, number], unit: string): string {
  return range[0].toLocaleString('zh-CN') + '–' + range[1].toLocaleString('zh-CN') + ' ' + unit;
}

function FieldRow<T>({ label, field, format }: { label: string; field: McaPreviewResolved<T>; format: (value: T) => string }) {
  return <div className="grid min-w-0 gap-1 border-b border-hair py-3 last:border-0 sm:grid-cols-[10rem_minmax(0,1fr)] sm:gap-5">
    <dt className="text-sm text-body">{label}</dt>
    <dd className={'m-0 min-w-0 whitespace-pre-wrap break-words text-sm font-medium leading-6 ' + (field.state === 'conflict' ? 'text-caution' : 'text-ink')}>{valueText(field, format)}</dd>
  </div>;
}

function FeeRow({ item }: { item: McaPublicDetailDisplayDto['monthlyFees'][number] }) {
  return <div className="grid min-w-0 gap-1 border-b border-hair py-3 last:border-0 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-5">
    <dt className="text-sm text-body">{item.label}</dt>
    <dd className="m-0 min-w-0 text-sm">
      <strong className={'font-semibold tabular-nums ' + (item.range.state === 'conflict' ? 'text-caution' : 'text-ink')}>{valueText(item.range, range => moneyRange(range, '元/月'))}</strong>
      {item.range.value?.includes(0) && <span className="ml-2 text-xs text-caution">原值为 0，不代表免费</span>}
      {item.description.state !== 'missing' && <p className={'mb-0 mt-1 whitespace-pre-wrap break-words text-xs leading-5 ' + (item.description.state === 'conflict' ? 'text-caution' : 'text-sub')}>{valueText(item.description, String)}</p>}
    </dd>
  </div>;
}

function ChargeRows({ charges, unit = '' }: { charges: McaPreviewResolved<{ id: string | null; name: string | null; description: string | null; standard: string | null }[]>; unit?: string }) {
  if (charges.state === 'conflict') return <p className="text-sm text-caution">分项收费多次观察值冲突，待核对官网原页。</p>;
  if (charges.value === null) return <p className="text-sm text-sub">采集快照未提供分项收费。</p>;
  if (charges.value.length === 0) return <p className="text-sm text-sub">来源记录 0 项分项收费。</p>;
  return <dl className="mb-0 mt-3 divide-y divide-hair border-y border-hair">
    {charges.value.map((item, index) => <div key={item.id ?? index} className="mca-charge-row">
      <dt className="font-medium">{item.name ?? '未提供项目名称'}</dt>
      <dd className="m-0 min-w-0 whitespace-pre-wrap break-words text-body">{item.description ?? '未提供项目说明'}</dd>
      <dd className="m-0 min-w-0 whitespace-pre-wrap break-words font-semibold tabular-nums">{item.standard ?? '未提供收费标准'}{unit}</dd>
    </div>)}
  </dl>;
}

function hasSubService(data: McaPreviewSubServiceDto): boolean {
  return data.beds.state !== 'missing' || data.nursingBeds.state !== 'missing' ||
    data.fee.state !== 'missing' || data.project.state !== 'missing' || data.charges.state !== 'missing';
}

function SubServiceBlock({ title, data }: { title: string; data: McaPreviewSubServiceDto }) {
  if (!hasSubService(data)) return null;
  return <div className="border-t border-hair py-5 first:border-0 first:pt-0">
    <h3 className="m-0 text-base font-semibold">{title}</h3>
    <dl className="mb-0 mt-2">
      {data.beds.state !== 'missing' && <FieldRow label="床位数" field={data.beds} format={numberText} />}
      {data.nursingBeds.state !== 'missing' && <FieldRow label="护理型床位" field={data.nursingBeds} format={numberText} />}
      {data.fee.state !== 'missing' && <FieldRow label={'费用（' + data.unit + '）'} field={data.fee} format={range => moneyRange(range, data.unit)} />}
      {data.fee.value?.includes(0) && <p className="mb-0 mt-1 text-xs text-caution">原值为 0，不代表免费。</p>}
      {data.project.state !== 'missing' && <FieldRow label="服务项目" field={data.project} format={String} />}
    </dl>
    {data.charges.state !== 'missing' && <ChargeRows charges={data.charges} />}
  </div>;
}

const navItems = [
  { id: 'mca-public-fees', label: '收费标准' },
  { id: 'mca-public-basic', label: '基本信息' },
  { id: 'mca-public-service', label: '服务内容' },
  { id: 'mca-public-facilities', label: '设施条件' },
  { id: 'mca-public-source', label: '数据来源' },
  { id: 'mca-public-contact', label: '联系方式' },
] as const;

const institutionDirectory = { name: '养老机构', path: '/quanguo/pingtai/' };
const detailBreadcrumbLabel = '机构详情';
const historicalSnapshotNote = '历史快照不代表当前在营、空床或最新报价。';

export function McaPublicDetailView({ record, detail, manifest }: {
  record: McaPublicIndexRecord; detail: McaPublicDetailRecord; manifest: McaPublicManifest;
}) {
  const hasNamedOrganization = Boolean(record.name?.trim()) && !record.conflictFields.includes('name');
  return <McaDetailContent dto={mapMcaPublicDetailDisplay(record, detail, manifest)} hasNamedOrganization={hasNamedOrganization} />;
}

export function McaCatalogDetailView({ record, detail, manifest }: {
  record: McaCatalogIndexRecord; detail: McaCatalogCsvDetail; manifest: McaCatalogManifest;
}) {
  return <McaDetailContent dto={mapMcaCatalogDisplay(record, detail, manifest)} hasNamedOrganization={Boolean(detail.fields.name.trim())} />;
}

function McaDetailContent({ dto, hasNamedOrganization }: {
  dto: McaPublicDetailDisplayDto | McaCatalogDisplayDto;
  hasNamedOrganization: boolean;
}) {
  const { overview, capacity, source } = dto;
  const relatedArticles = listPublishedEditorialArticlesForInstitution(source.mcaId);
  const csvSource = 'sourceKind' in source ? source : null;
  const observedSource = 'sourceKind' in source ? null : source;
  const monthlyTotal = dto.monthlyFees.find(item => item.code === '04')?.range;
  const feeRange = monthlyTotal?.state === 'observed' ? monthlyTotal.value : null;
  const hasMonthlyPrice = !!feeRange && feeRange[0] > 0;
  const monthlyPriceText = monthlyTotal ? valueText(monthlyTotal, range => moneyRange(range, '元/月')) : '采集快照未提供';
  const category = dto.serviceFields.find(item => item.label === '平台列示服务类别')?.field;
  const services = category?.state === 'observed' && category.value
    ? [...new Set(category.value.split(/[、，,；;]/).map(value => value.trim()).filter(Boolean))].slice(0, 3)
    : [];
  const sourceDateValue = csvSource
    ? csvSource.csvUpdatedAtLocal.slice(0, 10)
    : observedSource?.detailObservedAtUtc.earliest.slice(0, 10) ?? '原文未说明';
  const sourceDate = sourceDateValue === '原文未说明' ? sourceDateValue : sourceDateValue + '（资料快照日期）';

  const nav = [navItems[0], navItems[1], navItems[2], navItems[3], ...(dto.hasSubServices ? [{ id: 'mca-public-subservices', label: '其他服务' }] : []), navItems[4], ...(relatedArticles.length > 0 ? [{ id: 'mca-public-articles', label: '相关文章' }] : []), navItems[5]];
  const institutionPath = mcaPublicDetailHref(source.mcaId);
  const institutionUrl = portalCanonical(institutionPath);
  const pageId = institutionUrl + '#webpage';
  const breadcrumbId = institutionUrl + '#breadcrumb';
  const organizationId = institutionUrl + '#organization';
  const institutionSchema = {
    '@type': 'Organization',
    '@id': organizationId,
    name: dto.name,
    mainEntityOfPage: { '@id': pageId },
    ...(overview.address.state === 'observed' && overview.address.value ? { address: { '@type': 'PostalAddress', streetAddress: overview.address.value } } : {}),
  };
  const structuredData = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'WebPage',
        '@id': pageId,
        url: institutionUrl,
        name: dto.name,
        description: historicalSnapshotNote,
        inLanguage: 'zh-CN',
        isPartOf: { '@id': portalCanonical('/') + '#website' },
        isBasedOn: source.sourcePage,
        breadcrumb: { '@id': breadcrumbId },
        ...(hasNamedOrganization ? { mainEntity: { '@id': organizationId } } : {}),
      },
      {
        '@id': breadcrumbId,
        ...portalBreadcrumbSchema([{ name: '首页', path: '/' }, institutionDirectory, { name: detailBreadcrumbLabel, path: institutionPath }]),
      },
      ...(hasNamedOrganization ? [institutionSchema] : []),
    ],
  };

  return <div className="institution-detail-page institution-detail-page--mca">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(structuredData) }} />
    <div className="detail-breadcrumb-band"><div className="detail-shell">
      <nav aria-label="返回查询" className="detail-breadcrumb">
        <a href={sitePath('/')}>首页</a><span>›</span><React.Suspense fallback={<a href={sitePath(institutionDirectory.path)}>{institutionDirectory.name}</a>}><McaBreadcrumbDirectoryLink /></React.Suspense><span>›</span><strong>{detailBreadcrumbLabel}</strong><span className="detail-breadcrumb-separator">｜</span>
        <React.Suspense fallback={<a href={sitePath('/quanguo/pingtai/')}>返回机构目录</a>}><McaDetailReturnLink /></React.Suspense>
      </nav>
    </div></div>
    <div className="detail-hero-band">
      <div className="detail-shell">
        <header id="mca-public-overview" className="detail-hero">
          <div className="detail-hero-copy">
            <p className="detail-kicker">全国养老机构资料 · 历史公开快照</p>
            <h1 className="mb-0 mt-2 break-words text-[clamp(1.6rem,3.2vw,2.25rem)] font-bold leading-tight text-ink">{dto.name}</h1>
            <p className="detail-location">{valueText(overview.region, value => value.replaceAll('/', ' / '))}{overview.facilityType.state === 'observed' && <> · {overview.facilityType.value}</>}</p>
            <p className="detail-address"><strong>详细地址：</strong>{valueText(overview.address, String)}</p>
          </div>
          <section aria-label="月费、服务和来源摘要" className="detail-hero-summary">
            <div data-overview-item="fees" className="detail-summary-primary">
              <h2 className="m-0 text-sm font-semibold">月总费用 · 历史快照</h2>
              <strong className={'mt-1 block break-words font-semibold tabular-nums ' + (hasMonthlyPrice ? 'detail-price' : 'text-sm text-body')}>{monthlyPriceText}</strong>
              {feeRange?.includes(0) && <p className="m-0 mt-1 text-xs text-caution">含来源原值 0，不代表免费。</p>}
              <a href="#mca-public-fees" className="underlink inline-flex min-h-11 items-center text-sm">查看收费标准</a>
            </div>
            <div data-overview-item="services" className="detail-summary-item">
              <h2 className="m-0 text-sm font-semibold">平台列示服务</h2>
              <p className="mb-0 mt-1 break-words text-sm leading-6 text-body">{services.length ? services.join('、') : category?.state === 'conflict' ? '服务资料有冲突，请核对' : '采集快照未提供服务类别'}</p>
              <a href="#mca-public-service" className="underlink inline-flex min-h-11 items-center text-sm">查看服务内容</a>
            </div>
            <div role="group" aria-label="对比与咨询" className="detail-hero-actions">
              <React.Suspense fallback={null}><DetailCompareActions pick={{ id: source.mcaId, name: dto.name, source: csvSource ? 'csv' : 'observed', detailPath: institutionPath, observedAt: csvSource?.csvUpdatedAtLocal ?? observedSource?.detailObservedAtUtc.latest ?? null }} /></React.Suspense>
              <a href="#mca-public-contact" className="detail-contact-link">查看机构咨询方式</a>
            </div>
            <div data-overview-item="source" className="detail-summary-source">
              <h2 className="m-0 text-sm font-semibold">资料来源与日期</h2>
              <p className="mb-0 mt-1 break-words text-sm leading-6 text-body">全国养老服务信息平台 · <time dateTime={sourceDateValue === '原文未说明' ? undefined : sourceDateValue}>{sourceDate}</time></p>
              <div className="flex flex-wrap gap-x-3">
                <a href="#mca-public-source" className="underlink inline-flex min-h-11 items-center text-sm">查看资料来源</a>
                <a href={source.sourcePage} target="_blank" rel="noopener noreferrer" className="underlink inline-flex min-h-11 items-center text-sm">打开原始来源 ↗</a>
              </div>
            </div>
          </section>
          <p className="mb-0 mt-3 text-xs leading-5 text-sub">{historicalSnapshotNote}</p>
          <dl aria-label="机构关键事实" className="detail-key-facts">
            <div className="min-w-0"><dt className="text-sub">设施类型</dt><dd className="m-0 mt-1 break-words font-medium">{valueText(overview.facilityType, String)}</dd></div>
            <div className="min-w-0"><dt className="text-sub">平台列示床位</dt><dd className="m-0 mt-1 font-semibold tabular-nums">{valueText(capacity.total, numberText)}</dd></div>
            <div className="min-w-0"><dt className="text-sub">机构面积</dt><dd className="m-0 mt-1 font-medium tabular-nums">{valueText(dto.areaSqm, value => value.toLocaleString('zh-CN') + ' ㎡')}</dd></div>
            <div className="min-w-0"><dt className="text-sub">联系电话</dt><dd className="m-0 mt-1 break-all font-medium">{overview.contactHref ? <a href={overview.contactHref}>{valueText(overview.contactPhone, String)}</a> : valueText(overview.contactPhone, String)}</dd></div>
          </dl>
        </header>
      </div>
    </div>

    {observedSource && observedSource.conflictLabels.length > 0 && <div role="alert" className="border-b border-caution-line bg-caution-bg"><div className="container-site py-3 text-sm text-caution">索引字段观察冲突：{observedSource.conflictLabels.join('、')}。请到官网核对，本页不替来源选定冲突值。</div></div>}
    <nav aria-label="机构详情章节" className="detail-section-nav">
      <div className="detail-shell">
        {nav.map(item => <a key={item.id} href={'#' + item.id}>{item.label}</a>)}
      </div>
    </nav>

    <div className="detail-shell detail-content-grid">
      <section aria-label="机构资料正文" className="detail-sections">
        <section id="mca-public-fees" className="detail-section">
          <h2>收费标准</h2>
          <p className="mb-0 mt-1 text-xs leading-5 text-sub">床位为平台列示数量，不等于当前空床；收费为历史快照，不是本站报价。</p>
          <dl className="mb-0 mt-5 grid grid-cols-2 gap-x-5 gap-y-3 border-y border-hair py-4 sm:grid-cols-4">
            {[{ label: '总床位', field: capacity.total }, { label: '护理型床位', field: capacity.nursing }, { label: '日托床位', field: capacity.dayCare }, { label: '全托床位', field: capacity.fullCare }].map(item => <div key={item.label} className="min-w-0"><dt className="text-xs text-body">{item.label}</dt><dd className={'m-0 mt-1 break-words text-base font-semibold tabular-nums ' + (item.field.state === 'conflict' ? 'text-caution' : 'text-ink')}>{valueText(item.field, numberText)}</dd></div>)}
          </dl>
          <h3 className="mb-0 mt-5 text-base font-semibold">月费用</h3>
          <dl className="mb-0 mt-2 border-t border-hair">{dto.monthlyFees.map(item => <FeeRow key={item.code} item={item} />)}</dl>
          <h3 className="mb-0 mt-6 text-base font-semibold">分项收费</h3>
          <ChargeRows charges={dto.charges} />
        </section>

        <section id="mca-public-basic" className="detail-section">
          <h2>基本信息</h2>
          <p className="mb-0 mt-4 whitespace-pre-wrap break-words text-[15px] leading-7">{valueText(dto.introduction, String)}</p>
          <dl className="mb-0 mt-4 border-t border-hair">
            {'foundDate' in dto && <FieldRow label="平台列示日期（原值）" field={dto.foundDate} format={String} />}
            <FieldRow label="机构面积" field={dto.areaSqm} format={value => value.toLocaleString('zh-CN') + ' ㎡'} />
            <FieldRow label="功能定位" field={overview.functionPositioning} format={String} />
            <FieldRow label="平台标签原文（资格未核）" field={overview.tags} format={value => value.length ? value.join('、') : '来源记录 0 项'} />
          </dl>
        </section>

        <section id="mca-public-service" className="detail-section">
          <h2>服务内容</h2>
          <p className="mb-0 mt-1 text-xs text-sub">来源缺项不代表机构不提供相应服务。</p>
          <dl className="mb-0 mt-4 border-t border-hair">{dto.serviceFields.map(item => <FieldRow key={item.label} label={item.label} field={item.field} format={String} />)}</dl>
        </section>

        <section id="mca-public-facilities" className="detail-section">
          <h2>设施条件</h2>
          <p className="detail-section-note">仅展示来源明确列示的面积、床位与相关标签；来源没有独立设施清单时不作推断。</p>
          <dl className="detail-facility-grid">
            <FieldRow label="机构面积" field={dto.areaSqm} format={value => value.toLocaleString('zh-CN') + ' ㎡'} />
            <FieldRow label="平台列示床位" field={capacity.total} format={numberText} />
            <FieldRow label="护理型床位" field={capacity.nursing} format={numberText} />
            <FieldRow label="设施与相关标签" field={overview.tags} format={value => value.length ? value.join('、') : '来源记录 0 项'} />
          </dl>
        </section>

        {dto.hasSubServices && <section id="mca-public-subservices" className="detail-section">
          <h2 className="m-0 text-xl font-semibold">其他服务类型</h2>
          <p className="mb-0 mt-1 text-xs leading-5 text-sub">喘息、日托、上门和能力评估是独立服务；床位与费用不并入机构养老。</p>
          <div className="mt-4"><SubServiceBlock title="喘息服务" data={dto.subServices.respite} /><SubServiceBlock title="日托服务" data={dto.subServices.dayCare} /><SubServiceBlock title="上门服务" data={dto.subServices.homeVisit} />
            {(dto.subServices.assessment.home.state !== 'missing' || dto.subServices.assessment.site.state !== 'missing') && <div className="border-t border-hair py-5">
              <h3 className="m-0 text-base font-semibold">能力评估</h3>
              <dl className="mb-0 mt-2"><FieldRow label="上门评估费（元）" field={dto.subServices.assessment.home} format={value => value.toLocaleString('zh-CN')} /><FieldRow label="站点评估费（元）" field={dto.subServices.assessment.site} format={value => value.toLocaleString('zh-CN')} /></dl>
              {(dto.subServices.assessment.home.value === 0 || dto.subServices.assessment.site.value === 0) && <p className="mb-0 mt-1 text-xs text-caution">原值为 0，不代表免费。</p>}
            </div>}
          </div>
        </section>}

        <section id="mca-public-source" className="detail-section">
          <h2>数据来源</h2>
          <InstitutionCitationPanel citation={{ name: dto.name, sourceName: '全国养老服务信息平台', sourceDate,
            detailPath: sitePath(mcaPublicDetailHref(source.mcaId)),
          }} />
          <p className="mb-0 mt-3 text-sm text-body">原始来源：<a href={source.sourcePage} target="_blank" rel="noopener noreferrer">全国养老服务信息平台机构资料 ↗</a></p>
          <p className="mb-0 mt-2 text-sm leading-6 text-body">发现资料有误？<a href={correctionFormHref({ institutionName: dto.name, recordId: source.mcaId, pageUrl: sitePath(mcaPublicDetailHref(source.mcaId)) })} className="underlink">填写资料纠错表单 →</a>。机构名称和本页地址会自动带入，无需注册或登录。</p>
          <p className="mb-0 mt-4 text-sm text-caution">资料日期用于判断时效性；快照不代表实时在营、实时空床或最新报价，请联系机构并核对原始来源。</p>
          <p className="mb-0 mt-3 text-sm"><a href={sitePath('/rules/#sources')} className="underlink">查看本站来源与核验方法 →</a></p>
        </section>
        {relatedArticles.length > 0 && <section id="mca-public-articles" className="detail-section">
          <h2>相关文章</h2>
          <ul className="mb-0 mt-3 list-none border-t border-hair p-0">
            {relatedArticles.map(article => <li key={article.id} className="border-b border-hair py-3">
              <Link href={editorialArticleHref(article.slug)} className="font-medium text-brand-dark hover:underline">{article.title}</Link>
              <p className="mb-0 mt-1 text-sm leading-6 text-body">{article.summary}</p>
            </li>)}
          </ul>
        </section>}
      </section>
      <aside aria-label="机构联系与核对" className="detail-contact-aside">
        <section id="mca-public-contact" className="detail-contact-panel">
          <h2>联系方式与核对</h2>
          <dl className="mb-0 mt-3 border-t border-hair">
            <div className="border-b border-hair py-3"><dt className="text-sm text-body">联系人</dt><dd className="m-0 mt-1 break-words text-sm font-medium">{valueText(overview.contactName, String)}</dd></div>
            <div className="border-b border-hair py-3"><dt className="text-sm text-body">联系电话</dt><dd className="m-0 mt-1 break-all text-sm font-medium">{overview.contactHref ? <a href={overview.contactHref}>{valueText(overview.contactPhone, String)}</a> : valueText(overview.contactPhone, String)}</dd></div>
          </dl>
          <p className="mb-0 mt-3 text-xs leading-5 text-sub">联系方式来自来源快照；联系前请核对。</p>
          <p className="mb-0 mt-2 text-xs leading-5 text-sub">{dto.evaluationSummary}</p>
        </section>
      </aside>
    </div>
  </div>;
}
