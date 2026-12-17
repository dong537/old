'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

const PREVIEW_DWELL_MS = 300;

export type HomeProvinceLink = {
  slug: string;
  name: string;
  href: string;
  cities: Array<{ slug: string; name: string; href: string }>;
};

export function HomeRegionChoices({ provinces, initialProvinceSlug }: {
  provinces: HomeProvinceLink[];
  initialProvinceSlug: string;
}) {
  const [shownSlug, setShownSlug] = useState(initialProvinceSlug);
  const [previewActive, setPreviewActive] = useState(false);
  const previewTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelPreview = () => {
    if (previewTimer.current !== null) clearTimeout(previewTimer.current);
    previewTimer.current = null;
  };
  useEffect(() => () => {
    if (previewTimer.current !== null) clearTimeout(previewTimer.current);
  }, []);
  const shown = provinces.find(province => province.slug === shownSlug) ?? provinces[0];
  if (!shown) return null;

  const preview = (slug: string) => {
    setShownSlug(slug);
    setPreviewActive(true);
  };

  return <div className="home-region-content home-region-selector"
    onPointerLeave={() => { cancelPreview(); setPreviewActive(false); }}
    onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setPreviewActive(false);
    }}>
    <div className="home-region-row">
      <h3 id="home-province-heading">省份</h3>
      <div className="home-province-options" role="group" aria-labelledby="home-province-heading">
        {provinces.map(province => {
          const isShown = province.slug === shown.slug;
          return <Link key={province.slug} className="home-province-choice" prefetch={false}
            aria-current={isShown ? 'location' : undefined}
            data-previewed={isShown && previewActive ? 'true' : undefined}
            onPointerEnter={event => {
              if (event.pointerType !== 'mouse' && event.pointerType !== 'pen') return;
              cancelPreview();
              if (isShown && previewActive) return;
              previewTimer.current = setTimeout(() => {
                previewTimer.current = null;
                preview(province.slug);
              }, PREVIEW_DWELL_MS);
            }}
            onPointerLeave={cancelPreview}
            onClick={cancelPreview}
            onFocus={event => {
              if (!event.currentTarget.matches(':focus-visible')) return;
              cancelPreview();
              preview(province.slug);
            }}
            href={province.href}>{province.name}</Link>;
        })}
      </div>
    </div>
    {shown.cities.length > 0 && <div className="home-region-row home-city-row">
      <h3 id="home-city-heading">城市<span className="sr-only">（{shown.name}）</span></h3>
      <div key={shown.slug} className="home-city-options" role="group" aria-labelledby="home-city-heading">
        {shown.cities.map((city, index) => <Link key={city.slug}
          className="home-city-choice" prefetch={false}
          aria-current={index === 0 ? 'location' : undefined}
          href={city.href}>{city.name}</Link>)}
      </div>
    </div>}
  </div>;
}
