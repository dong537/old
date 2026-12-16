import type { DetailFact, PublicInstitutionDetailDto } from '@/lib/institution-detail-dto';
import { sitePath } from '@/lib/site-path';
import { InstitutionServiceIcon, type InstitutionServiceIconKind } from '@/components/InstitutionServiceIcon';

function valueText<T>(field: DetailFact<T>, format: (value: T) => string): string {
  if (field.availability === 'recorded' && field.value !== null) return format(field.value);
  return field.availability === 'source_not_covered' ? '来源表未涵盖此项' : '本来源未提供';
}

function covered(field: DetailFact<unknown>): boolean {
  return field.availability !== 'source_not_covered';
}

function SectionHeading({ children, accent = false }: { children: React.ReactNode; accent?: boolean }) {
  return <h2 className={'m-0 text-[19px] text-ink lg:text-[22px] ' + (accent
    ? 'border-l-[3px] border-brand pl-3 font-semibold' : 'font-normal')}>{children}</h2>;
}

export function PublicInstitutionHero({ dto, sourceLabel, sourceTitle, sourceDate, sourceHref, sourceLinkLabel = '打开来源原文', sourceLink, returnHref, returnLabel = '返回目录', returnLink, contactPhoneNode, addressNode, children }: {
  dto: PublicInstitutionDetailDto;
  sourceLabel: string;
  sourceTitle: string;
  sourceDate: string | null;
  sourceHref?: string;
  sourceLinkLabel?: string;
  sourceLink?: React.ReactNode;
  returnHref: string;
  returnLabel?: string;
  returnLink?: React.ReactNode;
  contactPhoneNode?: React.ReactNode;
  addressNode?: React.ReactNode;
  children?: React.ReactNode;
}) {
  const profile = dto.profile;
  return <section id="overview" tabIndex={-1} className="detail-overview">
    <div className="detail-overview-inner">
      <h1 className="detail-title">{dto.name}</h1>
      <div className="detail-source-line"><strong>{sourceLabel}</strong><span>{sourceTitle} · 资料截至 {sourceDate ?? '原文未说明'}</span></div>
      {[profile.facilityType, profile.starLevel, profile.subsidyStatus, profile.tags].some(covered) && <div className="detail-overview-tags">
        {covered(profile.facilityType) && <span>设施类型：{valueText(profile.facilityType, String)}</span>}
        {covered(profile.starLevel) && <span>机构星级：{valueText(profile.starLevel, String)}</span>}
        {covered(profile.subsidyStatus) && <span>养老消费补贴：{valueText(profile.subsidyStatus, String)}</span>}
        {covered(profile.tags) && (profile.tags.availability === 'recorded'
          ? profile.tags.value?.length
            ? profile.tags.value.map(tag => <span key={tag}>{tag}</span>)
            : <span>机构标签：来源记录 0 项</span>
          : <span>机构标签：{valueText(profile.tags, String)}</span>)}
      </div>}
      {covered(profile.functionPositioning) && <p className="detail-function-positioning">功能定位：{valueText(profile.functionPositioning, String)}</p>}
      <dl className="detail-key-facts">
        {covered(dto.reviews.count) && <div><dt>评价</dt><dd>{dto.reviews.count.availability === 'recorded' && dto.reviews.count.value !== null ? dto.reviews.count.value.toLocaleString('zh-CN') + ' 条（来源记录）' : '评价未提供'}</dd></div>}
        {covered(dto.reviews.score) && <div><dt>评分</dt><dd>{valueText(dto.reviews.score, value => value.toLocaleString('zh-CN'))}</dd></div>}
        {covered(profile.areaSqm) && <div><dt>{profile.areaSqm.label}</dt><dd>{valueText(profile.areaSqm, value => value.toLocaleString('zh-CN') + ' ㎡')}</dd></div>}
        {covered(profile.contactName) && <div><dt>联系人</dt><dd>{valueText(profile.contactName, String)}</dd></div>}
        {covered(profile.contactPhone) && <div><dt>联系电话</dt><dd>{contactPhoneNode ?? valueText(profile.contactPhone, String)}</dd></div>}
        <div><dt>详细地址</dt><dd>{addressNode ?? valueText(dto.address, String)}</dd></div>
      </dl>
      {children && <div className="detail-overview-note">{children}</div>}
      {covered(profile.photos) && (profile.photos.availability === 'recorded' && profile.photos.value?.length
        ? <ul aria-label="机构照片" className="detail-photos">{profile.photos.value.map((photo, index) => <li key={photo.url + index}><img src={photo.url} alt={photo.alt} loading="lazy" /><p>{photo.alt}</p></li>)}</ul>
        : <div aria-label="机构照片" className="detail-photo-empty">机构照片：{profile.photos.availability === 'recorded' ? '来源记录 0 张' : valueText(profile.photos, String)}</div>)}
      <div className="detail-overview-actions">
        {sourceHref && <a href={sourceHref} target="_blank" rel="noopener noreferrer">{sourceLinkLabel} ↗</a>}
        {sourceLink}
        {returnLink ?? <a href={sitePath(returnHref)}>← {returnLabel}</a>}
      </div>
    </div>
  </section>;
}

