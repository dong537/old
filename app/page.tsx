import Link from 'next/link';
import { preload } from 'react-dom';
import { HomeOnlineTabs } from '@/components/HomeOnlineTabs';
import { HomeRegionDirectory } from '@/components/HomeRegionDirectory';
import { HomeSearchTabs } from '@/components/HomeSearchTabs';
import { mcaCatalogLoader } from '@/lib/mca-catalog-static';
import { summarizeMcaCatalog } from '@/lib/mca-catalog-scope';
import { getReferenceCityIndex, getReferenceProvinceManifest } from '@/lib/institution-reference-static';
import { referenceRecordsWithDetailIds } from '@/lib/institution-reference-search';
import { listSection } from '@/lib/policy-content';
import { sitePath } from '@/lib/site-path';
import { homeRegionInteractionStyles, homeStyles } from './home-styles';

export const metadata = { title: '养老机构与服务查询 · 全国机构线索与官方来源', description: '查找养老机构、服务与费用，核对地方官方名单和资料来源。' };

export default function HomePage() {
  const courtyardImage = sitePath('/images/eldercare-courtyard.webp');
  preload(courtyardImage, { as: 'image', fetchPriority: 'high' });
  const platform = summarizeMcaCatalog(mcaCatalogLoader.getManifest());
  const referenceManifest = getReferenceProvinceManifest();
  const defaultProvince = referenceManifest.provinces.find(item => item.name === '广东省') ?? referenceManifest.provinces[0];
  const defaultCity = defaultProvince.cities[0];
  const initialIndex = getReferenceCityIndex(defaultProvince.slug, defaultCity.slug);
  if (!initialIndex) throw new Error('首页默认地区的来源线索索引缺失。');
  const news = [...new Map([...listSection('zhengce'), ...listSection('zixun')].map(item => [item.id, item])).values()].sort((a, b) => (b.releaseTime ?? '').localeCompare(a.releaseTime ?? '')).slice(0, 5);
  return <div className="home-page"><style>{homeStyles + homeRegionInteractionStyles}</style>
    <section id="home-hero" className="home-hero" aria-labelledby="home-title" style={{ backgroundImage: `url("${courtyardImage}")` }}><div className="home-shell home-hero-inner"><div className="home-hero-copy"><h1 id="home-title">养老机构与服务查询</h1><p className="home-hero-subtitle">了解机构、服务与费用，核对每一条资料来源。</p><HomeSearchTabs /></div><span className="home-illustration-note">养老场景插画</span></div></section>
    <div className="home-shell home-main-content"><div className="home-service-layout">
      <section id="home-find" className="home-regions" aria-labelledby="home-find-title"><div className="home-section-heading"><h2 id="home-find-title">按地区查找</h2><Link href="/quanguo/cankao/">全部目录</Link></div><HomeRegionDirectory manifest={referenceManifest} initialProvinceSlug={defaultProvince.slug} initialCitySlug={defaultCity.slug} initialRecords={referenceRecordsWithDetailIds(initialIndex.records).slice(0, 10)} /></section>
      <section className="home-guide" aria-label="办事指南"><div className="home-section-heading"><h2>办事指南</h2><Link href="/quanguo/banshi/">查看全部</Link></div><HomeOnlineTabs /></section>
    </div><div className="home-editorial-layout home-policy-layout">
      <section aria-labelledby="home-policy-title"><div className="home-section-heading"><h2 id="home-policy-title">政策咨询</h2><Link href="/zhengce/">查询政策文件</Link></div><ul className="home-news-list">{news.map(item => <li key={item.id}><Link href={'/zhengce/' + item.id + '/'}><span>{item.title}</span>{item.releaseTime && <time dateTime={item.releaseTime}>{item.releaseTime.slice(0, 10)}</time>}</Link></li>)}</ul></section>
    </div></div>
    <section id="home-verify" className="home-source-band" aria-labelledby="home-verify-title"><div className="home-shell home-source-content"><div><h2 id="home-verify-title">每条资料，标明来源与时间</h2><p>民政部平台部分采集快照，非全国全量，不代表当前在营、空床或实时收费。</p></div><p className="sr-only">{platform.recordCount.toLocaleString('zh-CN')} 条去重平台记录，{platform.detailCount.toLocaleString('zh-CN')} 条有详情，{platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引。</p><div className="home-source-stats"><strong>{platform.recordCount.toLocaleString('zh-CN')}<small>条去重平台记录</small></strong><strong>{platform.detailCount.toLocaleString('zh-CN')}<small>条有详情记录</small></strong></div></div><div className="home-shell home-source-foot"><span>资料快照日期 {platform.csvExportDate} · {platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引</span><nav aria-label="本站资料入口"><Link href="/quanguo/laiyuan/">地方官方来源</Link><Link href="/quanguo/zhuti/">登记主体候选</Link><Link href="/rules/">收录范围与方法 →</Link></nav></div></section>
  </div>;
}
