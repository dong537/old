import { portalCanonical } from '@/lib/portal-seo';
import Link from 'next/link';
import type { Metadata } from 'next';
import { preload } from 'react-dom';
import type { ReactElement } from 'react';
import { HomeContentNav } from '@/components/HomeContentNav';
import { HomeEditorialSidebar } from '@/components/HomeEditorialSidebar';
import { HomeChannelPanel } from '@/components/HomeChannelPanel';
import { HomeRegionDirectory } from '@/components/HomeRegionDirectory';
import { HomeSearchTabs } from '@/components/HomeSearchTabs';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { summarizeMcaCatalog } from '@/lib/mca-catalog-scope';
import { getReferenceProvinceManifest } from '@/lib/institution-reference-static';
import { industryChainPath } from '@/lib/industry-chain';
import { publishedIndustryChainRecords } from '@/lib/industry-chain-static';
import { homeChannels, type HomeChannel } from '@/lib/home-channels';
import { sectionLabel } from '@/lib/policy-content-types';
import { sitePath } from '@/lib/site-path';
import { SITE_NAME } from '@/lib/site-brand';
import { homeRegionInteractionStyles, homeStyles } from './home-styles';

const homeTitle = '养老机构与服务查询 · 全国机构线索与官方来源';
const homeDescription = '查找养老机构、服务与费用，核对地方官方名单和资料来源。';
const homeCanonical = portalCanonical('/');
const homeShareImage = {
  url: portalCanonical('/images/eldercare-share.jpg'),
  width: 1200,
  height: 630,
  alt: '养老信源首页的庭院插画',
};

export const metadata: Metadata = {
  title: homeTitle,
  description: homeDescription,
  alternates: { canonical: homeCanonical },
  openGraph: {
    type: 'website', siteName: SITE_NAME, locale: 'zh_CN',
    url: homeCanonical, title: homeTitle, description: homeDescription, images: [homeShareImage],
  },
  twitter: { card: 'summary_large_image', title: homeTitle, description: homeDescription, images: [homeShareImage] },
};

