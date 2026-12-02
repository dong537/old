import Link from 'next/link';
import { HomeOnlineTabs } from '@/components/HomeOnlineTabs';
import { HomeRegionDirectory } from '@/components/HomeRegionDirectory';
import { HomeSearchTabs } from '@/components/HomeSearchTabs';
import { getPublishedInstitutionArticle, institutionArticleHref } from '@/lib/institution-articles';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { summarizeMcaCatalog } from '@/lib/mca-catalog-scope';
import { listSection } from '@/lib/policy-content';
import referenceManifest from '@/public/data/qcc-institutions/manifest.v1.json';
import { homeStyles } from './home-styles';

export const metadata = { title: '养老机构与服务查询 · 全国机构线索与官方来源', description: '查找养老机构、服务与费用，核对地方官方名单和资料来源。' };

export default function HomePage() {
  const platform = summarizeMcaCatalog(mcaCatalogLoader.getManifest());
  const featuredArticle = getPublishedInstitutionArticle('BA7E6A754BB0A66AE053E897A6C0B507', 'longtan-zhaoru-bed-fee-source-guide');
  const news = [...new Map([...listSection('zhengce'), ...listSection('zixun')].map(item => [item.id, item])).values()].sort((a, b) => (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '')).slice(0, 5);
  return <div className="home-page"><style>{homeStyles}</style>
    <section id="home-hero" className="home-hero" aria-labelledby="home-title"><div className="home-shell home-hero-inner"><div className="home-hero-copy"><h1 id="home-title">养老机构与服务查询</h1><p className="home-hero-subtitle">了解机构、服务与费用，核对每一条资料来源。</p><HomeSearchTabs /></div><span className="home-illustration-note">养老场景插画</span></div></section>
    <nav className="home-service-bar home-shell" aria-label="搜索快捷入口"><strong>常用服务</strong><Link href="/quanguo/pingtai/">全部机构</Link><Link href="/quanguo/jiage/">费用与服务对比</Link><Link href="/quanguo/shangmen/">上门服务</Link><Link href="/quanguo/changhuxian/">长护险指南</Link><Link href="/quanguo/laiyuan/">核对官方来源</Link></nav>
    <main className="home-shell home-main-content"><div className="home-service-layout">
      <section id="home-find" className="home-regions" aria-labelledby="home-find-title"><div className="home-region-intro"><div className="home-section-heading"><h2 id="home-find-title">按地区查找</h2><Link href="/quanguo/cankao/">全部目录</Link></div><p>企查查来源表中的机构线索，与民政部平台快照分开核对。</p><span className="home-source-label">企查查来源表</span></div><HomeRegionDirectory provinces={referenceManifest.provinces} /></section>
      <section className="home-guide" aria-label="办事指南"><div className="home-section-heading"><h2>办事指南</h2><Link href="/quanguo/banshi/">查看全部</Link></div><HomeOnlineTabs /><p className="home-guide-note">本站整理办理口径，不受理申请；请到官方渠道核实办理。</p></section>
    </div><div className="home-editorial-layout">
      <section id="home-reading" aria-labelledby="home-reading-title"><div className="home-section-heading"><h2 id="home-reading-title">资料解读</h2><Link href="/quanguo/pingtai/">查看机构资料</Link></div>{featuredArticle && <article className="home-featured-article"><div className="home-article-kicker"><span>机构资料解读</span><time dateTime={featuredArticle.evidenceAsOf}>{featuredArticle.evidenceAsOf}</time></div><h3><Link href={institutionArticleHref(featuredArticle.institutionId, featuredArticle.slug)}>{featuredArticle.title}</Link></h3><p>{featuredArticle.summary}</p><div className="home-article-bottom"><span>依据资料观察于 <time dateTime={featuredArticle.evidenceAsOf}>{featuredArticle.evidenceAsOf}</time></span><Link href={institutionArticleHref(featuredArticle.institutionId, featuredArticle.slug)}>阅读全文 →</Link></div></article>}<div className="home-reading-links"><Link href="/quanguo/jiage/">看清收费项目，再比较养老费用</Link><Link href="/quanguo/banshi/#personal-items">查看办理条件与咨询渠道</Link></div></section>
      <section aria-labelledby="home-policy-title"><div className="home-section-heading"><h2 id="home-policy-title">政策与资讯</h2><Link href="/zhengce/">更多资讯</Link></div><ul className="home-news-list">{news.map(item => <li key={item.id}><Link href={'/zhengce/' + item.id + '/'}><span>{item.title}</span>{item.releaseTime && <time dateTime={item.releaseTime}>{item.releaseTime.slice(0, 10)}</time>}</Link></li>)}</ul><p className="home-news-note">来源：全国养老服务信息平台内容快照，政策以官方原文为准。</p></section>
    </div></main>
    <section id="home-verify" className="home-source-band" aria-labelledby="home-verify-title"><div className="home-shell home-source-content"><div><h2 id="home-verify-title">每条资料，标明来源与时间</h2><p>民政部平台部分采集快照，非全国全量，不代表当前在营、空床或实时收费。</p></div><p className="sr-only">{platform.recordCount.toLocaleString('zh-CN')} 个不重复平台 ID，{platform.detailCount.toLocaleString('zh-CN')} 条有详情，{platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引。</p><div className="home-source-stats"><strong>{platform.recordCount.toLocaleString('zh-CN')}<small>个不重复平台 ID</small></strong><strong>{platform.detailCount.toLocaleString('zh-CN')}<small>条有详情记录</small></strong></div></div><div className="home-shell home-source-foot"><span>平台 CSV 导出日期 {platform.csvExportDate} · {platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引</span><nav aria-label="本站资料入口"><Link href="/quanguo/laiyuan/">地方官方来源</Link><Link href="/quanguo/zhuti/">登记主体候选</Link><Link href="/rules/">收录范围与方法 →</Link></nav></div></section>
  </div>;
}
