import { sitePath } from './site-path';
import type { CorrectionContext } from './correction-form';

/** 生成站内纠错入口；记录编号只作为内部定位上下文。 */
export function correctionFormHref(context: CorrectionContext = {}): string {
  const params = new URLSearchParams();
  const institutionName = context.institutionName?.trim();
  if (institutionName) params.set('institution', institutionName.slice(0, 120));
  if (context.recordId && /^[A-Za-z0-9_-]{1,128}$/.test(context.recordId)) params.set('record', context.recordId);
  if (context.pageUrl?.startsWith('/') && context.pageUrl.length <= 500) params.set('page', context.pageUrl);
  const base = sitePath('/corrections/');
  return params.size ? base + '?' + params.toString() : base;
}
