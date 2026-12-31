import { SITE_ORIGIN, sitePath } from '@/lib/site-path';
import { PortalNavigator } from '@/components/PortalNavigator';
import { portalCanonical, portalWebsiteSchema } from '@/lib/portal-seo';
import { organizationSchema, serializeJsonLd } from '@/lib/site-structured-data';
import type { Metadata } from 'next';
import Link from 'next/link';
import { SiteHeader } from '@/components/SiteHeader';
import { cityMenuItems } from '@/lib/city-menu';
import { getReferenceProvinceManifest } from '@/lib/institution-reference-static';
import { BackToTop } from '@/components/BackToTop';
import { privatePreview } from '@company-data';
import { catalog } from '@/lib/catalog';
import { SITE_ICP_NUMBER, SITE_ICP_URL, SITE_NAME } from '@/lib/site-brand';
import { listPublishedEditorialArticles } from '@/lib/editorial-content';
import { industryChainPath } from '@/lib/industry-chain';
import { publishedIndustryChainRecords } from '@/lib/industry-chain-static';
import './globals.css';
import './public-pages.css';
import './content-pages.css';
import './institution-detail.css';

export const metadata: Metadata = {
  metadataBase: new URL(SITE_ORIGIN + (process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH === '/eldercare' ? '/eldercare/' : '/')),
  title: { default: `${SITE_NAME} · 全国机构线索与官方来源`, template: `%s · ${SITE_NAME}` },
  description: '按省市查询养老机构来源线索、官方逐名记录与登记主体候选，逐条核对来源范围和资料日期。',
  openGraph: {
    type: 'website',
    siteName: SITE_NAME,
    locale: 'zh_CN',
    images: [{
      url: portalCanonical('/images/eldercare-share.jpg'),
      width: 1200,
      height: 630,
      alt: '养老信源平台分享图',
    }],
  },
  twitter: {
    card: 'summary_large_image',
    images: [portalCanonical('/images/eldercare-share.jpg')],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const regionCities = cityMenuItems(getReferenceProvinceManifest().provinces);
  const hasPublishedIndustryChainRecords = publishedIndustryChainRecords().length > 0;
  const organizationJsonLd = serializeJsonLd(organizationSchema());
  return <html lang="zh-CN" data-scroll-behavior="smooth"><body><div id="page-top" tabIndex={-1} className="flex min-h-screen flex-col outline-none">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: organizationJsonLd }} />
    <a href={sitePath("#main-content")} className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[70] focus:rounded-lg focus:bg-white focus:p-3">跳到主要内容</a>
    {privatePreview && <div className="border-b border-caution-line bg-caution-bg px-4 py-2 text-center text-sm text-caution"><strong>本机私有预览</strong> · 含第三方工商快照与全国平台已观察原件，仅在此电脑查看；公开构建不含这些资料。</div>}
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(portalWebsiteSchema()) }} />
    <PortalNavigator />
    <SiteHeader publishedAt={catalog.source.publishedAt} showMcaPreview={privatePreview} regionCities={regionCities} hasPublishedEditorialArticles={listPublishedEditorialArticles().length > 0} />
    <main id="main-content" tabIndex={-1} className="container-site flex flex-1 flex-col gap-7 py-7 outline-none lg:py-9">{children}</main>
    <footer className="site-footer">
      <nav aria-label="相关政务入口" className="site-footer-band"><div className="site-shell"><a href="https://www.mca.gov.cn/" target="_blank" rel="noopener noreferrer">中华人民共和国民政部</a><a href="https://yanglao.mca.gov.cn/#/homePage" target="_blank" rel="noopener noreferrer">全国养老服务信息平台</a><Link href={'/quanguo/laiyuan/'}>本站地方官方来源</Link><Link href={'/rules/'}>本站来源与方法</Link></div></nav>
      <div className="site-footer-main site-shell">
        <div><Link href={'/'} className="site-footer-brand">{SITE_NAME}</Link><p>整理养老机构线索、地方官方来源与登记主体候选。<br />入住前，请核对实际服务、费用与签约主体。</p><p className="site-footer-note">本站为独立资料整理项目；机构状态、床位和收费请以机构及主管部门最新信息为准。</p></div>
        <nav aria-label="页脚导航"><Link href={'/'}>返回首页</Link><Link href={'/quanguo/cankao/'}>全国机构线索</Link><Link href={'/quanguo/laiyuan/'}>官方来源</Link><Link href={'/quanguo/zhuti/'}>登记主体</Link><Link href={'/quanguo/gongshang/'}>可信工商</Link>{hasPublishedIndustryChainRecords && <Link href={industryChainPath}>养老产业链资料</Link>}<Link href={'/about/'}>关于本站</Link><Link href={'/rules/'}>来源与方法</Link><Link href={'/corrections/'}>资料纠错</Link></nav>
      </div>
      <div className="site-footer-record site-shell">
        <a href={SITE_ICP_URL} target="_blank" rel="noopener noreferrer">{SITE_ICP_NUMBER}</a>
      </div>
    </footer>
    <BackToTop />
  </div></body></html>;
}
