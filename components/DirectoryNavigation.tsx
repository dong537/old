'use client';

import React, { useLayoutEffect, useRef, type MouseEvent, type FormEvent, type ReactNode } from 'react';
import { directoryGetFormHref, directoryLinkHref } from '@/lib/directory-navigation';

let pendingNavigation: { href: string; focusResults: boolean; scrollResults: boolean; started: number } | null = null;

/** Next's native History API integration updates useSearchParams without reloading the static page. */
export function navigateDirectory(href: string, focusResults = false, scrollResults = false): boolean {
  const next = new URL(href, window.location.href);
  if (next.origin !== window.location.origin || next.pathname !== window.location.pathname) return false;
  if (next.href !== window.location.href) {
    pendingNavigation = { href: next.href, focusResults, scrollResults, started: performance.now() };
    window.history.pushState(null, '', next.pathname + next.search + next.hash);
  }
  return true;
}

function getDirectoryResults(root: HTMLDivElement) {
  return root.querySelector<HTMLElement>('[data-directory-results]')
    || root.querySelector<HTMLElement>('.directory-results')
    || root.querySelector<HTMLElement>('[id$="-results"]')
    || root.querySelector<HTMLElement>('[role="status"]');
}

function focusResults(root: HTMLDivElement, scroll = false) {
  // Native fragment targets and return-to-card behavior take precedence.
  if (window.location.hash) return;
  const result = getDirectoryResults(root);
  if (!result || result.getAttribute('aria-busy') === 'true') return;
  if (!result.hasAttribute('tabindex')) {
    result.setAttribute('tabindex', '-1');
    result.addEventListener('blur', () => result.removeAttribute('tabindex'), { once: true });
  }
  result.focus({ preventScroll: true });
  if (scroll) result.scrollIntoView({ block: 'start' });
}

/** Preserve useful href/GET fallbacks while reusing the mounted directory and its loaded data. */
export function DirectoryNavigation({ children, committedQuery }: { children: ReactNode; committedQuery?: string }) {
  const rootRef = useRef<HTMLDivElement>(null);
  const motionRef = useRef<Animation | undefined>(undefined);
  useLayoutEffect(() => {
    const request = pendingNavigation;
    if (!request || request.href !== window.location.href || !rootRef.current) return;
    if (performance.now() - request.started > 15000) {
      pendingNavigation = null;
      return;
    }
    // The address bar changes before React commits the new filter results.
    if (committedQuery !== undefined && committedQuery !== new URLSearchParams(window.location.search).toString()) return;
    const result = getDirectoryResults(rootRef.current);
    if (!result || result.getAttribute('aria-busy') === 'true') return;
    pendingNavigation = null;
    if (!window.location.hash && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      motionRef.current?.cancel();
      motionRef.current = result.animate?.([{ opacity: 0.82 }, { opacity: 1 }], {
        duration: 180, easing: 'cubic-bezier(0.2,0.65,0.3,1)',
      });
    }
    if (request.focusResults) focusResults(rootRef.current, request.scrollResults);
  });
  useLayoutEffect(() => () => motionRef.current?.cancel(), []);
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
    const shouldFocusResults = Boolean(anchor.hasAttribute('data-search-focus-results') || pagination || anchor.rel.split(/\s+/).some(value => ['first', 'prev', 'next', 'last'].includes(value)));
    const unchanged = new URL(href, window.location.href).href === window.location.href;
    navigateDirectory(href, shouldFocusResults, Boolean(pagination));
    if (unchanged && shouldFocusResults && rootRef.current) focusResults(rootRef.current, Boolean(pagination));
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
    const shouldFocusResults = form.hasAttribute('data-search-focus-results');
    const unchanged = new URL(href, window.location.href).href === window.location.href;
    navigateDirectory(href, shouldFocusResults);
    if (unchanged && shouldFocusResults && rootRef.current) focusResults(rootRef.current);
  };
  return <div ref={rootRef} style={{ display: 'contents' }} onClick={onClick} onSubmit={onSubmit}>{children}</div>;
}
