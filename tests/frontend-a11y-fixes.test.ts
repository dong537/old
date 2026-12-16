import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../app/globals.css', import.meta.url), 'utf8');
const publicCss = readFileSync(new URL('../app/public-pages.css', import.meta.url), 'utf8');
const contentCss = readFileSync(new URL('../app/content-pages.css', import.meta.url), 'utf8');
const detailCss = readFileSync(new URL('../app/institution-detail.css', import.meta.url), 'utf8');

function colorToken(name: string): string {
  const value = publicCss.match(new RegExp(`--site-color-${name}:\\s*(#[0-9a-f]{6})`, 'i'))?.[1];
  assert.ok(value, `Missing public color token ${name}`);
  return value;
}

function luminance(hex: string): number {
  const channels = hex.match(/[0-9a-f]{2}/gi)!.map((value) => Number.parseInt(value, 16) / 255);
  const linear = channels.map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrastRatio(foreground: string, background: string): number {
  const first = luminance(foreground);
  const second = luminance(background);
  return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
}

test('public breadcrumbs use readable text on the shared canvas', () => {
  for (const foreground of ['muted', 'body', 'brand-hover']) {
    assert.ok(contrastRatio(colorToken(foreground), colorToken('canvas')) >= 4.5);
  }
  assert.match(contentCss, /\.policy-breadcrumb,[\s\S]*?\.compare-breadcrumb,[\s\S]*?color: var\(--site-color-muted\)/);
  assert.match(detailCss, /\.detail-breadcrumb-band \{ background: var\(--site-color-canvas\); color: var\(--site-color-muted\)/);
});

test('focus indicators are opaque and reduced motion disables directory underline transitions', () => {
  assert.match(css, /\.back-to-top:focus-visible \.back-to-top__surface\s*\{\s*outline: 3px solid #8f101b;/);
  assert.ok(contrastRatio(colorToken('brand-hover'), colorToken('surface')) >= 4.5);
  assert.match(publicCss, /\.site-nav-item:focus-visible,[\s\S]*?outline: 3px solid var\(--site-color-brand-hover\)/);
  assert.match(detailCss, /\.institution-detail-page :is\(a, button, summary\):focus-visible \{ outline: 3px solid var\(--site-color-brand\)/);
  assert.match(contentCss, /\.compare-clear:focus-visible,\s*\.compare-remove:focus-visible,\s*\.compare-table-wrap:focus-visible\s*\{\s*outline: 3px solid var\(--site-color-brand-hover\)/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.policy-category-nav a::after, \.detail-section-nav a::after \{ transition: none; \}/);
});

test('directory pagination stays horizontal and source trace keeps its visual hierarchy', () => {
  assert.match(publicCss, /\.directory-pager \{ display: flex; flex-wrap: wrap; align-items: center; justify-content: center;/);
  assert.match(publicCss, /\.directory-pager > div,[\s\S]*?\.directory-pager > p \{ flex-basis: 100%; \}/);
  assert.match(publicCss, /\.technical-trace \{ border-top: 1px solid var\(--site-color-hairline\); padding:/);
  assert.match(publicCss, /\.technical-trace p \{ margin: 0; \}/);
  assert.match(detailCss, /--detail-content-width: 810px;/);
});
