import { sitePath } from '@/lib/site-path';

export function HomeSearchTabs() {
  return <div className="home-search-module">
      <form action={sitePath('/quanguo/pingtai/')} method="get" role="search" aria-label="检索养老机构" className="home-hero-search">
        <label htmlFor="home-keyword" className="sr-only">机构名称、地区或服务项目</label>
        <input id="home-keyword" name="q" type="search" maxLength={80} placeholder="输入机构名称、地区或地址" />
        <button type="submit">搜索</button>
      </form>
  </div>;
}