export default function HomePage() {
  const courtyardImage = sitePath('/images/eldercare-courtyard.webp');
  preload(courtyardImage, { as: 'image', fetchPriority: 'high' });
  const platform = summarizeMcaCatalog(mcaCatalogLoader.getManifest());
  const hasPublishedIndustryChainRecords = publishedIndustryChainRecords().length > 0;
  const referenceManifest = getReferenceProvinceManifest();
  const defaultProvince = referenceManifest.provinces.find(item => item.name === '广东省') ?? referenceManifest.provinces[0];
  const popularCityNames = ['北京市', '上海市', '广州市', '深圳市', '杭州市', '成都市', '武汉市', '南京市'];
  const popularCities = popularCityNames.flatMap(name => {
    for (const province of referenceManifest.provinces) {
      const city = province.cities.find(item => item.name === name);
      if (city) return [{ province, city }];
    }
    return [];
  });
  const panels = Object.fromEntries(homeChannels.map(({slug}) => [slug, <HomeChannelPanel key={slug} channel={slug} homePreview />])) as Record<HomeChannel, ReactElement>;
  return <div className="home-page"><style>{homeStyles + homeRegionInteractionStyles}</style>
    <section id="home-hero" className="home-hero" aria-labelledby="home-title" style={{ backgroundImage: `url("${courtyardImage}")` }}><div className="home-shell home-hero-inner"><div className="home-hero-copy"><h1 id="home-title" className="home-title-groups"><span>找机构</span>{" "}<span>查费用</span>{" "}<span>看服务</span></h1><p className="home-hero-subtitle">按地区浏览养老信息，核对机构资料与官方来源。</p><HomeSearchTabs />{popularCities.length > 0 && <nav className="home-popular-cities" aria-labelledby="home-popular-cities-label"><span className="home-popular-cities-label" id="home-popular-cities-label"><svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M20 10c0 5-8 10-8 10s-8-5-8-10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg>常用城市</span><div className="home-city-shortcuts">{popularCities.map(({ province, city }) => <Link key={city.slug} href={'/quanguo/cankao/?' + new URLSearchParams({ province: province.slug, city: city.slug })}>{city.name}</Link>)}</div></nav>}</div></div></section>
    <nav className="home-shortcut-shell home-shell" aria-label="常用服务"><ul className="home-shortcuts">
      <li><Link href={'/quanguo/pingtai/'}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 21h18M5 21V7l7-4 7 4v14M9 10h1m4 0h1m-6 4h1m4 0h1m-5 7v-4h4v4" /></svg><span><strong>找养老院</strong><small>民政部平台资料快照</small></span></Link></li>
      <li><Link href={'/quanguo/shangmen/'}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 21s-7-4.4-7-11a7 7 0 0 1 14 0c0 6.6-7 11-7 11Z" /><path d="M9 10h6m-3-3v6" /></svg><span><strong>上门服务</strong><small>查找居家服务记录</small></span></Link></li>
      <li><Link href={'/quanguo/jiage/'}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 19V5m0 14h17M8 15l4-4 3 2 5-6" /></svg><span><strong>查价格</strong><small>查看机构月费样本</small></span></Link></li>
      <li><Link href={'/quanguo/changhuxian/'}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 21s-8-4.3-8-11V5l8-3 8 3v5c0 6.7-8 11-8 11Z" /><path d="M8.5 12h7m-3.5-3.5v7" /></svg><span><strong>长护险</strong><small>了解办理流程与范围</small></span></Link></li>
      <li><Link href={'/quanguo/banshi/'}><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M7 3h8l4 4v14H7zM15 3v5h5M10 13h6m-6 4h6" /></svg><span><strong>办事指南</strong><small>查询个人办事事项</small></span></Link></li>
    </ul></nav>
    <div className="home-shell home-main-content">
      <div className="home-service-layout home-service-layout-wide">
        <section id="home-find" className="home-regions" aria-labelledby="home-find-title"><div className="home-section-heading"><h2 id="home-find-title">养老机构</h2><Link href="/quanguo/cankao/">全部目录</Link></div><HomeRegionDirectory manifest={referenceManifest} initialProvinceSlug={defaultProvince.slug} /></section>
      </div>
      <section id="home-content-hub" className="home-content-hub" aria-labelledby="home-content-title">
        <header className="home-content-intro"><div><h2 id="home-content-title">养老资讯与实用指南</h2><p>从官方消息到日常照护，把需要查的资料放在一起。</p></div></header>
        <HomeContentNav panels={panels} sidebar={<HomeEditorialSidebar />} />
      </section>
    </div>
    <section id="home-verify" className="home-source-band" aria-labelledby="home-verify-title"><div className="home-shell home-source-content"><div><h2 id="home-verify-title">每条资料，标明来源与时间</h2><p>民政部平台部分采集快照，非全国全量，不代表当前在营、空床或实时收费。</p></div><p className="sr-only">{platform.recordCount.toLocaleString('zh-CN')} 条去重平台记录，{platform.detailCount.toLocaleString('zh-CN')} 条有详情，{platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引。</p><div className="home-source-stats"><strong>{platform.recordCount.toLocaleString('zh-CN')}<small>条去重平台记录</small></strong><strong>{platform.detailCount.toLocaleString('zh-CN')}<small>条有详情记录</small></strong></div></div><div className="home-shell home-source-foot"><span>资料快照日期 {platform.csvExportDate} · {platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引</span><nav aria-label="本站资料入口"><Link href={'/quanguo/laiyuan/'}>地方官方来源</Link><Link href={'/quanguo/zhuti/'}>登记主体候选</Link>{hasPublishedIndustryChainRecords && <Link href={industryChainPath}>养老产业链资料</Link>}<Link href={'/rules/'}>收录范围与方法 →</Link></nav></div></section>
  </div>;
}
