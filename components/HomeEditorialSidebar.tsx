import Link from 'next/link';
import { homeGuideArticles } from '@/lib/home-guide-articles';
import { listPolicyContent, listSection } from '@/lib/policy-content';

const sectionsIcons = {
  directories:'M3 20h18M5 20V7l7-4 7 4v13M9 9h1m4 0h1m-6 4h1m4 0h1m-5 7v-3h4v3',
  policies:'M6 3h9l4 4v14H6zM14 4v4h4M9 12h7m-7 4h7',
  guides:'M3 5h5a4 4 0 0 1 4 4v12a4 4 0 0 0-4-4H3zm18 0h-5a4 4 0 0 0-4 4v12a4 4 0 0 1 4-4h5z',
  latest:'M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
} as const;

const destinations = [
  { title:'找养老机构', hint:'按地区查机构', href:'/quanguo/cankao/', glyph:'directories' },
  { title:'社区养老', hint:'找附近服务点', href:'/quanguo/shequ/', glyph:'guides' },
  { title:'上门服务', hint:'查居家服务', href:'/quanguo/shangmen/', glyph:'latest' },
  { title:'机构办事', hint:'登记与备案', href:'/quanguo/banshi/#org-items', glyph:'policies' },
] as const;

function Icon({ glyph }: {glyph:keyof typeof sectionsIcons}) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={sectionsIcons[glyph]} /></svg>;
}
function SideHeader({ id, title, href, glyph }: { id:string; title:string; href:string; glyph:keyof typeof sectionsIcons }) {
  return <header className="home-side-heading"><h3 id={id}><Icon glyph={glyph}/><span>{title}</span></h3>
    <Link href={href} aria-label={title+'，查看全部'} prefetch={false}>全部 <span aria-hidden="true">→</span></Link></header>;
}

export function HomeEditorialSidebar() {
  const policySpotlights = [
    { kind:'政策文件', item:listSection('zhengce').find(item=>item.title.includes('常态化联合检查机制')) },
    { kind:'法律法规', item:listSection('fagui').find(item=>item.title==='养老机构管理办法') },
    { kind:'标准规范', item:listSection('biaozhun').find(item=>item.title==='养老服务领域已发布标准目录') },
  ].flatMap(({kind,item})=>item?[{kind,item}]:[]);
  const shown = new Set([...listSection('zixun').slice(0,7).map(item=>item.id), ...policySpotlights.map(({item})=>item.id)]);
  const recent = listPolicyContent().sort((a,b)=>(b.releaseTime??'').localeCompare(a.releaseTime??'')).filter(item=>{
    if (!item.releaseTime || shown.has(item.id)) return false;
    shown.add(item.id);
    return true;
  }).slice(0,3);
  return <aside className="home-editorial-rail" aria-label="养老资料精选">
    <section className="home-side-card home-side-directories" aria-labelledby="side-directories">
      <SideHeader id="side-directories" title="机构与服务入口" href="/lanmu/jigou/" glyph="directories"/>
      <ul className="home-side-destinations">{destinations.map(item=><li key={item.href}>
        <Link href={item.href} prefetch={false}><Icon glyph={item.glyph}/><span><strong>{item.title}</strong><small>{item.hint}</small></span></Link>
      </li>)}</ul>
    </section>
    <section className="home-side-card home-side-policies" aria-labelledby="side-policies">
      <SideHeader id="side-policies" title="政策焦点" href="/zhengce/" glyph="policies"/>
      <ul className="home-side-links">{policySpotlights.map(({kind,item})=><li key={kind}>
        <Link href={'/zhengce/'+item.id+'/'} prefetch={false}><small>{kind}</small><span>{item.title}</span></Link>
      </li>)}</ul>
    </section>
    <section className="home-side-card home-side-guides" aria-labelledby="side-guides">
      <SideHeader id="side-guides" title="照护精选" href="/lanmu/kepu/" glyph="guides"/>
      <ul className="home-side-links">{homeGuideArticles.slice(0,3).map(article=><li key={article.id}>
        <Link href={'/lanmu/kepu/#guide-'+article.id} prefetch={false}><small>{article.topic}</small><span>{article.title}</span></Link>
      </li>)}</ul>
    </section>
    <section className="home-side-card home-side-recent" aria-labelledby="side-recent">
      <SideHeader id="side-recent" title="近期发布" href="/zhengce/" glyph="latest"/>
      <ul className="home-side-links">{recent.map(item=><li key={item.id}>
        <Link href={'/zhengce/'+item.id+'/'} prefetch={false}><span>{item.title}</span><time dateTime={item.releaseTime!}>{item.releaseTime!.slice(0,10)}</time></Link>
      </li>)}</ul>
    </section>
  </aside>;
}
