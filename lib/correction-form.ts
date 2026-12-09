export const correctionTypes = [
  'name', 'address', 'contact', 'fees', 'services', 'status', 'source', 'other',
] as const;

export type CorrectionType = typeof correctionTypes[number];

export type CorrectionContext = {
  institutionName?: string;
  recordId?: string;
  pageUrl?: string;
};

export type CorrectionDraft = {
  institutionName: string;
  correctionType: CorrectionType;
  description: string;
  references: string;
  contact: string;
  context: Omit<CorrectionContext, 'institutionName'>;
};

export type CorrectionErrors = Partial<Record<
  'institutionName' | 'correctionType' | 'description' | 'references' | 'contact',
  string
>>;

export type CorrectionSubmitResult =
  | { kind: 'unavailable'; message: string }
  | { kind: 'invalid'; message: string; errors: CorrectionErrors }
  | { kind: 'duplicate'; message: string }
  | { kind: 'error'; message: string }
  | { kind: 'success'; reference: string };

function cleanText(value: string | null, maxLength: number): string | undefined {
  const cleaned = value?.trim();
  return cleaned ? cleaned.slice(0, maxLength) : undefined;
}
function safePageUrl(value: string | null, currentOrigin: string): string | undefined {
  if (!value || value.length > 500) return undefined;
  try {
    const origin = new URL(currentOrigin).origin;
    const parsed = new URL(value, origin);
    if (parsed.origin !== origin || parsed.username || parsed.password) return undefined;
    return parsed.pathname + parsed.search + parsed.hash;
  } catch {
    return undefined;
  }
}

export function parseCorrectionContext(searchParams: URLSearchParams, currentOrigin: string): CorrectionContext {
  const institutionName = cleanText(searchParams.get('institution'), 120);
  const record = cleanText(searchParams.get('record'), 128);
  const recordId = record && /^[A-Za-z0-9_-]+$/.test(record) ? record : undefined;
  const pageUrl = safePageUrl(searchParams.get('page'), currentOrigin);
  return {
    ...(institutionName ? { institutionName } : {}),
    ...(recordId ? { recordId } : {}),
    ...(pageUrl ? { pageUrl } : {}),
  };
}

export function validateCorrectionDraft(draft: CorrectionDraft): CorrectionErrors {
  const errors: CorrectionErrors = {};
  const institutionName = draft.institutionName.trim();
  if (!institutionName) errors.institutionName = '请填写机构名称。';
  else if (institutionName.length > 120) errors.institutionName = '机构名称不能超过 120 个字。';
  if (!correctionTypes.includes(draft.correctionType)) errors.correctionType = '请选择纠错类型。';
  const description = draft.description.trim();
  if (description.length < 10) errors.description = '请具体说明哪里有误，至少填写 10 个字。';
  else if (description.length > 2000) errors.description = '问题描述不能超过 2000 个字。';
  const references = draft.references.trim();
  if (!references) errors.references = '请填写可核实的资料链接或资料名称。';
  else if (references.length > 2000) errors.references = '参考资料不能超过 2000 个字。';
  if (draft.contact.trim().length > 120) errors.contact = '联系方式不能超过 120 个字。';
  return errors;
}

function idempotencyKey(): string {
  return globalThis.crypto?.randomUUID?.() ?? String(Date.now()) + '-' + Math.random().toString(36).slice(2);
}

function responseMessage(value: unknown, fallback: string): string {
  return typeof value === 'string' && value.trim() ? value.trim().slice(0, 240) : fallback;
}

export async function submitCorrection(
  endpoint: string | undefined,
  draft: CorrectionDraft,
  fetcher: typeof fetch = fetch,
): Promise<CorrectionSubmitResult> {
  if (!endpoint) {
    return { kind: 'unavailable', message: '在线纠错服务尚未开通，当前暂不可提交。' };
  }
  const errors = validateCorrectionDraft(draft);
  if (Object.keys(errors).length) {
    return { kind: 'invalid', message: '请检查表单中标出的内容。', errors };
  }
  try {
    const target = new URL(endpoint);
    if (target.protocol !== 'https:') throw new Error('insecure endpoint');
    const key = idempotencyKey();
    const contact = draft.contact.trim();
    const response = await fetcher(target, {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'x-idempotency-key': key,
      },
      body: JSON.stringify({
        institutionName: draft.institutionName.trim(),
        correctionType: draft.correctionType,
        description: draft.description.trim(),
        references: draft.references.trim(),
        ...(contact ? { contact } : {}),
        context: draft.context,
        idempotencyKey: key,
      }),
    });
    const value: unknown = await response.json().catch(() => null);
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      const result = value as Record<string, unknown>;
      if (response.ok && result.ok === true && typeof result.reference === 'string' && result.reference.trim()) {
        return { kind: 'success', reference: result.reference.trim().slice(0, 120) };
      }
      if (result.ok === false && result.code === 'duplicate') {
        return { kind: 'duplicate', message: responseMessage(result.message, '请勿重复提交相同内容。') };
      }
      if (result.ok === false) {
        return { kind: 'error', message: responseMessage(result.message, '本次没有提交成功，请稍后再试。') };
      }
    }
    return { kind: 'error', message: '服务返回结果不完整，本次没有确认提交成功。' };
  } catch {
    return { kind: 'error', message: '本次没有提交成功，请检查网络后再试。' };
  }
}
