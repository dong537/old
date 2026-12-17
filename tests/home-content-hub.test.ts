import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { renderHome } from './render-home';
import { cityMenuItems, filterCityMenu } from '../lib/city-menu';
import { getReferenceProvinceManifest } from '../lib/institution-reference-static';

Object.assign(globalThis, { React });

test('栏目目录按顺序提供六个内页链接，首页仅展示默认栏', () => {
 const html=renderHome();
 const nav=html.match(/<nav[^>]*aria-label="首页内容导航"[^>]*>[\s\S]*?<\/nav>/)?.[0]??'';
 let previous=-1;
 for (const slug of ['zixun','zhengce','kepu','jigou','baozhang','feiyong']) {
   const index=nav.indexOf('href="/lanmu/'+slug);
   assert.ok(index>previous,slug);
   previous=index;
 }
 assert.ok(html.indexOf('id="home-advice"')>html.indexOf('id="home-find"'));
 assert.match(html,/href="\/quanguo\/pingtai\/?"/);
});

test('地区选择器的城市来源可匹配原有真实目录记录', () => {

 const manifest=getReferenceProvinceManifest();
 const cities=cityMenuItems(manifest.provinces);
 assert.ok(cities.length>250);
 assert.ok(!cities.some(x=>x.name==='地市未标'));
 for(const [name,first] of [['深圳市','S'],['重庆市','C'],['厦门市','X'],['长春市','C']]) {
   const city=cities.find(x=>x.name===name);
   assert.equal(city?.initial,first);
   assert.ok(manifest.provinces.some(p=>p.slug===city.provinceSlug && p.cities.some(c=>c.slug===city.citySlug)));
   assert.ok(filterCityMenu(cities,name.slice(0,2)).find(x=>x.name===name));
 }
 assert.equal(filterCityMenu(cities,'不存在的城市').length,0);
});
