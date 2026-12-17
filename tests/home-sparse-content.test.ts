import assert from 'node:assert/strict';
import test from 'node:test';
import * as React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { HomeChannelPanel } from '../components/HomeChannelPanel';

Object.assign(globalThis,{React});

test('four sparse sections provide concrete tools and reading, not placeholder cards', () => {
  for (const [channel, text] of [
    ['kepu','入住前要把哪些事项问清？'],
    ['jigou','查到机构之后'],
    ['baozhang','办理前，先确认三件事'],
    ['feiyong','自己算一笔'],
  ] as const) {
    const html=renderToStaticMarkup(React.createElement(HomeChannelPanel,{channel,homePreview:true}));
    assert.ok(html.includes(text),channel);
  }
});

test('cost estimate keeps recurring and one-off expenses separate and computes cents exactly', async () => {
  const {estimateCareBudget}=await import('../lib/care-budget');
  assert.deepEqual(estimateCareBudget('4200.10','600.29','1000'),{monthly:480039,firstMonth:580039});
  assert.deepEqual(estimateCareBudget('0','',''),{monthly:0,firstMonth:0});
  assert.equal(estimateCareBudget('','50'),null);
  assert.equal(estimateCareBudget('4500','-20'),null);
  assert.equal(estimateCareBudget('4e3'),null);
});
