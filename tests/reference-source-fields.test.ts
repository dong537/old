import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { ReferenceSourceFields } from '../components/ReferenceSourceFields';
import type { ReferenceDetailRecord } from '../lib/institution-reference-types';

Object.assign(globalThis, { React });

const record: ReferenceDetailRecord = {
  id: 'qi-test-2', sourceRow: 2, name: '甲养老院', region: '甲省甲市',
  address: '甲路1号', beds: 0, creditCode: null, codeStatus: 'missing',
  sourceFields: {
    '统一社会信用代码': null, '地址': '甲路1号', '行政区划代码': 440000,
    '机构名称': '甲养老院', '地区': '甲省甲市', '床位数': 0,
    '省份': '甲省', '城市': '甲市', '区县': '', '经度': 0, '纬度': 23.1,
  },
};

test('source facts render every nonempty original field and retain numeric zero', () => {
  const html = renderToStaticMarkup(React.createElement(ReferenceSourceFields, { records: [record] }));
  const text = html.replace(/<[^>]+>/g, '');
  for (const [label, value] of Object.entries(record.sourceFields)) {
    if (value !== null && value !== '') assert.ok(text.includes(label + value), label);
  }
  assert.doesNotMatch(html, /<dt[^>]*>区县<\/dt>|<dt[^>]*>统一社会信用代码<\/dt>/);
  assert.doesNotMatch(text, /未提供|undefined|null/);
});

test('conflicting source values retain all observations and their original source rows', () => {
  const second = {
    ...record, id: 'qi-test-3', sourceRow: 3, address: '乙路2号', beds: 50,
    sourceFields: { ...record.sourceFields, '地址': '乙路2号', '床位数': 50 },
  };
  const html = renderToStaticMarkup(React.createElement(ReferenceSourceFields, { records: [record, second] }));
  const text = html.replace(/<[^>]+>/g, '');
  for (const value of ['甲路1号', '乙路2号', '50', '来源行 2', '来源行 3']) assert.ok(text.includes(value), value);
  assert.ok(text.includes('床位数0'), 'the zero observation remains visible beside the positive observation');
});

test('source fields never restore a name or redacted text as an address', () => {
  for (const address of ['甲养老院', '甲 养老院', '[已遮蔽]']) {
    const html = renderToStaticMarkup(React.createElement(ReferenceSourceFields, {
      records: [{ ...record, address, sourceFields: { ...record.sourceFields, '地址': address } }],
    }));
    assert.doesNotMatch(html, /<dt[^>]*>地址<\/dt>/);
    assert.doesNotMatch(html, /已遮蔽/);
  }
});
