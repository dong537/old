'use client';

import { useEffect, useRef, useState } from 'react';
import {
  correctionTypes,
  parseCorrectionContext,
  submitCorrection,
  validateCorrectionDraft,
  type CorrectionContext,
  type CorrectionDraft,
  type CorrectionErrors,
  type CorrectionSubmitResult,
  type CorrectionType,
} from '@/lib/correction-form';

const typeLabels: Record<CorrectionType, string> = {
  name: '机构名称',
  address: '地址信息',
  contact: '联系方式',
  fees: '收费信息',
  services: '服务或设施',
  status: '运营状态',
  source: '资料来源或日期',
  other: '其他问题',
};

function initialDraft(context: CorrectionContext): CorrectionDraft {
  return {
    institutionName: context.institutionName ?? '',
    correctionType: 'address',
    description: '',
    references: '',
    contact: '',
    context: {
      ...(context.recordId ? { recordId: context.recordId } : {}),
      ...(context.pageUrl ? { pageUrl: context.pageUrl } : {}),
    },
  };
}
function draftFingerprint(draft: CorrectionDraft): string {
  return JSON.stringify({
    institutionName: draft.institutionName.trim(),
    correctionType: draft.correctionType,
    description: draft.description.trim(),
    references: draft.references.trim(),
    context: draft.context,
  });
}

