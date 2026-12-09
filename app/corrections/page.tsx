import Link from 'next/link';
import { PageTitle } from '@/components/DirectoryUi';
import { CorrectionForm } from '@/components/CorrectionForm';

export const metadata = {
  title: '资料纠错 · 提交可核实的资料',
  description: '通过站内中文表单准备养老机构资料纠错，了解隐私保护、核实和更新流程。',
};

export default function CorrectionPage() {
  return <main className="correction-page">
    <nav aria-label="面包屑" className="portal-breadcrumb"><Link href="/">首页</Link><span>›</span><strong>资料纠错</strong></nav>
    <PageTitle title="资料纠错" lead="发现机构名称、地址、收费、服务或资料日期有误时，可在这里说明问题并提供可核实的参考资料。" />
    <div className="correction-layout">
      <CorrectionForm />
      <aside className="correction-guidance" aria-labelledby="correction-guidance-title">
        <h2 id="correction-guidance-title">提交前请准备</h2>
        <ol>
          <li><strong>说明具体问题</strong><span>指出页面中哪项资料有误，不必填写技术编号。</span></li>
          <li><strong>提供核对依据</strong><span>优先填写政府部门、机构官网或公开文件的链接和日期。</span></li>
          <li><strong>保护个人隐私</strong><span>不要填写老人病历、身份证号码、家庭住址等敏感信息。</span></li>
        </ol>
        <section aria-labelledby="correction-review-title">
          <h3 id="correction-review-title">我们如何核实</h3>
          <p>资料送达后会与公开来源逐项核对。能够证实的内容再进入资料更新；无法核实的内容不会直接改写。</p>
        </section>
        <p className="correction-guidance-link"><Link href="/rules/#freshness">查看资料日期与更新口径 →</Link></p>
      </aside>
    </div>
  </main>;
}