export function PublicInstitutionBottomNav({ name, items }: { name: string; items: readonly { id: string; label: string }[] }) {
  return <nav aria-label="本页目录" className="detail-section-nav">
    <strong className="detail-section-nav-name" title={name}>{name}</strong>
    <div className="detail-section-nav-links">{items.map(item => <a key={item.id} href={sitePath('#' + item.id)}>{item.label}</a>)}</div>
  </nav>;
}

function TextRow({ field, icon }: { field: DetailFact<string>; icon?: InstitutionServiceIconKind }) {
  if (!covered(field)) return null;
  return <div className="detail-fact-row">
    <dt>{icon && <InstitutionServiceIcon kind={icon} />}{field.label}</dt>
    <dd>{valueText(field, String)}</dd>
  </div>;
}

function feeValue(field: DetailFact<{ min: number; max: number }>) {
  const value = field.value;
  return <><span>{valueText(field, range => '¥' + range.min.toLocaleString('zh-CN') + '–' + range.max.toLocaleString('zh-CN') + ' 元/月')}</span>
    {value && (value.min === 0 || value.max === 0) && <small className="block font-normal text-caution">来源值为 0，不代表免费</small>}</>;
}

function FeeCell({ amount, note }: { amount: DetailFact<{ min: number; max: number }>; note: DetailFact<string> }) {
  return <>{feeValue(amount)}{note.availability === 'recorded' && note.value !== null && <small className="mt-1 block whitespace-pre-wrap break-words font-normal leading-5 text-body">{note.value}</small>}</>;
}