export function CorrectionForm({
  endpoint,
  initialContext,
}: {
  endpoint?: string;
  initialContext?: CorrectionContext;
}) {
  const resolvedEndpoint = endpoint ?? process.env.NEXT_PUBLIC_CORRECTION_ENDPOINT;
  const [draft, setDraft] = useState<CorrectionDraft>(() => initialDraft(initialContext ?? {}));
  const [errors, setErrors] = useState<CorrectionErrors>({});
  const [result, setResult] = useState<CorrectionSubmitResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const inFlight = useRef(false);

  useEffect(() => {
    if (initialContext || typeof window === 'undefined') return;
    const context = parseCorrectionContext(new URLSearchParams(window.location.search), window.location.origin);
    setDraft(previous => ({
      ...previous,
      institutionName: context.institutionName ?? previous.institutionName,
      context: {
        ...(context.recordId ? { recordId: context.recordId } : {}),
        ...(context.pageUrl ? { pageUrl: context.pageUrl } : {}),
      },
    }));
  }, [initialContext]);

  const update = <K extends keyof CorrectionDraft>(key: K, value: CorrectionDraft[K]) => {
    setDraft(previous => ({ ...previous, [key]: value }));
    setErrors(previous => ({ ...previous, [key]: undefined }));
    setResult(null);
  };

  const onSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!resolvedEndpoint || inFlight.current) return;
    const nextErrors = validateCorrectionDraft(draft);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length) {
      setResult({ kind: 'invalid', message: '请检查表单中标出的内容。', errors: nextErrors });
      return;
    }
    const fingerprint = draftFingerprint(draft);
    try {
      const saved = window.sessionStorage.getItem('eldercare:last-correction');
      if (saved) {
        const separator = saved.indexOf(':');
        const savedAt = Number(saved.slice(0, separator));
        if (Date.now() - savedAt < 10 * 60 * 1000 && saved.slice(separator + 1) === fingerprint) {
          setResult({ kind: 'duplicate', message: '相同内容刚刚已经提交，请勿重复提交。' });
          return;
        }
      }
    } catch {
      // Storage is optional; the endpoint must still enforce idempotency.
    }
    inFlight.current = true;
    setSubmitting(true);
    const nextResult = await submitCorrection(resolvedEndpoint, draft);
    inFlight.current = false;
    setSubmitting(false);
    setResult(nextResult);
    if (nextResult.kind === 'invalid') setErrors(nextResult.errors);
    if (nextResult.kind === 'success') {
      try {
        window.sessionStorage.setItem('eldercare:last-correction', String(Date.now()) + ':' + fingerprint);
      } catch {
        // A successful server response remains authoritative when storage is unavailable.
      }
    }
  };

  const unavailable = !resolvedEndpoint;
  const statusMessage = unavailable
    ? '在线纠错服务尚未开通，当前暂不可提交。您可以先准备资料，服务开通后再提交。'
    : result?.kind === 'success'
      ? '资料已送达，受理编号：' + result.reference
      : result?.message;

  return <form className="correction-form" onSubmit={onSubmit} noValidate aria-describedby="correction-service-status">
    <div id="correction-service-status" className={'correction-service-status ' + (unavailable ? 'is-unavailable' : 'is-available')} role="status" aria-live="polite">
      <strong>{unavailable ? '当前暂不可在线提交' : '在线纠错服务已开通'}</strong>
      <span>{statusMessage ?? '请填写下方信息。只有收到真实受理编号，才表示提交完成。'}</span>
    </div>

    <fieldset className="correction-fieldset">
      <legend>需要纠正的资料</legend>
      <div className="correction-field">
        <label htmlFor="correction-institution">机构名称 <span aria-hidden="true">*</span></label>
        <input id="correction-institution" name="institutionName" value={draft.institutionName} maxLength={120}
          onChange={event => update('institutionName', event.target.value)}
          aria-invalid={!!errors.institutionName} aria-describedby={errors.institutionName ? 'correction-institution-error' : undefined} />
        {errors.institutionName && <p id="correction-institution-error" className="correction-error">{errors.institutionName}</p>}
      </div>

      <div className="correction-field">
        <label htmlFor="correction-type">纠错类型 <span aria-hidden="true">*</span></label>
        <select id="correction-type" name="correctionType" value={draft.correctionType}
          onChange={event => update('correctionType', event.target.value as CorrectionType)}
          aria-invalid={!!errors.correctionType} aria-describedby={errors.correctionType ? 'correction-type-error' : undefined}>
          {correctionTypes.map(value => <option key={value} value={value}>{typeLabels[value]}</option>)}
        </select>
        {errors.correctionType && <p id="correction-type-error" className="correction-error">{errors.correctionType}</p>}
      </div>

      <div className="correction-field correction-field-wide">
        <label htmlFor="correction-description">问题描述 <span aria-hidden="true">*</span></label>
        <textarea id="correction-description" name="description" value={draft.description} maxLength={2000} rows={6}
          placeholder="请说明页面中哪项资料有误，以及正确内容是什么。"
          onChange={event => update('description', event.target.value)}
          aria-invalid={!!errors.description} aria-describedby={errors.description ? 'correction-description-error' : 'correction-description-help'} />
        <p id="correction-description-help" className="correction-help">请勿填写老人病历、身份证号码或其他个人敏感信息。</p>
        {errors.description && <p id="correction-description-error" className="correction-error">{errors.description}</p>}
      </div>

      <div className="correction-field correction-field-wide">
        <label htmlFor="correction-references">参考资料 <span aria-hidden="true">*</span></label>
        <textarea id="correction-references" name="references" value={draft.references} maxLength={2000} rows={4}
          placeholder="可填写官方网页链接、公开文件名称、发布日期和可核对的位置。"
          onChange={event => update('references', event.target.value)}
          aria-invalid={!!errors.references} aria-describedby={errors.references ? 'correction-references-error' : 'correction-references-help'} />
        <p id="correction-references-help" className="correction-help">只填写可公开核验的资料，不要上传含个人隐私的文件。</p>
        {errors.references && <p id="correction-references-error" className="correction-error">{errors.references}</p>}
      </div>
    </fieldset>

    <fieldset className="correction-fieldset correction-contact-fieldset">
      <legend>回复方式</legend>
      <div className="correction-field correction-field-wide">
        <label htmlFor="correction-contact">联系方式（选填）</label>
        <input id="correction-contact" name="contact" value={draft.contact} maxLength={120}
          placeholder="可填写手机、邮箱或其他便于联系的方式"
          onChange={event => update('contact', event.target.value)}
          aria-invalid={!!errors.contact} aria-describedby={errors.contact ? 'correction-contact-error' : 'correction-contact-help'} />
        <p id="correction-contact-help" className="correction-help">联系方式为选填，仅用于核实反馈，不会公开，也不会写入公开问题记录。</p>
        {errors.contact && <p id="correction-contact-error" className="correction-error">{errors.contact}</p>}
      </div>
    </fieldset>

    {draft.context.recordId && <input type="hidden" name="recordId" value={draft.context.recordId} />}
    {draft.context.pageUrl && <div className="correction-context">
      <span>相关页面</span>
      <a href={draft.context.pageUrl} className="underlink">{draft.context.pageUrl}</a>
    </div>}

    {result && result.kind !== 'success' && !unavailable && <p className="correction-submit-result is-error" role="alert">{result.message}</p>}
    {result?.kind === 'success' && <p className="correction-submit-result is-success" role="status">资料已送达，受理编号：<strong>{result.reference}</strong></p>}

    <div className="correction-submit-row">
      <button type="submit" className="btn-primary" disabled={unavailable || submitting}>
        {unavailable ? '暂不可提交' : submitting ? '正在提交…' : '提交纠错资料'}
      </button>
      <p>无需注册或登录。只有收到真实受理编号，才表示提交完成。</p>
    </div>
  </form>;
}
