import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
const read=(path:string)=>readFileSync(path,'utf8');
test('price list exposes collapsed province samples and a compact selectable grid',()=>{
  assert.match(read('app/quanguo/jiage/page.tsx'),/<details className="browse-disclosure price-samples"/);
  assert.doesNotMatch(read('app/quanguo/jiage/page.tsx'),/资料导出日期：/);
  assert.match(read('components/PriceReferenceView.tsx'),/compact-price-grid/);
});
test('the nationwide service menu is separate from the Guangzhou history and defaults to Beijing',()=>{
  assert.match(read('components/SiteHeader.tsx'),/href: '\/quanguo\/shangmen\/\?view=records', name: '全国服务记录'/);
  assert.match(read('components/NationalHomeServiceDirectory.tsx'),/!params\.has\('province'\).*北京市/);
  assert.match(read('app/quanguo/fuwu/page.tsx'),/redirect/);
});

test('national public records default to Beijing and honor explicit regions and all-region returns', async ()=>{
  const React=await import('react');
  const {renderToStaticMarkup}=await import('react-dom/server');
  const {NationalHomeServiceContent}=await import('../components/NationalHomeServiceDirectory');
  const {homeServiceListHref}=await import('../lib/national-home-services');
  const {mcaPublicReturnHref}=await import('../lib/mca-public-ui');
  Object.assign(globalThis,{React});
  const base={id:'record',city:'',area:'',address:null,categories:['居家服务'],projects:[],evidence:['服务类别'] as const,updatedAtLocal:'2026-11-20',collectorStatus:'ok' as const};
  const records=[{...base,id:'beijing',region:'北京',province:'北京市',name:'北京样本甲',evidence:[...base.evidence]},{...base,id:'shanghai',region:'上海',province:'上海市',name:'上海样本乙',evidence:[...base.evidence]}];
  const catalog={snapshotId:'fixture',exportDate:'2026-11-30',provinces:['北京市','上海市'],records};
  const render=(query:string)=>renderToStaticMarkup(React.createElement(NationalHomeServiceContent,{catalog,query,recordsView:true}));
  assert.ok(render('').includes('北京样本甲'));
  assert.ok(!render('').includes('上海样本乙'));
  assert.ok(render('province=上海市').includes('上海样本乙'));
  assert.ok(!render('province=上海市').includes('北京样本甲'));
  assert.ok(render('province=').includes('上海样本乙'));
  assert.equal(mcaPublicReturnHref(homeServiceListHref({province:'',city:'',item:'',q:''},1,true)),'/quanguo/shangmen/?province=&view=records');
});
