import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { SITE_ICP_NUMBER, SITE_ICP_URL } from '../lib/site-brand';

test('the shared footer ends with the verified ICP filing link', async () => {
  const layout = await readFile('app/layout.tsx', 'utf8');

  assert.equal(SITE_ICP_NUMBER, '鲁ICP备2026077836号-1');
  assert.equal(SITE_ICP_URL, 'https://beian.miit.gov.cn/');
  assert.match(layout, /<div className="site-footer-record site-shell">\s*<a href=\{SITE_ICP_URL\}[^>]*>\{SITE_ICP_NUMBER\}<\/a>\s*<\/div>\s*<\/footer>/);
});

test('footer links to a factual About page and the existing correction status page', async () => {
  const layout = await readFile('app/layout.tsx', 'utf8');
  const aboutPage = await readFile('app/about/page.tsx', 'utf8');

  assert.match(layout, /href=\{'\/about\/'\}>关于本站/);
  assert.match(layout, /href=\{'\/corrections\/'\}>资料纠错/);
  assert.match(aboutPage, /portalMetadata\(\{[\s\S]*path: '\/about\/'/);
  assert.match(aboutPage, /没有公开的联系邮箱或联系电话/);
  assert.match(aboutPage, /在线资料纠错服务也尚未开通/);
  assert.match(aboutPage, /href="\/corrections\/"/);
});

test('deployment smoke checks the public root robots and sitemap routes', async () => {
  const nginxConfig = await readFile('deploy/nginx-yanglaoxy.conf', 'utf8');
  const nginxSnippet = await readFile('deploy/snippets/eldercare-public.conf', 'utf8');
  const workflow = await readFile('.github/workflows/deploy-preview.yml', 'utf8');

  assert.match(nginxConfig, /include snippets\/eldercare-public\.conf/);
  assert.match(nginxSnippet, /location = \/robots\.txt/);
  assert.match(nginxSnippet, /location = \/sitemap\.xml/);
  assert.match(workflow, /Check public root robots and sitemap/);
  assert.match(workflow, /\$PUBLIC_ORIGIN\/robots\.txt/);
  assert.match(workflow, /\$PUBLIC_ORIGIN\/sitemap\.xml/);
});
