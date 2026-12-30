import React from 'react';
import { GuidePortal } from '@/components/GuidePortal';
import { ltciGuide } from '@/lib/ltci-guide';
import { sitePath } from '@/lib/site-path';
import { portalMetadata } from '@/lib/portal-seo';

export const metadata = portalMetadata({
  path: '/quanguo/changhuxian/',
  title: '长护险指南 · 申请评估与护理服务查找',
  description: '区分机构护理与居家护理，按当地医保规定核对资格、评估申请和服务机构。当前提供广州详细办理资料及有日期的官方来源。',
});

const faq = [
  { title: '先从哪里开始？', body: '先确认老人参保地及需要的护理安排，再向当地医保部门核对是否适用长期护理保险、失能评估如何办理，以及当前执行的待遇条件。不同地区的办理规则、服务范围和待遇不能互相套用。' },
  { title: '怎么申请失能评估？', body: '请从参保地医保部门的官方平台或经办窗口核对申请人、材料及评估渠道。目前本站可核对的详细办理资料为广州，包含申请步骤、评估流程与逐项来源；其他地区暂不提供未经核对的材料清单或办理时限。' },
  { title: '住机构和在家护理怎么选？', body: '先向医保经办机构确认当前协议定点机构及可提供的服务类别，再根据老人居住和照护安排选择机构护理或居家护理。机构出现在养老名录、收费栏或上门服务列表中，不能单独证明其具备当前长护险服务资格。' },
  { title: '能报多少费用？', body: '参保条件、评估结论、服务项目和结算规则须按当地现行政策及经办机构审核执行。本页不提供全国统一报销比例、额度或个人资格结论。' },
  { title: '看到定点公示或年度考核就能使用吗？', body: '需要继续核对当前服务协议和项目。本站保存的广州年度考核反映对应年度情况，新增评估合格公示也不等于服务协议已正式生效；使用前请向医保经办机构与服务机构确认。' },
];

export default function NationalLtciGuide() {
  return <GuidePortal title="长护险指南" lead="先核对参保地与失能评估办理口径，再找相应护理服务。全国入口按地区查资料，待遇和资格以当地医保部门审核为准。" scope="当前可逐项核对的详细办理资料仅限广州；其他地区请以参保地医保部门为准。" toc={[{id:'local-scope',label:'适用范围'},{id:'questions',label:'办理问题'},{id:'care-choice',label:'护理安排'},{id:'national-ltci-sources',label:'资料来源'}]}>
    <section id="local-scope" className="guide-notice"><h2>目前可查的详细办理资料：广州</h2><p>本站目前只对广州办理流程保留了逐项官方来源，不把广州规则作为全国规则。其他地区请到当地医疗保障局官网或医保经办窗口核对。</p><a className="underlink" href={sitePath('/guangzhou/changhuxian/')}>查看广州申请步骤与官方资料 →</a></section>
    <section id="questions" aria-labelledby="questions-title" className="guide-reading"><h2 id="questions-title">办理前先确认</h2>{faq.map((item, index) => index < 3 ? <article key={item.title} className="guide-answer"><h3>{item.title}</h3><p>{item.body}</p></article> : <details key={item.title} className="guide-answer"><summary>{item.title}</summary><p>{item.body}</p></details>)}</section>
    <section id="care-choice" aria-labelledby="care-choice-title"><h2 id="care-choice-title">按护理安排查找资料</h2><div className="guide-split"><article><h3>机构护理</h3><p>准备入住养老机构或护理机构，先查机构档案与服务，再向参保地医保部门核对当前定点协议及待遇适用情况。</p><a href={sitePath('/quanguo/pingtai/')}>查找养老机构资料 →</a><small>机构目录不是全国长护险定点名单。</small></article><article><h3>居家护理</h3><p>老人住在家中，可先查列有上门／居家项目的机构，再确认当地长护险是否适用、机构能否承接以及服务范围。</p><a href={sitePath('/quanguo/shangmen/')}>查找上门养老服务线索 →</a><small>列有上门项目不代表属于长护险定点，也不证明当前可预约。</small></article></div></section>
    <section id="local-records" className="guide-evidence"><h2>广州医保公开记录</h2><p>年度考核和新增公示属于不同时间、不同环节的历史资料，查阅时请保留对应日期和资料范围。</p><p><a href={sitePath('/guangzhou/shangmen/?recordType=annual-assessment')}>2025年度综合考核记录 →</a>　<a href={sitePath('/guangzhou/shangmen/?recordType=designation-notice')}>新增定点评估合格公示记录 →</a></p></section>
    <section id="national-ltci-sources" className="guide-sources"><h2>已核对的地方来源</h2><ul>{ltciGuide.sources.map(source => <li key={source.id}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.title} ↗</a><div>适用地区：广州 · {source.publisher} · 发布于 <time dateTime={source.publishedAt}>{source.publishedAt}</time> · 核对日期 {source.accessedAt}</div><p>{source.scope}</p></li>)}</ul></section>
  </GuidePortal>;
}