export function PublicInstitutionSummary({ dto, bedsNode }: { dto: PublicInstitutionDetailDto; bedsNode?: React.ReactNode }) {
  return <section aria-label="床位与费用摘要" className="detail-section detail-summary-section">
    <SectionHeading accent>机构养老</SectionHeading>
    <dl className="detail-facts-grid"><div><dt>{dto.beds.total.label}</dt><dd className="font-semibold">{bedsNode ?? valueText(dto.beds.total, value => value.toLocaleString('zh-CN') + ' 张')}</dd></div>
      {covered(dto.beds.nursing) && <div><dt>{dto.beds.nursing.label}</dt><dd className="font-semibold">{valueText(dto.beds.nursing, value => value.toLocaleString('zh-CN') + ' 张')}</dd></div>}
    </dl>
    {Object.values(dto.monthlyFees).some(covered) && <div className="detail-fee-table">
      <table aria-label="月费用明细" className="block w-full table-fixed text-[14px] sm:table"><tbody className="block sm:table-row-group">
        <tr className="grid grid-cols-[39%_61%] sm:table-row"><th scope="row" className="bg-white font-medium text-body sm:w-[19%]">月总费用</th><td className="font-semibold text-ink sm:w-[31%]"><FeeCell amount={dto.monthlyFees.total} note={dto.monthlyFeeNotes.total} /></td><th scope="row" className="bg-white font-medium text-body sm:w-[19%]">床位费用</th><td className="font-semibold text-ink sm:w-[31%]"><FeeCell amount={dto.monthlyFees.bed} note={dto.monthlyFeeNotes.bed} /></td></tr>
        <tr className="grid grid-cols-[39%_61%] sm:table-row"><th scope="row" className="bg-white font-medium text-body">护理费用</th><td className="font-semibold text-ink"><FeeCell amount={dto.monthlyFees.care} note={dto.monthlyFeeNotes.care} /></td><th scope="row" className="bg-white font-medium text-body">膳食费用</th><td className="font-semibold text-ink"><FeeCell amount={dto.monthlyFees.meal} note={dto.monthlyFeeNotes.meal} /></td></tr>
      </tbody></table>
    </div>}
    <p className="mb-0 mt-3 text-[13px] text-sub">仅展示来源记录，不代表当前空床、实际报价或服务承诺。</p>
  </section>;
}

