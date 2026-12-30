#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
checker="$repo/scripts/check-preview-export.sh"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT

export_dir="$work/export"
mkdir -p \
  "$export_dir/quanguo/pingtai/00000000000000000000000000000000" \
  "$export_dir/zhengce/11111111111111111111111111111111" \
  "$export_dir/zixun/wenzhang/_empty" \
  "$export_dir/zixun/wenzhang/guide-for-families" \
  "$export_dir/data/mca-catalog"
printf '<html>home</html>\n' > "$export_dir/index.html"
printf '<html>directory</html>\n' > "$export_dir/quanguo/pingtai/index.html"
printf '<html>institution</html>\n' > "$export_dir/quanguo/pingtai/00000000000000000000000000000000/index.html"
printf '<html>policy directory</html>\n' > "$export_dir/zhengce/index.html"
printf '<html>policy detail</html>\n' > "$export_dir/zhengce/11111111111111111111111111111111/index.html"
printf '<html>article directory</html>\n' > "$export_dir/zixun/wenzhang/index.html"
printf '<html><head><meta name="robots" content="noindex, nofollow"></head><body>Not found</body></html>\n' > "$export_dir/zixun/wenzhang/_empty/index.html"
printf '<html>published article</html>\n' > "$export_dir/zixun/wenzhang/guide-for-families/index.html"
printf '{"snapshotId":"test"}\n' > "$export_dir/data/mca-catalog/manifest.v1.json"
printf '{"records":[]}\n' > "$export_dir/data/mca-catalog/index.v1.json"
printf 'User-agent: *\nAllow: /\nSitemap: https://yanglaoxy.com/eldercare/sitemap.xml\n' > "$export_dir/robots.txt"
printf '# 养老信源\n\n[首页](https://yanglaoxy.com/eldercare/)\n' > "$export_dir/llms.txt"
printf '<?xml version="1.0"?><sitemapindex><sitemap><loc>https://yanglaoxy.com/eldercare/sitemap-1.xml</loc></sitemap></sitemapindex>\n' > "$export_dir/sitemap.xml"
printf '<?xml version="1.0"?><urlset><url><loc>https://yanglaoxy.com/eldercare/</loc></url></urlset>\n' > "$export_dir/sitemap-1.xml"

paths="$(bash "$checker" "$export_dir")"
[[ "$paths" == *$'page\tquanguo/pingtai/index.html'* ]] || {
  echo 'The institution directory was not included in the public smoke paths.' >&2
  exit 1
}
[[ "$paths" == *$'page\tquanguo/pingtai/00000000000000000000000000000000/index.html'* ]] || {
  echo 'The institution detail was not included in the public smoke paths.' >&2
  exit 1
}
[[ "$paths" == *$'page\tzhengce/11111111111111111111111111111111/index.html'* ]] || {
  echo 'The policy detail was not included in the public smoke paths.' >&2
  exit 1
}
[[ "$paths" == *$'page\tzixun/wenzhang/index.html'* ]] || {
  echo 'The article directory was not included in the public smoke paths.' >&2
  exit 1
}
[[ "$paths" == *$'page\tzixun/wenzhang/guide-for-families/index.html'* ]] || {
  echo 'The published article detail was not included in the public smoke paths.' >&2
  exit 1
}
[[ "$paths" == *$'file\tdata/mca-catalog/index.v1.json'* ]] || {
  echo 'The catalog index was not included in the public smoke paths.' >&2
  exit 1
}

printf 'User-agent: *\nAllow: /\n' > "$export_dir/robots.txt"
if bash "$checker" "$export_dir" > /dev/null 2>&1; then
  echo 'A release with robots.txt missing its sitemap declaration passed the preview check.' >&2
  exit 1
fi

printf 'User-agent: *\nAllow: /\nSitemap: https://yanglaoxy.com/eldercare/sitemap.xml\n' > "$export_dir/robots.txt"
rm "$export_dir/zhengce/11111111111111111111111111111111/index.html"
if bash "$checker" "$export_dir" > /dev/null 2>&1; then
  echo 'A release without a policy detail page passed the preview check.' >&2
  exit 1
fi

echo 'Preview export smoke checks passed.'
