import { PortalRelated } from '@/components/PortalRelated';
import { portalCanonical, portalPageSchema } from '@/lib/portal-seo';
import { serializeJsonLd } from '@/lib/site-structured-data';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { HomeChannelPanel } from '@/components/HomeChannelPanel';
import { homeChannels } from '@/lib/home-channels';
import { homeStyles, homeRegionInteractionStyles } from '@/app/home-styles';

type Props = { params: Promise<{ slug: string }> };
export const dynamicParams = false;
export function generateStaticParams() { return homeChannels.map(({slug}) => ({slug})); }
export async function generateMetadata({params}: Props) {
  const {slug} = await params;
  const channel = homeChannels.find(item => item.slug === slug);
  if (!channel) notFound();
  return { title:channel.label, description:channel.brief, alternates:{canonical:portalCanonical('/lanmu/'+slug+'/')} };
}
export default async function ChannelPage({params}: Props) {
  const {slug} = await params;
  const channel = homeChannels.find(item => item.slug === slug);
  if (!channel) notFound();
  return <div className="home-page home-channel-page"><style>{homeStyles+homeRegionInteractionStyles}</style>
    <div className="home-shell home-channel-inner">
      <nav aria-label="当前位置"><Link href="/">首页</Link><span aria-hidden="true"> / </span><span>{channel.label}</span></nav>
      <h1>{channel.label}</h1><p>{channel.brief}</p>
      <HomeChannelPanel channel={channel.slug} />
      <script type="application/ld+json" dangerouslySetInnerHTML={{__html:serializeJsonLd(portalPageSchema({path:'/lanmu/'+slug+'/',title:channel.label,description:channel.brief}))}} />
      <PortalRelated links={channel.slug === 'kepu' ? ['archive','price','home'] : channel.slug === 'baozhang' ? ['benefit','apply','official'] : ['clues','official','rules']} />
    </div>
  </div>;
}
