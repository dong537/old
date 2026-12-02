'use client';

import Link from 'next/link';
import { useMemo, useState } from 'react';

type City = { slug: string; name: string; count: number };
type Province = { slug: string; name: string; count: number; cities: City[] };

export function HomeRegionDirectory({ provinces }: { provinces: Province[] }) {
  const defaultIndex = Math.max(0, provinces.findIndex(item => item.name === '广东省'));
  const [selectedSlug, setSelectedSlug] = useState(provinces[defaultIndex]?.slug ?? '');
  const [expanded, setExpanded] = useState(false);
  const selected = useMemo(() => provinces.find(item => item.slug === selectedSlug) ?? provinces[0], [provinces, selectedSlug]);
  if (!selected) return null;
  return <div className="home-region-content">
    <div className="home-region-row">
      <h3>省份</h3>
      <div className="home-province-options" aria-label="省份快捷选择">
        {provinces.map((province, index) => <button key={province.slug} type="button" hidden={!expanded && index >= 12}
          className="home-province-choice" aria-pressed={province.slug === selected.slug}
          onClick={() => setSelectedSlug(province.slug)}>{province.name}</button>)}
        {provinces.length > 12 && <button type="button" className="home-expand-provinces" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>{expanded ? '收起省份' : '更多省份'} <span aria-hidden="true">⌄</span></button>}
      </div>
    </div>
    <div className="home-region-row home-city-row">
      <h3>城市</h3>
      <div className="home-city-options">{selected.cities.map(city => <Link key={city.slug} href={`/quanguo/cankao/?province=${selected.slug}&city=${city.slug}`} className="home-city-choice">{city.name}</Link>)}</div>
    </div>
    <div className="home-region-bottom"><p>已选：<strong>{selected.name}</strong> <span>· 来源线索，非当前在营名录</span></p><Link className="home-region-go" href={'/quanguo/cankao/sheng/' + selected.slug + '/'}>查看地区线索 <span aria-hidden="true">→</span></Link></div>
  </div>;
}
