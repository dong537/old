'use client';

import { useLinkStatus } from 'next/link';
import { createPortal } from 'react-dom';
import { RouteWaitIndicator } from './RouteWaitIndicator';

/** The account menu can close before the next page arrives. Keep its feedback visible outside the menu. */
export function AccountNavigationFeedback() {
  const { pending } = useLinkStatus();
  if (!pending || typeof document === 'undefined') return null;
  return createPortal(
    <RouteWaitIndicator />,
    document.body,
  );
}
