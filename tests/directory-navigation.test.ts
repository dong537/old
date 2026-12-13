import assert from 'node:assert/strict';
import test from 'node:test';
import { directoryLinkHref, directoryGetFormHref } from '../lib/directory-navigation';

const current = 'https://directory.test/eldercare/quanguo/zhuti/?province=p&city=c&page=2';

test('同一路径查询和清除条件使用客户端导航，保留 base path 和 hash', () => {
  assert.equal(directoryLinkHref('?province=p&city=c&q=养老#results', current), '/eldercare/quanguo/zhuti/?province=p&city=c&q=%E5%85%BB%E8%80%81#results');
  assert.equal(directoryLinkHref('/eldercare/quanguo/zhuti/', current), '/eldercare/quanguo/zhuti/');
  assert.equal(directoryLinkHref(current, current), '/eldercare/quanguo/zhuti/?province=p&city=c&page=2');
});

test('跨路由、外站、新窗口、下载和纯锚点维持浏览器行为', () => {
  assert.equal(directoryLinkHref('/eldercare/quanguo/zhuti/detail/?id=1', current), null);
  assert.equal(directoryLinkHref('https://other.test/eldercare/quanguo/zhuti/?q=a', current), null);
  assert.equal(directoryLinkHref('mailto:test@example.test', current), null);
  assert.equal(directoryLinkHref('?q=a', current, { target: '_blank' }), null);
  assert.equal(directoryLinkHref('?q=a', current, { download: true }), null);
  assert.equal(directoryLinkHref('#results', current), null);
  assert.equal(directoryLinkHref(current + '#results', current), null);
  assert.equal(directoryLinkHref('?q=a', current, { target: '_SELF' }), '/eldercare/quanguo/zhuti/?q=a');
});

test('普通左键和键盘点击才接管，保留修饰键、辅助键和既有处理器', () => {
  for (const options of [{ button: 1 }, { button: 2 }, { ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { defaultPrevented: true }]) {
    assert.equal(directoryLinkHref('?q=a', current, options), null);
  }
  assert.equal(directoryLinkHref('?q=a', current, { button: 0 }), '/eldercare/quanguo/zhuti/?q=a');
});

test('GET 提交替换旧查询并保留重复字段、空值、中文、文件名和提交按钮', () => {
  const href = directoryGetFormHref('/eldercare/quanguo/zhuti/?old=discard#results', [
    ['province', '广东省'], ['tag', 'a'], ['tag', 'b'], ['q', ''], ['file', { name: 'list.csv' }], ['submit', 'search'],
  ], current);
  const url = new URL(href!, current);
  assert.equal(url.hash, '#results');
  assert.equal(url.searchParams.get('old'), null);
  assert.equal(url.searchParams.get('province'), '广东省');
  assert.deepEqual(url.searchParams.getAll('tag'), ['a', 'b']);
  assert.equal(url.searchParams.get('q'), '');
  assert.equal(url.searchParams.get('file'), 'list.csv');
  assert.equal(url.searchParams.get('submit'), 'search');
});

test('GET 的有效 action/method/target 参与判断，不截获 POST、dialog 或跨路径提交', () => {
  assert.equal(directoryGetFormHref('/eldercare/quanguo/zhuti/', [], current, { method: 'GET', target: '_self' }), '/eldercare/quanguo/zhuti/');
  for (const method of ['post', 'dialog']) assert.equal(directoryGetFormHref('/eldercare/quanguo/zhuti/', [], current, { method }), null);
  assert.equal(directoryGetFormHref('/eldercare/quanguo/zhuti/', [], current, { target: 'results-window' }), null);
  assert.equal(directoryGetFormHref('/elsewhere/', [], current), null);
});
