import React from 'react';
import { sitePath } from '@/lib/site-path';

const entries={
  archive:{href:'/quanguo/pingtai/',title:'查养老机构公开资料',text:'查看平台列示的服务、床位和资料日期。'},
  clues:{href:'/quanguo/cankao/',title:'按地区找机构线索',text:'输入机构名称或地址，核对来源表中的线索。'},
  official:{href:'/quanguo/laiyuan/',title:'核对地方官方来源',text:'查发布单位、公开名单以及资料覆盖范围。'},
  register:{href:'/quanguo/zhuti/',title:'核对登记主体候选',text:'登记主体不等于养老机构备案，签约前进一步核对。'},
  price:{href:'/quanguo/jiage/',title:'查看月费样本与对比',text:'对照同口径的月费范围，不把历史样本当当前报价。'},
  home:{href:'/quanguo/shangmen/',title:'查上门与居家服务',text:'按地区找公开线索，再核对服务时间和范围。'},
  community:{href:'/quanguo/shequ/',title:'查社区养老服务设施',text:'按省市找社区设施，核对来源中的地址。'},
  benefit:{href:'/quanguo/changhuxian/',title:'查看长期护理保险指南',text:'先查办理地和官方政策，再确认受理与评估。'},
  apply:{href:'/quanguo/banshi/',title:'查养老办事指南',text:'区分家庭和机构需要办理的事项与入口。'},
  rules:{href:'/rules/',title:'查看收录范围与方法',text:'了解快照、来源缺失、不同记录的核对口径。'},
  guides:{href:'/lanmu/kepu/',title:'查看探访与照护指南',text:'按家庭关心的问题，准备实地探访。'},
} as const;

export function PortalRelated({links,title='接着查这些资料'}:{links:readonly (keyof typeof entries)[];title?:string}){
  return <nav className="portal-related" aria-label={title}>
    <h2>{title}</h2>
    <ul>{links.map(key=>{
      const item=entries[key];
      return <li key={key}><a href={sitePath(item.href)} data-route-warm=""><strong>{item.title}</strong><small>{item.text}</small></a></li>;
    })}</ul>
  </nav>;
}
