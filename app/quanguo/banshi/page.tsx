import { PortalCollection } from '@/components/PortalCollection';
import { portalCanonical } from '@/lib/portal-seo';
import type { Metadata } from 'next';
import { GuidePortal } from '@/components/GuidePortal';
import { personGuides, personGuideSnapshot, type PersonGuideItem } from '@/lib/person-guide';

export const metadata: Metadata = {
  alternates: { canonical: portalCanonical('/quanguo/banshi/') },
  title: '办事指南 · 在线办理事项说明',
  description: '全国养老服务信息平台「在线办理」栏目刊载的机构事项与个人事项办事指南：机构备案、等级评定、机构补贴、困难老年人集中照护补贴、入住预约、高龄津贴等。事项名称与实施主体来自官方接口，办理口径由本站按可核验政策补充。',
};

function GuideCard({ item }: { item: PersonGuideItem }) {
  const type = [item.handleType, item.itemType, item.level].filter(Boolean).join(' · ');
  return <li className="banshi-card">
    <article aria-labelledby={'banshi-item-' + item.code}>
      <header className="banshi-card-head">
        <h3 id={'banshi-item-' + item.code}>{item.name}</h3>
        <span className="banshi-item-status" data-tone={item.online ? 'fee' : 'offline'}>
          {item.online ? item.free ? '不收费' : '收费，以受理窗口为准' : '官方尚未提供在线办理'}
        </span>
      </header>
      <dl className="banshi-facts">
        <div><dt>实施主体</dt><dd>{item.mainBody}</dd></div>
        {item.online && <div><dt>办理类型</dt><dd>{type || '官方未说明'}</dd></div>}
      </dl>
      <details className="banshi-detail">
        <summary><span>办理说明</span><span className="banshi-detail-note">本站补充</span><span className="banshi-chevron" aria-hidden="true" /></summary>
        <div className="banshi-detail-body">
          <ul>{item.guidance.map(g => <li key={g}>{g}</li>)}</ul>
          <dl className="banshi-detail-meta">
            <div><dt>事项编号</dt><dd>{item.code}</dd></div>
            {item.online && <div><dt>发布时间</dt><dd><time dateTime={item.publishedAt}>{item.publishedAt}</time></dd></div>}
          </dl>
          {item.online && item.officialMissing.length > 0 && <p className="banshi-source-missing">
            官方原页面未提供：{item.officialMissing.join('、')}。请以{item.mainBody}公布的现行规定与窗口告知为准。
          </p>}
        </div>
      </details>
    </article>
  </li>;
}

export default function PersonGuidePage() {
  const orgItems = personGuides.filter(i => i.category === '机构事项');
  const personalItems = personGuides.filter(i => i.category === '个人事项');

  return <div className="banshi-portal">
    <GuidePortal title="办事指南"
      lead={<>先选择机构或个人事项，核对实施主体和费用。需要了解具体口径时，再展开事项说明。</>}
      scope={<><a href={personGuideSnapshot.sourceUrl} target="_blank" rel="noopener noreferrer">查看全国养老服务信息平台原栏目 ↗</a><span className="banshi-snapshot">快照 {personGuideSnapshot.capturedAt}</span></>}
      toc={[{ id: 'org-items', label: '机构事项' }, { id: 'personal-items', label: '个人事项' }, { id: 'guide-method', label: '来源与口径' }]}>
      <section aria-labelledby="org-items" className="banshi-section">
        <div className="banshi-section-head"><h2 id="org-items">机构事项</h2><span>{orgItems.length} 项</span></div>
        <p className="banshi-section-lead">面向养老机构，查备案、等级评定、补贴等事项。</p>
        <ol className="banshi-card-list" aria-label="机构事项列表">{orgItems.map(item => <GuideCard key={item.code} item={item} />)}</ol>
      </section>
      <section aria-labelledby="personal-items" className="banshi-section">
        <div className="banshi-section-head"><h2 id="personal-items">个人事项</h2><span>{personalItems.length} 项</span></div>
        <p className="banshi-section-lead">面向老人和家属，查入住预约、照护补贴和津贴等事项。</p>
        <ol className="banshi-card-list" aria-label="个人事项列表">{personalItems.map(item => <GuideCard key={item.code} item={item} />)}</ol>
      </section>
      <section id="guide-method" className="guide-evidence banshi-evidence" aria-label="来源与口径说明">
        <h2>来源与口径</h2>
        <p>{personGuideSnapshot.note}</p>
        <p>数据来源：{personGuideSnapshot.source}；快照时间 {personGuideSnapshot.capturedAt}。</p>
        <p>事项名称、实施主体、事项类型、办件类型、行使层级、是否收费与发布时间来自官方接口。「办理说明」是本站补充，不代替官方受理窗口的一次性告知。</p>
      </section>
      <PortalCollection path="/quanguo/banshi/" name="养老办事指南" description="分开查看机构事项和个人事项，核对实施主体及官方来源。" links={['benefit','official','rules']} />
    </GuidePortal>
  </div>;
}
