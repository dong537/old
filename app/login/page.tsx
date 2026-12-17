import Link from 'next/link';
import { AccountNavigationFeedback } from '@/components/AccountNavigationFeedback';
import { sitePath } from '@/lib/site-path';

export const metadata = { title:'用户登录', description:'养老信源账户入口与访客浏览。', robots:{index:false,follow:true} };

const guestLinks = [
  {href:'/quanguo/cankao/', title:'找养老机构', description:'按城市查找，查看机构资料和公开来源'},
  {href:'/quanguo/duibi/', title:'对比养老机构', description:'把候选机构的服务与费用放在一起看'},
  {href:'/quanguo/banshi/#org-items', title:'机构办事', description:'查登记、备案及日常办事入口'},
];

export default function LoginPage() {
  return <div className="account-entry-page">
    <Link className="account-return" href="/"><span aria-hidden="true">←</span> 返回首页<AccountNavigationFeedback /></Link>
    <div className="account-entry-grid">
      <section className="account-story" aria-labelledby="account-brand-title">
        <div className="account-story-mark"><img src={sitePath('/images/source-seal.svg')} width={44} height={44} alt="" /><span>养老信源</span></div>
        <h2 id="account-brand-title">养老这件事，<br/>先把资料查清楚。</h2>
        <p>帮家人对比服务，也方便机构核对政策和办理事项。公开资料无需登录。</p>
        <svg className="account-story-art" aria-hidden="true" viewBox="0 0 320 150" fill="none">
          <path d="M17 126h286M56 126V80l48-36 48 36v46m-79 0V86l31-23 31 23v40m-40 0v-24h18v24m56-2V68l50-38 50 38v56m-103-3h109m-83-2V82h18v37m20-37h16v17h-16z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
          <path d="M37 124V95m0 9c-20-8-16-29-4-35 15 2 19 24 4 35Zm246 19v-23m0 7c-16-6-13-24-3-29 12 1 16 20 3 29ZM14 126h290" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
          <circle cx="102" cy="26" r="11" stroke="currentColor" strokeWidth="2" />
        </svg>
      </section>
      <section className="account-login" aria-labelledby="account-title">
        <div className="account-login-heading"><span>账户入口</span><h1 id="account-title">用户登录</h1></div>
        <div className="account-state"><span aria-hidden="true">i</span><div><strong>账户服务暂未开放</strong><p>当前不能登录或注册。本页不会要求输入手机号或密码。</p></div></div>
        <h2>以访客身份继续</h2>
        <nav aria-label="访客常用入口">{guestLinks.map(item=><Link key={item.href} href={item.href}>
          <span><strong>{item.title}</strong><small>{item.description}</small></span><span aria-hidden="true">→</span><AccountNavigationFeedback />
        </Link>)}</nav>
      </section>
    </div>
  </div>;
}
