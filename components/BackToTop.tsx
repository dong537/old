'use client';

import React, { useEffect, useState } from 'react';

const revealAfter = 500;

export function shouldShowBackToTop(scrollY: number) {
  return scrollY > revealAfter;
}

export function backToTopScrollBehavior(reduceMotion: boolean): ScrollBehavior {
  return reduceMotion ? 'auto' : 'smooth';
}

export function BackToTop() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const sync = () => setVisible(shouldShowBackToTop(window.scrollY));
    sync();
    window.addEventListener('scroll', sync, { passive: true });
    window.addEventListener('pageshow', sync);
    return () => {
      window.removeEventListener('scroll', sync);
      window.removeEventListener('pageshow', sync);
    };
  }, []);

  return <button type="button" aria-label="回到顶部" aria-describedby="back-to-top-tooltip"
    aria-hidden={!visible} tabIndex={visible ? 0 : -1} data-visible={visible}
    className="back-to-top"
    onClick={() => {
      document.getElementById('page-top')?.focus({ preventScroll: true });
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: 0, behavior: backToTopScrollBehavior(reduce) });
    }}>
    <span className="back-to-top__surface" aria-hidden="true">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M7 4.5h10" />
        <path d="M12 19V8m-4.5 4.5L12 8l4.5 4.5" />
      </svg>
    </span>
    <span id="back-to-top-tooltip" role="tooltip" className="back-to-top__tooltip">回到顶部</span>
  </button>;
}
