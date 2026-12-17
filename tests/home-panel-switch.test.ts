import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ChannelPage, { generateStaticParams } from '../app/lanmu/[slug]/page';
import LoginPage from '../app/login/page';
import { homeChannelFromLocation, homeChannels } from '../lib/home-channels';
import { renderHome } from './render-home';

Object.assign(globalThis, { React });
test('首页初始 HTML 只有默认资讯面板，其他栏目有独立链接', () => {
 const html = renderHome();
 assert.match(html,/href="\/lanmu\/baozhang\/?"/);
 assert.match(html,/href="\/lanmu\/feiyong\/?"/);
 assert.ok(html.includes('id="home-advice"'));
 for (const id of ['home-government','home-guide','home-institutions','home-benefits','home-costs']) {
   assert.ok(!html.includes('id="'+id+'"'));
 }
});

test('six static routes each deliver their own content in initial HTML', async () => {
 assert.deepEqual(generateStaticParams().map(x=>x.slug),homeChannels.map(x=>x.slug));
 for (const channel of homeChannels) {
   const html = renderToStaticMarkup(await ChannelPage({params:Promise.resolve({slug:channel.slug})}));
   assert.match(html,new RegExp('id="'+channel.id+'"'));
   for (const other of homeChannels.filter(x=>x!==channel)) assert.ok(!html.includes('id="'+other.id+'"'));
 }
});
test('home panel deep links and older bookmarks select the intended panel', () => {
 assert.equal(homeChannelFromLocation('?channel=feiyong',''),'feiyong');
 assert.equal(homeChannelFromLocation('','#home-guide'),'kepu');
 assert.equal(homeChannelFromLocation('?channel=unlisted',''),'zixun');
});
test('login preview does not ask visitors for credentials', () => {
 const html=renderToStaticMarkup(React.createElement(LoginPage));
 assert.match(html,/账户服务暂未开放/);
 assert.match(html,/以访客身份继续/);
 assert.doesNotMatch(html,/<form|<input/);
});