import { portalCanonical, portalFaqSchema } from '@/lib/portal-seo';
import { serializeJsonLd } from '@/lib/site-structured-data';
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

const homeFaqItems = [
  {
    question: '全国机构名录里的记录代表什么？',
    answer: '全国机构目录依据全国养老服务信息平台公开快照整理。部分记录只有目录索引，部分记录还提供机构详情；本站会分别呈现这些记录，不把只有索引的条目说成已经核实的机构档案。地方民政部门发布的名单、登记主体候选和平台快照来自不同来源，覆盖地区、发布日期和字段都可能不同，因此分开查阅更容易保留原始口径，也不能把各目录数量相加后当作全国机构总数。',
  },
  {
    question: '页面上的床位、费用和服务是实时的吗？',
    answer: '不是。页面展示的是来源文件或平台快照中的记录，并非实时库存或报价。名单里的备案床位不代表目前有空床；预收费标记不提供具体金额、适用条件或退费约定；服务项目记录也不能单独证明机构当前仍在提供该项服务。详情页会说明资料来源和可确认的日期。联系机构前，请再确认当前是否接收、服务场所和照护范围、完整收费及签约主体，并向主管部门核实需要确认的登记或定点信息。',
  },
  {
    question: '怎样判断某家机构是否适合长者？',
    answer: '先按省市、名称或地址找到候选，再打开详情阅读来源字段和记录日期。目录用于查找线索，不提供服务质量评分、排名、空床查询或在线预约，也不能代替对长者身体状况和照护需求的评估。建议家属直接向机构询问接收条件、护理安排、费用构成和合同内容，并实地核对服务场所与实际运营主体。来源未提供的信息应视为未知，不能仅凭页面没有某项资料就认定该服务不存在。',
  },
  {
    question: '怎样核对记录的来源和适用范围？',
    answer: '打开记录详情，查看来源名称、原始链接、发布日期或资料期，以及本站说明的地区和字段边界。来源没有注明资料期时，页面会保留“原文未说明”，不会用本站接收日期替代。不同地区的名单可能只覆盖某个区、某类机构或特定公示批次；未收录不等于当地没有机构，名称相同也不自动证明是同一家。需要了解具体整理规则时，可查看收录范围与方法，并以机构和主管部门的最新答复为准。',
  },
] as const;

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
  const homeFaqJsonLd = serializeJsonLd(portalFaqSchema(homeFaqItems));
  return <div className="home-page"><style>{homeStyles + homeRegionInteractionStyles}</style>
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: homeFaqJsonLd }} />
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
        <section id="home-find" className="home-regions" aria-labelledby="home-find-title"><div className="home-section-heading"><h2 id="home-find-title">养老机构</h2><Link href="/quanguo/cankao/">全部目录</Link></div><p className="home-section-lead">按省市查看公开来源中的养老机构线索；详情和可核实字段因记录而异，目录未收录不代表当地没有相关机构。</p><HomeRegionDirectory manifest={referenceManifest} initialProvinceSlug={defaultProvince.slug} /></section>
      </div>
      <section id="home-answers" className="section-panel mt-7" aria-labelledby="home-answers-title">
        <h2 id="home-answers-title" className="m-0 text-xl font-semibold text-ink">查找养老机构时，怎样理解这些资料？</h2>
        <p className="mb-0 mt-2 text-[14px] leading-7 text-body">这些资料是按来源和日期整理的查找线索，不代表机构当前在营、空床或实时收费。先核对来源与资料时间，再向机构及主管部门确认当前信息。</p>
        <div className="mt-4 grid gap-5 text-[14px] leading-7 text-body md:grid-cols-2">
          {homeFaqItems.map(({ question, answer }) => <article key={question}>
            <h3 className="m-0 text-base font-semibold text-ink">{question}</h3>
            <p className="mb-0 mt-2">{answer}</p>
          </article>)}
        </div>
        <h3 className="mb-0 mt-5 text-base font-semibold text-ink">不同资料各自说明什么？</h3>
        <div className="table-wrap mt-2" role="region" aria-label="资料类型与使用边界，可横向滚动" tabIndex={0}>
          <table className="min-w-[680px] text-left text-sm">
            <caption className="sr-only">养老资料类型、可核对内容与使用边界</caption>
            <thead><tr><th scope="col">资料类型</th><th scope="col">适合核对</th><th scope="col">使用边界</th></tr></thead>
            <tbody>
              <tr><th scope="row">全国平台快照</th><td>平台公开记录、目录索引及来源字段</td><td>部分记录只有索引；快照不是全国全量或实时状态</td></tr>
              <tr><th scope="row">地方官方来源</th><td>地方部门公开名单及其发布范围</td><td>地区、机构类型和公示批次以原始来源为准</td></tr>
              <tr><th scope="row">登记主体候选</th><td>登记资料中的主体名称和可确认字段</td><td>不能单独证明主体与养老服务场所有经营关系</td></tr>
            </tbody>
          </table>
        </div>
        <p className="mb-0 mt-4 text-sm"><Link className="underlink" href="/rules/">查看收录范围与方法</Link></p>
      </section>
      <section id="home-content-hub" className="home-content-hub" aria-labelledby="home-content-title">
        <header className="home-content-intro"><div><h2 id="home-content-title">养老资讯与实用指南</h2><p>首页内容分为资讯、政策、生活科普、机构服务、办事保障和费用对比六类；选择栏目可查看对应资料和入口。</p></div></header>
        <HomeContentNav panels={panels} sidebar={<HomeEditorialSidebar />} />
      </section>
    </div>
    <section id="home-verify" className="home-source-band" aria-labelledby="home-verify-title"><div className="home-shell home-source-content"><div><h2 id="home-verify-title">每条资料，标明来源与时间</h2><p>民政部平台部分采集快照，非全国全量，不代表当前在营、空床或实时收费。</p></div><p className="sr-only">{platform.recordCount.toLocaleString('zh-CN')} 条去重平台记录，{platform.detailCount.toLocaleString('zh-CN')} 条有详情，{platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引。</p><div className="home-source-stats"><strong>{platform.recordCount.toLocaleString('zh-CN')}<small>条去重平台记录</small></strong><strong>{platform.detailCount.toLocaleString('zh-CN')}<small>条有详情记录</small></strong></div></div><div className="home-shell home-source-foot"><span>资料快照日期 {platform.csvExportDate} · {platform.indexOnlyCount.toLocaleString('zh-CN')} 条仅有索引</span><nav aria-label="本站资料入口"><Link href={'/quanguo/laiyuan/'}>地方官方来源</Link><Link href={'/quanguo/zhuti/'}>登记主体候选</Link>{hasPublishedIndustryChainRecords && <Link href={industryChainPath}>养老产业链资料</Link>}<Link href={'/rules/'}>收录范围与方法 →</Link></nav></div></section>
  </div>;
}
