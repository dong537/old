'use client';

import Link from 'next/link';
import { useRef, useState } from 'react';
import { personGuideSnapshot } from '@/lib/person-guide';
import { sitePath } from '@/lib/site-path';

const tabs = [
  { id: 'personal', label: '个人事项' },
  { id: 'institution', label: '机构事项' },
  { id: 'guide', label: '官方入口' },
] as const;
type TabId = typeof tabs[number]['id'];

const guideLink = 'flex min-h-12 items-center border-b border-hair py-2 text-[15px] text-body no-underline transition-colors hover:text-brand focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand active:text-brand-ink';

export function HomeOnlineTabs() {
  const [active, setActive] = useState<TabId>('personal');
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  function handleKey(event: React.KeyboardEvent<HTMLButtonElement>, index: number) {
    const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length
      : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length
        : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    setActive(tabs[next].id);
    tabRefs.current[next]?.focus();
  }

  return <section id="online-services" aria-labelledby="online-services-title" className="min-w-0">
    <h3 id="online-services-title" className="home-online-title m-0 text-[18px] font-semibold text-ink">办事指南</h3>
    <div role="tablist" aria-label="办事指南类别" className="mt-5 flex max-w-full gap-5 overflow-x-auto border-b border-line sm:gap-7">
      {tabs.map((tab, index) => <button key={tab.id} ref={element => { tabRefs.current[index] = element; }}
        id={'online-tab-' + tab.id} role="tab" type="button" aria-selected={active === tab.id}
        aria-controls={'online-panel-' + tab.id} tabIndex={active === tab.id ? 0 : -1}
        onClick={() => setActive(tab.id)} onKeyDown={event => handleKey(event, index)}
        className={'min-h-11 shrink-0 whitespace-nowrap border-b-[3px] bg-transparent px-1 text-[15px] font-semibold transition-colors ' + (active === tab.id ? 'border-brand text-brand' : 'border-transparent text-body hover:text-brand')}>{tab.label}</button>)}
    </div>
    <div id="online-panel-personal" role="tabpanel" aria-labelledby="online-tab-personal" hidden={active !== 'personal'} className={active === 'personal' ? 'grid gap-3 pt-4' : 'hidden'}>
      <Link href={sitePath('/quanguo/banshi/#personal-items')} className={guideLink}>查看个人办事事项说明</Link>
      <Link href={sitePath('/quanguo/cankao/')} className={guideLink}>办理前查机构来源线索</Link>
      <Link href={sitePath('/rules/')} className={guideLink}>办理前核对资料日期</Link>
    </div>
    <div id="online-panel-institution" role="tabpanel" aria-labelledby="online-tab-institution" hidden={active !== 'institution'} className="pt-4">
      <Link href={sitePath('/quanguo/banshi/#org-items')} className={guideLink}>查看机构办事事项说明</Link>
    </div>
    <div id="online-panel-guide" role="tabpanel" aria-labelledby="online-tab-guide" hidden={active !== 'guide'} className={active === 'guide' ? 'grid gap-3 pt-4' : 'hidden'}>
      <Link href={sitePath('/quanguo/banshi/#guide-method')} className={guideLink}>核对办事指南来源与口径</Link>
      <a href={personGuideSnapshot.sourceUrl} target="_blank" rel="noopener noreferrer" className={guideLink}>打开全国养老服务信息平台办事指南</a>
    </div>
  </section>;
}
