import type { Metadata } from 'next';
import Link from 'next/link';
import { SourcePortalShell } from '@/components/SourcePortalShell';
import { industryChainPath, summarizeIndustryChainRecord } from '@/lib/industry-chain';
import { publishedIndustryChainRecords } from '@/lib/industry-chain-static';
import { portalCanonical } from '@/lib/portal-seo';
import { IndustryChainDirectory } from './IndustryChainDirectory';

const title = '养老产业链资料';
const description = '按名称、地区与资料类型查询已收录的养老机构、服务、产品、采购公告及政策资料，逐条核对原始来源。';

export const metadata: Metadata = {
  title,
  description,
  alternates: { canonical: portalCanonical(industryChainPath) },
  robots: { index: false, follow: true },
};

export default function IndustryChainPage() {
  const records = publishedIndustryChainRecords();
  return <SourcePortalShell title={title} category="平台整理内容" lead={description}>
    {records.length > 0
      ? <IndustryChainDirectory records={records.map(summarizeIndustryChainRecord)} />
      : <p className="m-0 text-body">暂无已收录的产业链资料。<Link className="underlink ml-2" href="/quanguo/laiyuan/">查看本站官方来源目录</Link></p>}
  </SourcePortalShell>;
}
