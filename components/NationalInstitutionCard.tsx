import React from 'react';
import { mapMcaPreviewCard } from '@/lib/mca-preview-dto';
import { mcaOfficialDetailHref } from '@/lib/mca-preview-ui';
import type { McaPublicIndexRecord } from '@/lib/mca-public-types';
import { serviceLabels } from './mca-public-directory-filters';

export function NationalInstitutionCard({ record, detailHref }: { record: McaPublicIndexRecord; detailHref: string | null }) {
  const card = mapMcaPreviewCard(record);
  const services = serviceLabels(record);
  const low = record.listedMonthlyFeeMin;
  const high = record.listedMonthlyFeeMax;
  const conflict = card.feeText?.includes('冲突') || (low !== null && high !== null && low > high);
  const fee = conflict ? '费用资料有冲突' : card.feeWarning ? '费用含原值 0，待核对' :
    card.feeText?.replace('（平台列示）', '') ?? '未提供';
  const official = mcaOfficialDetailHref(record.mcaId);
  const feeState = conflict || card.feeWarning ? 'caution' : !card.feeText ? 'missing' : 'known';
  return <article id={'mca-card-' + record.mcaId} data-return-card className="directory-result-card national-institution-card">
    <div className="national-institution-summary">
      <header className="national-institution-name">
        <h3>{detailHref ? <a href={detailHref}>{card.displayName}</a> : card.displayName}</h3>
        <p>{card.displayRegion}</p>
      </header>
      <dl className="national-institution-facts">
        <div data-fee-state={feeState}><dt>参考月费</dt><dd>{fee}</dd></div>
        <div><dt>平台床位</dt><dd>{card.bedsText}</dd></div>
      </dl>
      <div className="national-institution-actions">
        {detailHref ? <a href={detailHref}>查看机构详情 <span aria-hidden="true">→</span></a> :
          <a href={official} target="_blank" rel="noopener noreferrer">查看平台原页 <span aria-hidden="true">↗</span></a>}
      </div>
    </div>
    <details className="national-institution-more">
      <summary>地址、服务与来源 <span aria-hidden="true" /></summary>
      <dl>
        <div><dt>详细地址</dt><dd>{card.displayAddress}</dd></div>
        <div><dt>机构类型</dt><dd>{card.displayType}</dd></div>
        <div><dt>护理型床位</dt><dd>{card.nursingBedsText}</dd></div>
        <div><dt>平台列示服务</dt><dd>{services.length ? services.join('、') : record.serviceCategoryLabel.state === 'conflict' ? '资料有冲突' : '未提供'}</dd></div>
        {(card.feeWarning || conflict) && <div><dt>费用说明</dt><dd>{conflict ? '原资料有冲突，请以机构最新信息为准。' : '原表有 0 元记录，不代表免费。'}</dd></div>}
      </dl>
      <p>全国养老服务信息平台 · 历史记录 <a href={official} target="_blank" rel="noopener noreferrer">官网原页 ↗</a></p>
    </details>
  </article>;
}