export function PublicInstitutionDetailSections({ dto, extraBasic, addressNode, bedsNode }: { dto: PublicInstitutionDetailDto; extraBasic?: React.ReactNode; addressNode?: React.ReactNode; bedsNode?: React.ReactNode }) {
  const chargeItems = dto.chargeItems.value;
  const chargeEmptyText = dto.chargeItems.availability === 'recorded'
    ? '本来源明确记录 0 项分项收费；请向机构核对当前书面报价。'
    : '本来源未提供分项收费表；请向机构核对当前书面报价。';
  const beds = [dto.beds.total, dto.beds.dayCare, dto.beds.fullCare, dto.beds.nursing].filter(covered);
  return <>
    <section id="fields" tabIndex={-1} className="detail-section"><SectionHeading>基本信息</SectionHeading>
      {covered(dto.introduction) && <div className="mt-5 text-[15px] leading-8 text-ink">
        <h3 className="sr-only">{dto.introduction.label}</h3>
        <p className="m-0 whitespace-pre-wrap break-words">{valueText(dto.introduction, String)}</p>
      </div>}
      <dl className="detail-facts-grid">{covered(dto.profile.areaSqm) && <div><dt>{dto.profile.areaSqm.label}</dt><dd>{valueText(dto.profile.areaSqm, value => value.toLocaleString('zh-CN') + ' ㎡')}</dd></div>}{addressNode ? <div><dt>{dto.address.label}</dt><dd>{addressNode}</dd></div> : <TextRow field={dto.address} />}</dl>
      {extraBasic}
      <p className="mb-0 mt-4 text-[13px] leading-6 text-sub">地区：{dto.region}。原表地址未经本站实地核验，请按来源原文核对。</p>
    </section>
    {Object.values(dto.services).some(covered) && <section id="services" tabIndex={-1} className="detail-section"><SectionHeading>服务信息</SectionHeading>
      <dl className="mb-0 mt-4"><TextRow field={dto.services.content} icon="content" /><TextRow field={dto.services.team} icon="team" /><TextRow field={dto.services.time} icon="time" /><TextRow field={dto.services.range} icon="range" /><TextRow field={dto.services.notes} icon="notes" /></dl>
      <p className="mb-0 mt-3 text-[13px] text-sub">来源缺项表示未提供资料，不代表机构不提供该服务。</p>
    </section>}
    <section id="care" tabIndex={-1} className="detail-section"><SectionHeading>机构养老</SectionHeading>
      <h3 className="mb-0 mt-5 text-[15px] font-semibold">床位信息</h3>
      <dl className="detail-facts-grid">{beds.map(field => <div key={field.label}><dt>{field.label}</dt><dd className="font-semibold tabular-nums">{field === dto.beds.total && bedsNode !== undefined ? bedsNode : valueText(field, value => value.toLocaleString('zh-CN') + ' 张')}</dd></div>)}</dl>
      {(dto.beds.residents.availability === 'recorded' || dto.beds.staff.availability === 'recorded') && <dl className="detail-facts-grid">{[dto.beds.residents, dto.beds.staff].map(field => <div key={field.label}><dt>{field.label}</dt><dd className="font-semibold tabular-nums">{valueText(field, value => value.toLocaleString('zh-CN') + ' 人')}</dd></div>)}</dl>}
      {covered(dto.chargeItems) && <><h3 className="mb-0 mt-6 text-[15px] font-semibold">收费标准</h3>
      {dto.chargeItems.availability === 'recorded' && chargeItems && chargeItems.length > 0
        ? <div aria-label="分项收费（窄屏）" className="mt-3 space-y-3 sm:hidden">{chargeItems.map((item, index) => <div key={index} className="min-w-0 border border-hair p-4 text-[14px]"><h4 className="m-0 font-semibold">{item.name}</h4><p className="mb-0 mt-2 whitespace-pre-wrap break-words text-body">{item.description}</p><p className="mb-0 mt-2 whitespace-pre-wrap break-words">收费标准：{item.standard}</p></div>)}</div>
        : <p aria-label="分项收费（窄屏）" className="mb-0 mt-3 border border-hair p-4 text-[14px] text-sub sm:hidden">{chargeEmptyText}</p>}
      <div className="mt-3 hidden overflow-x-auto sm:block"><table aria-label="分项收费标准" className="detail-charge-table min-w-[600px] border border-hair text-[14px]"><thead><tr><th scope="col" className="w-[22%] border border-hair text-center font-medium">项目名称</th><th scope="col" className="border border-hair text-center font-medium">项目说明</th><th scope="col" className="w-[24%] border border-hair text-center font-medium">收费标准</th></tr></thead><tbody>{dto.chargeItems.availability === 'recorded' && chargeItems && chargeItems.length > 0 ? chargeItems.map((item, index) => <tr key={index}><td className="border border-hair text-center">{item.name}</td><td className="whitespace-pre-wrap border border-hair text-center">{item.description}</td><td className="whitespace-pre-wrap border border-hair text-center">{item.standard}</td></tr>) : <tr><td colSpan={3} className="border border-hair py-6 text-center text-sub">{chargeEmptyText}</td></tr>}</tbody></table></div>
      </>}
      <p className="mb-0 mt-3 text-[13px] text-sub">床位数量为来源记录值，不代表当前空床。</p>
    </section>
    {Object.values(dto.reviews).some(covered) && <section id="reviews" tabIndex={-1} className="detail-section"><SectionHeading>用户评价{dto.reviews.count.availability === 'recorded' && dto.reviews.count.value !== null ? '（' + dto.reviews.count.value.toLocaleString('zh-CN') + '）' : ''}</SectionHeading>
      <p className="mb-0 mt-6 py-8 text-center text-[14px] text-sub">{dto.reviews.count.availability === 'recorded' && dto.reviews.count.value === 0 ? '本来源记录 0 条评价，不代表零分差评。' : dto.reviews.count.availability === 'recorded' && dto.reviews.count.value !== null ? '本来源记录 ' + dto.reviews.count.value.toLocaleString('zh-CN') + ' 条评价；评分口径请以来源为准。' : '本来源未提供用户评价数据。'}</p>
    </section>}
    {dto.kind === 'reference' && <details className="detail-coverage-note"><summary>来源表未涵盖的资料</summary><p>星级、补贴、机构标签、功能定位、面积、联系人、电话、照片、机构介绍、细分床位、服务、收费及评价等，来源表未涵盖此项。可向机构或官方渠道核对。</p></details>}
  </>;
}
