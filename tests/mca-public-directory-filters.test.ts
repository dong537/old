import assert from 'node:assert/strict';
import test from 'node:test';
import type { McaPublicIndexRecord } from '../lib/mca-public-types';
import { defaultCityForProvince } from '../lib/mca-preview-ui';
import { filterPublicDirectory, publicDirectoryHref, publicDirectoryReturnHref, removeDirectoryFilter } from '../components/mca-public-directory-filters';

const make=(id:string,region='广东省/深圳市',min:number|null=2000,max:number|null=5000,label='机构服务,日托服务',conflictFields:McaPublicIndexRecord['conflictFields']=[])=>
  ({mcaId:id,name:'测试机构 '+id,address:null,regionPath:region,facilityTypeLabel:'养老机构',
    listedMonthlyFeeMin:min,listedMonthlyFeeMax:max,conflictFields,
    serviceCategoryLabel:{state:'observed' as const,value:label,observationCount:1}});
test('budget uses the written upper bound and excludes zero, partial and conflicting fees',()=>{
 const rows=[make('match'),make('too-high',undefined,2000,5001),make('missing',undefined,2000,null),make('zero',undefined,0,0),make('conflict',undefined,2000,4500,undefined,['listedMonthlyFeeMax'])];
 assert.deepEqual(filterPublicDirectory(rows,new URLSearchParams('budget=5000')).items.map(r=>r.mcaId),['match']);
 assert.deepEqual(filterPublicDirectory(rows,new URLSearchParams('budget=unknown')).items.map(r=>r.mcaId),['missing','zero','conflict']);
});
test('an empty service result never falls back to another province; service tokens are exact',()=>{
 const rows=[make('a','广东省/深圳市',1000,2000,'机构服务,日托服务说明'),make('b','北京市/北京市',1000,2000)];
 const q=new URLSearchParams({province:'广东省',city:'深圳市',service:'day'});
 const answer=filterPublicDirectory(rows,q);
 assert.equal(answer.total,0);
 assert.equal(answer.selected.city,'深圳市');
 assert.equal(filterPublicDirectory(rows,new URLSearchParams({service:'day'})).total,1);
});
test('advanced filtering paginates matches and round-trips filters into details or comparisons',()=>{
 const rows=Array.from({length:25},(_,i)=>make(String(i)));
 const params=new URLSearchParams({province:'广东省',city:'深圳市',budget:'5000',service:'day',page:'3'});
 const answer=filterPublicDirectory(rows,params);
 assert.equal(answer.items.length,5); assert.equal(answer.page,3);
 const href=publicDirectoryHref(params,3);
 assert.equal(publicDirectoryReturnHref(href),href);
 assert.equal(publicDirectoryReturnHref('/quanguo/pingtai/?budget=5000&budget=3000'),'/quanguo/pingtai/');
 assert.equal(publicDirectoryReturnHref('/quanguo/jiage/?service=day'),'/quanguo/pingtai/');
 assert.equal(publicDirectoryReturnHref('https://example.test/quanguo/pingtai/?budget=5000'),'/quanguo/pingtai/');
});

test('removing a filter keeps unrelated criteria, resets page and avoids a result hash', () => {
  const selected=new URLSearchParams({province:'广东省',city:'广州市',q:'养老',budget:'5000',service:'day',page:'2'});
  const budget=new URL(removeDirectoryFilter(selected,'budget'),'https://example.test');
  assert.equal(budget.hash,'');
  assert.equal(budget.searchParams.get('city'),'广州市');
  assert.equal(budget.searchParams.get('service'),'day');
  assert.equal(budget.searchParams.has('budget'),false);
  assert.equal(budget.searchParams.has('page'),false);
  const province=new URL(removeDirectoryFilter(selected,'province'),'https://example.test');
  assert.equal(province.searchParams.has('city'),false);
  assert.equal(province.searchParams.get('q'),'养老');
  assert.equal(province.searchParams.get('budget'),'5000');
  assert.equal(selected.get('page'),'2');
});
test('new low and high reference monthly caps filter inclusively and survive the return link', () => {
  const rows=[make('low',undefined,600,1000),make('medium',undefined,800,2000),make('high',undefined,12000,30000),make('above',undefined,12000,30001)];
  for (const [budget, expected] of [['1000',['low']],['2000',['low','medium']],['30000',['low','medium','high']]] as const) {
    const params=new URLSearchParams({budget});
    assert.deepEqual(filterPublicDirectory(rows,params).items.map(row=>row.mcaId),expected);
    assert.equal(publicDirectoryReturnHref(publicDirectoryHref(params,1)),'/quanguo/pingtai/?budget='+budget);
  }
});

test('advanced conditions keep complete scope options and normalize malformed query and page values', () => {
  const rows = [make('a'), make('b', '北京市/北京市', 1000, 2000, '上门服务'),
    make('c', '广东省/广州市', 1000, 2000, '日托服务')];
  const result = filterPublicDirectory(rows, new URLSearchParams('province=广东省&budget=2000&service=day&q=测试&q=机构&page=99'));
  assert.deepEqual(result.items.map(row => row.mcaId), ['c']);
  assert.equal(result.total, 1);
  assert.equal(result.page, 1);
  assert.equal(result.selected.q, '');
  assert.deepEqual(result.provinces, ['北京市', '广东省']);
  assert.deepEqual(result.cities, ['广州市', '深圳市']);
  assert.deepEqual(result.types, ['养老机构']);
  assert.deepEqual(result.issues, ['q 条件重复，已忽略。', '页码超出范围，已显示第 1 页。']);
  const invalidService = filterPublicDirectory(rows,
    new URLSearchParams('province=广东省&budget=2000&service=invalid&q=测试&q=机构&page=99'));
  assert.deepEqual(invalidService.items.map(row => row.mcaId), ['c']);
  assert.deepEqual(invalidService.issues, [
    'q 条件重复，已忽略。', '服务条件无效或重复，已忽略。', '页码超出范围，已显示第 1 页。',
  ]);
});

test('province selection defaults to its first city and lists ten records per page', () => {
  const rows = [
    ...Array.from({ length: 12 }, (_, index) => make('guangzhou-' + index, '广东省/广州市')),
    ...Array.from({ length: 12 }, (_, index) => make('shenzhen-' + index, '广东省/深圳市')),
  ];
  const defaultCity = defaultCityForProvince(rows, '广东省');
  assert.equal(defaultCity, '广州市');

  const firstPage = filterPublicDirectory(rows, new URLSearchParams({ province: '广东省', city: defaultCity }));
  assert.equal(firstPage.total, 12);
  assert.equal(firstPage.items.length, 10);
  assert.ok(firstPage.items.every(row => row.regionPath === '广东省/广州市'));

  const secondPage = filterPublicDirectory(rows,
    new URLSearchParams({ province: '广东省', city: defaultCity, page: '2' }));
  assert.equal(secondPage.items.length, 2);
  assert.equal(secondPage.page, 2);
});
