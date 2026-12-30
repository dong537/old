import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { safeReferenceReturnPath } from '../lib/institution-reference-search';

test('old homepage institution result bookmarks return to the new filtered directory', () => {
  assert.equal(safeReferenceReturnPath('/?province=hebei&city=shijiazhuang&page=3'),'/quanguo/cankao/?province=hebei&city=shijiazhuang&page=3');
});
test('static guide and policy details declare meaningful metadata and related pathways',()=>{
  const guide=readFileSync('app/lanmu/[slug]/page.tsx','utf8');
  const policy=readFileSync('app/zhengce/[id]/page.tsx','utf8');
  assert.match(guide,/PortalRelated/);
  assert.match(policy,/portalPageSchema/);
  assert.match(policy,/portalMetadata|alternates:/);
});



test('fast transitions only handle known same-origin page routes, never files or fragments',async()=>{
 const {portalNavigationHref}=await import('../lib/portal-navigation');
 const old=process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH;
 process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH='/eldercare';
 try{
   const origin='http://127.0.0.1:4327/eldercare/';
   assert.equal(portalNavigationHref(origin+'quanguo/jiage/?province=北京市',origin),'/quanguo/jiage/?province=%E5%8C%97%E4%BA%AC%E5%B8%82');
   assert.equal(portalNavigationHref(origin+'lanmu/kepu/#guide-test',origin),'/lanmu/kepu/#guide-test');
   assert.equal(portalNavigationHref('#home-find',origin),null);
   assert.equal(portalNavigationHref(origin+'data/file.json',origin),null);
   assert.equal(portalNavigationHref('https://example.com/quanguo/jiage/',origin),null);
   assert.equal(portalNavigationHref('javascript:alert(1)',origin),null);
 }finally{
   if(old===undefined)delete process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH; else process.env.NEXT_PUBLIC_ELDERCARE_BASE_PATH=old;
 }
});

test('structured breadcrumb names same three visible pages and never canonicalizes a query',async()=>{
 const {portalPageSchema}=await import('../lib/portal-seo');
 const schema=portalPageSchema({path:'/zhengce/p-1/',title:'示例政策',description:'示例说明',section:{path:'/zhengce/',title:'政策咨询'}});
 const breadcrumb=schema['@graph'][1].itemListElement;
 assert.deepEqual(breadcrumb?.map(item=>item.name),['首页','政策咨询','示例政策']);
 assert.ok(breadcrumb?.every(item=>new URL(item.item).search===''));
});

test('sitemap consent excludes redirect wrappers and ignores refresh strings in script',async()=>{
 const {hasMetaRefreshRedirect}=await import('../lib/static-indexing');
 assert.equal(hasMetaRefreshRedirect('<meta http-equiv="refresh" content="0;url=/next/">'),true);
 assert.equal(hasMetaRefreshRedirect('<script>const sample = "<meta http-equiv=refresh content=0;url=/next/>";</script>'),false);
 assert.equal(hasMetaRefreshRedirect('<meta http-equiv="refresh" content="10">'),false);
});
