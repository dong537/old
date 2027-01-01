import Link from 'next/link';
import { HomeOnlineTabs } from '@/components/HomeOnlineTabs';
import { HomeGuideArticles } from '@/components/HomeGuideArticles';
import { HomeTopicChecklist } from '@/components/HomeTopicChecklist';
import { HomeCostEstimate } from '@/components/HomeCostEstimate';
import { listSection } from '@/lib/policy-content';
import { sectionLabel } from '@/lib/policy-content-types';
import type { HomeChannel } from '@/lib/home-channels';

export function HomeChannelPanel({channel, homePreview = false}: {channel: HomeChannel; homePreview?: boolean}) {

  const news = listSection('zixun').slice().sort((a, b) => (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '')).slice(0, homePreview ? 7 : 5);
  const newsIds = new Set(news.map(item => item.id));
  const documents = listSection('zhengce').filter(item => !newsIds.has(item.id)).slice().sort((a, b) => (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '')).slice(0, homePreview ? 6 : 4);
  if (channel === 'zixun') return <section id="home-advice" className="home-news home-hub-section" aria-labelledby="home-policy-title">
              <div className="home-section-heading"><h2 id="home-policy-title">官方资讯</h2><Link href="/zhengce/?type=zixun">全部动态</Link></div>
              <p className="home-hub-lead">这里集中展示养老相关公开动态；点击标题可查看对应内容和发布时间。</p>
              <ul className="home-news-list">{news.map(item => <li key={item.id}><Link href={'/zhengce/' + item.id + '/'}><div><small>{item.source ?? sectionLabel[item.section]}</small><span>{item.title}</span></div>{item.releaseTime && <time dateTime={item.releaseTime}>{item.releaseTime.slice(0, 10)}</time>}</Link></li>)}</ul>
              <p className="home-hub-more"><Link href="/quanguo/banshi/#personal-items">想咨询怎么办？查看官方办事入口 <span aria-hidden="true">→</span></Link></p>
            </section>
  if (channel === 'zhengce') return <section id="home-government" className="home-news home-hub-section" aria-labelledby="home-government-title">
              <div className="home-section-heading"><h2 id="home-government-title">政府文件与政策</h2><Link href="/zhengce/">全部政策</Link></div>
              <p className="home-hub-lead">本栏目整理政策文件、法律法规和标准规范；具体适用对象、地区与时间以原文件为准。</p>
              <div className="home-hub-tags"><Link href="/zhengce/">政策文件</Link><Link href="/zhengce/?type=fagui">法律法规</Link><Link href="/zhengce/?type=biaozhun">标准规范</Link></div>
              <ul className="home-news-list">{documents.map(item=><li key={item.id}><Link href={'/zhengce/'+item.id+'/'}><div><small>{item.source ?? sectionLabel[item.section]}</small><span>{item.title}</span></div>{item.releaseTime && <time dateTime={item.releaseTime}>{item.releaseTime.slice(0,10)}</time>}</Link></li>)}</ul>
            </section>
  if (channel === 'kepu') return <section id="home-guide" className="home-guide home-hub-section" aria-labelledby="home-guide-title"><div className="home-section-heading"><h2 id="home-guide-title">生活科普</h2></div><p className="home-hub-lead">生活科普栏目整理养老准备与日常照护相关指南，帮助读者按主题查找所需信息。</p><HomeGuideArticles expandFirst={homePreview} /></section>
  if (channel === 'jigou') return <section id="home-institutions" className="home-hub-section home-hub-institutions" aria-labelledby="home-institutions-title">
              <div className="home-section-heading"><h2 id="home-institutions-title">机构与服务</h2><Link href="/quanguo/cankao/">查看机构目录</Link></div>
              <p className="home-hub-lead">可按地区查养老机构、社区养老设施和上门服务记录；公开记录不保证机构当前在营或仍提供对应服务。</p>
              <div className="home-hub-cards">
                <Link href="/quanguo/pingtai/"><strong>养老机构</strong><span>查机构记录与公开服务信息</span></Link>
                <Link href="/quanguo/shequ/"><strong>社区养老设施</strong><span>查社区照护设施及服务范围</span></Link>
                <Link href="/quanguo/shangmen/"><strong>居家上门服务</strong><span>按地区查上门服务记录</span></Link>
              </div>
              <HomeTopicChecklist type="institutions" title="查到机构之后" />
              <HomeOnlineTabs />
            </section>


  const benefits = channel === 'baozhang';
  const entries = benefits ? [
    { href:'/quanguo/banshi/#personal-items', label:'个人办事', desc:'查养老服务相关手续和官方办理入口' },
    { href:'/quanguo/changhuxian/', label:'长期护理保险', desc:'看看哪些地方有政策、在哪里办理' },
    { href:'/butie/', label:'养老补贴', desc:'查公开的补贴政策与申请条件' },
    { href:'/quanguo/banshi/#org-items', label:'机构办事', desc:'查机构登记、备案和运营相关入口' },
  ] : [
    { href:'/quanguo/jiage/', label:'价格参考', desc:'查按地区收录的月费样本，费用以实际咨询为准' },
    { href:'/quanguo/duibi/', label:'机构对比', desc:'把候选机构的价格、服务和资料放在一起看' },
  ];
  return <section id={benefits?'home-benefits':'home-costs'} className="home-hub-section home-hub-institutions" aria-labelledby="home-resource-title">
    <div className="home-section-heading"><h2 id="home-resource-title">{benefits?'办事与保障':'费用与对比'}</h2></div>
    <p className="home-hub-lead">{benefits ? '本栏目汇集养老补贴、长期护理保险和办事入口；办理条件及材料以当地主管部门公布的信息为准。' : '本栏目提供公开价格样本和机构资料对照；样本不等于实时报价，签约前应确认当前收费与服务范围。'}</p>
    <div className="home-hub-cards home-channel-resource-cards">{entries.map(item=><Link key={item.href} href={item.href}><strong>{item.label}</strong><span>{item.desc}</span></Link>)}</div>
    {benefits ? <HomeTopicChecklist type="benefits" title="办理前，先确认三件事" /> : <>
      <HomeCostEstimate />
      <HomeTopicChecklist type="costs" title="对比报价时，再核对两项" />
    </>}
  </section>;
}
