import { PageTitle } from '@/components/DirectoryUi';
import { portalMetadata } from '@/lib/portal-seo';
import Link from 'next/link';

export const metadata = portalMetadata({
  path: '/about/',
  title: '关于本站',
  description: '了解养老信源的服务目标、资料整理方式、公开来源范围和使用边界。',
});

export default function AboutPage() {
  return <article className="space-y-6">
    <nav aria-label="面包屑" className="portal-breadcrumb"><Link href="/">首页</Link><span>›</span><strong>关于本站</strong></nav>
    <PageTitle title="关于养老信源" lead="养老信源是一个整理养老机构线索、地方官方来源记录和登记主体候选资料的公开查询项目。" />

    <section className="space-y-3" aria-labelledby="about-purpose">
      <h2 id="about-purpose" className="text-lg font-semibold">本站提供什么信息</h2>
      <p className="text-body">本站把不同来源的养老服务资料按地区和记录类型整理，帮助读者查看机构名称线索、地方公开名单、来源范围和资料日期。每个目录的覆盖范围由其来源决定，页面会尽量说明一条记录来自什么资料、记录何时发布，以及仍有哪些字段未知。不同来源中的同名记录不会因为名称相似就自动认定为同一家机构。</p>
      <p className="text-body">本站收录的资料包括地方部门公开来源、全国养老服务信息平台的部分目录观察，以及单独标明的登记主体候选记录。它们的口径和时间不完全相同，不能直接相加成全国机构总数。有关某个目录的样本范围、记录数量和日期，请查看对应页面的来源说明。</p>
    </section>

    <section className="space-y-3" aria-labelledby="about-standards">
      <h2 id="about-standards" className="text-lg font-semibold">资料如何整理和使用</h2>
      <p className="text-body">本站保留资料的原始来源和可确认日期，并在来源不足时标注未知。登记主体候选不自动证明其与养老机构存在经营关系；历史名单和平台快照也不代表机构目前仍在运营。请在入住、探访或签约前，向机构和主管部门核对当前服务、收费、床位与签约主体。</p>
      <p className="text-body">本站是独立资料整理项目，当前提供公开资料查询，不提供机构质量认证、收费担保、实时空床、预约或交易服务。名单收录、页面排序和资料缺失都不构成对机构的推荐或评价。本站来源范围和字段口径见<Link className="underlink" href="/rules/">来源与方法</Link>。</p>
    </section>

    <section className="space-y-3" aria-labelledby="about-feedback">
      <h2 id="about-feedback" className="text-lg font-semibold">联系本站与资料纠错</h2>
      <p className="text-body">本站目前没有公开的联系邮箱或联系电话，在线资料纠错服务也尚未开通。打开纠错页面或填写草稿不表示资料已经送达或进入处理队列。服务开通前，请勿在页面中填写个人敏感信息，也不要把本站内容当作当前机构服务承诺。</p>
      <p className="text-body"><Link className="underlink" href="/corrections/">查看资料纠错页面和当前服务状态</Link>。涉及机构即时服务、收费或入住条件的问题，请通过机构或主管部门公布的渠道直接核实。</p>
    </section>
  </article>;
}
