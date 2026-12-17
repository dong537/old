import test from 'node:test';
import assert from 'node:assert/strict';
import { safeReferenceReturnPath } from '../lib/institution-reference-search';
import { mcaPublicReturnHref } from '../lib/mca-public-ui';
import { referenceProvinceRecordHref } from '../lib/institution-reference-static';

test('reference returns retain a row anchor on the exact filtered or static page', () => {
  const page = '/quanguo/cankao/?province=p-hebei&city=c-xingtai&page=2';
  const target = '#ref-card-qi-123456789abc-831';
  assert.equal(safeReferenceReturnPath(page + target), page + target);
  const detail = new URL(referenceProvinceRecordHref('p-hebei','c-xingtai','qi-123456789abc-24',2,'qi-123456789abc-831'), 'https://local.test');
  assert.equal(detail.searchParams.get('id'), 'qi-123456789abc-24');
  assert.equal(safeReferenceReturnPath(detail.searchParams.get('from')), '/quanguo/cankao/sheng/p-hebei/page/2/' + target);
  assert.equal(safeReferenceReturnPath('https://example.com' + target), '/quanguo/cankao/');
  assert.equal(safeReferenceReturnPath('/' + target), '/quanguo/cankao/');
  assert.equal(safeReferenceReturnPath(page + '#reference-source-notes'), '/quanguo/cankao/');
});

test('official platform returns retain only their own list-card targets', () => {
  const page = '/quanguo/pingtai/?q=%E5%85%BB%E8%80%81&page=2';
  const target = '#mca-card-a_07';
  assert.equal(mcaPublicReturnHref(page + target), page + target);
  assert.equal(mcaPublicReturnHref('/quanguo/shangmen/' + target), '/quanguo/pingtai/');
  assert.equal(mcaPublicReturnHref('/quanguo/pingtai/?page=0' + target), '/quanguo/pingtai/');
  assert.equal(mcaPublicReturnHref(page + '#mca-card-%2e'), '/quanguo/pingtai/');
});
