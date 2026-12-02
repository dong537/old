'use client';

import { useState } from 'react';
import { sitePath } from '@/lib/site-path';

const tabs = [
  { id: 'institutions', label: '养老机构', action: '/quanguo/pingtai/', placeholder: '输入机构名称、地区或地址' },
  { id: 'services', label: '上门服务', action: '/quanguo/shangmen/', placeholder: '输入机构名称、地址或服务项目' },
  { id: 'reference', label: '机构线索', action: '/quanguo/cankao/', placeholder: '输入来源表中的机构名称或地区' },
] as const;

export function HomeSearchTabs() {
  const [active, setActive] = useState(0);
  const tab = tabs[active];
  return <div className="home-search-module">
    <div role="tablist" aria-label="服务查询类别" className="home-search-tabs">
      {tabs.map((item, index) => <button key={item.id} type="button" role="tab" id={'home-search-tab-' + item.id}
        aria-controls="home-search-panel" aria-selected={active === index} tabIndex={active === index ? 0 : -1}
        onClick={() => setActive(index)} onKeyDown={event => {
          const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length : -1;
          if (next < 0) return; event.preventDefault(); setActive(next);
          document.getElementById('home-search-tab-' + tabs[next].id)?.focus();
        }}>{item.label}</button>)}
    </div>
    <div role="tabpanel" id="home-search-panel" aria-labelledby={'home-search-tab-' + tab.id}>
      <form action={sitePath(tab.action)} method="get" role="search" aria-label="养老机构与服务检索" className="home-hero-search">
        <label htmlFor="home-keyword" className="sr-only">机构名称、地区或服务项目</label>
        <input id="home-keyword" name="q" type="search" maxLength={80} placeholder={tab.placeholder} />
        <button type="submit">搜索</button>
      </form>
    </div>
  </div>;
}
