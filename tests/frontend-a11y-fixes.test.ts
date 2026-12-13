import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../app/globals.css', import.meta.url), 'utf8');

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

test('orange breadcrumb bands use readable dark text', () => {
  assert.ok(contrastRatio('#332e2a', '#f58a17') >= 4.5);
  assert.match(css, /\.policy-breadcrumb[^\n]*color: #332e2a/);
  assert.match(css, /\.detail-breadcrumb-band[^\n]*color: #332e2a/);
  assert.match(css, /\.compare-breadcrumb[^\n]*color: #332e2a/);
});

test('focus indicators are opaque and reduced motion disables directory underline transitions', () => {
  assert.match(css, /\.back-to-top:focus-visible \.back-to-top__surface\s*\{\s*outline: 3px solid #8f101b;/);
  assert.match(css, /\.detail-contact-link:focus-visible, \.detail-hero-actions button:focus-visible\s*\{\s*outline: 3px solid #8f101b;/);
  assert.match(css, /\.compare-clear:focus-visible, \.compare-remove:focus-visible, \.compare-table-wrap:focus-visible\s*\{\s*outline: 3px solid #8f101b;/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.policy-category-nav a::after, \.detail-section-nav a::after \{ transition: none; \}/);
});
