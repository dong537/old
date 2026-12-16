'use client';

import React, { useEffect, useRef, type MouseEvent, type FormEvent, type ReactNode } from 'react';
import { directoryGetFormHref, directoryLinkHref } from '@/lib/directory-navigation';

let pendingNavigation: { href: string; focusResults: boolean } | null = null;

/** Next's native History API integration updates useSearchParams without reloading the static page. */
export function navigateDirectory(href: string, focusResults = false): boolean {
  const next = new URL(href, window.location.href);
  if (next.origin !== window.location.origin || next.pathname !== window.location.pathname) return false;
  if (next.href !== window.location.href) {
    pendingNavigation = { href: next.href, focusResults };
    window.history.pushState(null, '', next.pathname + next.search + next.hash);
  }
  return true;
}

function focusResults(root: HTMLDivElement) {
  // Leave fragment navigation to the browser so each target keeps its native focus behavior.
  if (window.location.hash) return;
  const result = root.querySelector<HTMLElement>('[data-directory-results]')
    || root.querySelector<HTMLElement>('.directory-results')
    || root.querySelector<HTMLElement>('[id$="-results"]')
    || root.querySelector<HTMLElement>('[role="status"]');
  if (!result) return;
  if (!result.hasAttribute('tabindex')) {
    result.setAttribute('tabindex', '-1');
    result.addEventListener('blur', () => result.removeAttribute('tabindex'), { once: true });
  }
  result.focus({ preventScroll: true });
  result.scrollIntoView({ block: 'start' });
}

/** Preserve useful href/GET fallbacks while reusing the mounted directory and its loaded data. */
export function DirectoryNavigation({ children }: { children: ReactNode }) {
  const rootRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (pendingNavigation?.href !== window.location.href || !rootRef.current) return;
    const shouldFocusResults = pendingNavigation.focusResults;
    pendingNavigation = null;
    if (shouldFocusResults) focusResults(rootRef.current);
  });
  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    const anchor = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null;
    if (!anchor) return;
    const href = directoryLinkHref(anchor.href, window.location.href, {
      defaultPrevented: event.defaultPrevented, button: event.button,
      altKey: event.altKey, ctrlKey: event.ctrlKey, metaKey: event.metaKey, shiftKey: event.shiftKey,
      target: anchor.target || document.querySelector<HTMLBaseElement>('base[target]')?.target,
      download: anchor.hasAttribute('download'),
    });
    if (href === null) return;
    event.preventDefault();
    const pagination = anchor.closest('nav[aria-label*="分页"]');
    const shouldFocusResults = Boolean(pagination || anchor.rel.split(/\s+/).some(value => ['first', 'prev', 'next', 'last'].includes(value)));
    const unchanged = new URL(href, window.location.href).href === window.location.href;
    navigateDirectory(href, shouldFocusResults);
    if (unchanged && shouldFocusResults && rootRef.current) focusResults(rootRef.current);
  };
  const onSubmit = (event: FormEvent<HTMLDivElement>) => {
    if (event.defaultPrevented || !(event.target instanceof HTMLFormElement)) return;
    const form = event.target;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const button = submitter instanceof HTMLButtonElement || submitter instanceof HTMLInputElement ? submitter : null;
    // Image buttons carry click coordinates; leave their native submission contract intact.
    if (button?.disabled || (button instanceof HTMLInputElement && button.type === 'image')) return;
    const action = button?.hasAttribute('formaction') ? button.formAction : form.action;
    const method = button?.hasAttribute('formmethod') ? button.formMethod : form.method;
    const target = button?.hasAttribute('formtarget') ? button.formTarget : form.target || document.querySelector<HTMLBaseElement>('base[target]')?.target;
    const href = directoryGetFormHref(action, new FormData(form, button), window.location.href, { method, target });
    if (href === null) return;
    event.preventDefault();
    navigateDirectory(href);
  };
  return <div ref={rootRef} style={{ display: 'contents' }} onClick={onClick} onSubmit={onSubmit}>{children}</div>;
}
