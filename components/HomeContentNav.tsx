'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState, useTransition, type ReactNode } from 'react';
import { homeChannels, homeChannelFromLocation, homeChannelHref, type HomeChannel } from '@/lib/home-channels';

export function HomeContentNav({ panels, sidebar }: { panels: Record<HomeChannel, ReactNode>; sidebar: ReactNode }) {
  const router = useRouter();
  const [active,setActive] = useState<HomeChannel>('zixun');
  const [revision,setRevision] = useState(0);
  const [isPending,startTransition] = useTransition();
  useEffect(() => {
    const sync = () => {
      setActive(homeChannelFromLocation(location.search, location.hash));
      setRevision(previous => previous + 1);
    };
    sync();
    if (homeChannels.some(item => '#' + item.id === location.hash)) {
      document.getElementById('home-content-hub')?.scrollIntoView({behavior:'instant'});
    }
    window.addEventListener('popstate',sync);
    window.addEventListener('hashchange',sync);
    return () => {
      window.removeEventListener('popstate',sync);
      window.removeEventListener('hashchange',sync);
    };
  },[]);
  const current = homeChannels.find(item => item.slug === active)!;
  return <div className="home-content-grid">
    <div className="home-content-primary">
    <nav className="home-content-rail" aria-label="首页内容导航">
      <p>栏目浏览</p>
      <ol>{homeChannels.map((section,index) => <li key={section.id}>
        <Link href={homeChannelHref(section.slug)} prefetch={false} aria-label={section.label}
          aria-current={active===section.slug?'true':undefined}
          onClick={event => {
            if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
            event.preventDefault();
            const selected = new URL(window.location.href);
            selected.hash = '';
            selected.searchParams.set('channel',section.slug);
            if (section.slug !== active || location.hash) history.pushState(null,'',selected);
            setActive(section.slug);
            setRevision(previous => previous + 1);
            startTransition(() => router.refresh());
          }}>
          <span aria-hidden="true">{String(index+1).padStart(2,'0')}</span><strong>{section.label}</strong><b aria-hidden="true">{section.mobile}</b>
        </Link>
      </li>)}</ol>
    </nav>
    <div className="home-content-column-shell"><div className="home-guidance-column home-content-column" aria-busy={isPending}>
      <div className="home-channel-toolbar">
        <span>{current.brief}</span>
        <Link href={homeChannelHref(active)} prefetch={false}>进入栏目 <span aria-hidden="true">→</span></Link>
      </div>
      <div key={active + ':scroll'} className="home-channel-scroll" tabIndex={0} aria-label={current.label}>
        <div key={active + ':' + revision} className="home-channel-view" data-channel={active}>{panels[active]}</div>
      </div>
      <span className="sr-only" role="status">{isPending?'正在读取栏目资料':'当前栏目：'+current.label}</span>
    </div></div>
    </div>
    {sidebar}
  </div>;
}
