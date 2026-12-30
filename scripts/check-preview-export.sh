#!/usr/bin/env bash
set -euo pipefail

export_dir="${1:?Usage: check-preview-export.sh <export-dir>}"

require_file() {
  local relative="$1"
  if [[ ! -s "$export_dir/$relative" ]]; then
    echo "Preview export is missing a required file: $relative" >&2
    return 1
  fi
}

require_file index.html
require_file quanguo/pingtai/index.html
require_file zhengce/index.html
require_file zixun/wenzhang/index.html
require_file data/mca-catalog/manifest.v1.json
require_file data/mca-catalog/index.v1.json
require_file robots.txt
require_file llms.txt
require_file sitemap.xml
require_file sitemap-1.xml

if ! grep -Eiq '^User-agent:[[:space:]]*\*' "$export_dir/robots.txt"; then
  echo 'Preview export robots.txt is missing the public crawler policy.' >&2
  exit 1
fi
if ! grep -Fq 'Sitemap: https://yanglaoxy.com/eldercare/sitemap.xml' "$export_dir/robots.txt"; then
  echo 'Preview export robots.txt does not point to the production sitemap.' >&2
  exit 1
fi
if ! grep -Eiq '<sitemapindex[[:space:]>]' "$export_dir/sitemap.xml" || \
  ! grep -Fq 'https://yanglaoxy.com/eldercare/sitemap-1.xml' "$export_dir/sitemap.xml"; then
  echo 'Preview export sitemap index is missing its first production sitemap shard.' >&2
  exit 1
fi
if ! grep -Fq 'https://yanglaoxy.com/eldercare/' "$export_dir/llms.txt"; then
  echo 'Preview export llms.txt is missing the canonical production homepage.' >&2
  exit 1
fi

institution_detail="$(find "$export_dir/quanguo/pingtai" -mindepth 2 -maxdepth 2 -type f -name index.html -print -quit)"
policy_detail="$(find "$export_dir/zhengce" -mindepth 2 -maxdepth 2 -type f -name index.html -print -quit)"
article_details="$(find "$export_dir/zixun/wenzhang" -mindepth 2 -maxdepth 2 -type f -name index.html -print | sort)"

if [[ -z "$institution_detail" || ! -s "$institution_detail" ]]; then
  echo 'Preview export is missing an institution detail page.' >&2
  exit 1
fi
if [[ -z "$policy_detail" || ! -s "$policy_detail" ]]; then
  echo 'Preview export is missing a policy detail page.' >&2
  exit 1
fi

for page in \
  quanguo/pingtai/index.html \
  "${institution_detail#"$export_dir/"}" \
  zhengce/index.html \
  "${policy_detail#"$export_dir/"}" \
  zixun/wenzhang/index.html; do
  printf 'page\t%s\n' "$page"
done

while IFS= read -r article_detail; do
  [[ -n "$article_detail" ]] || continue
  if [[ "${article_detail#"$export_dir/zixun/wenzhang/"}" == _empty/index.html ]]; then
    if ! grep -Eiq '<meta[^>]+name="robots"[^>]+content="[^"]*noindex' "$article_detail"; then
      echo 'The empty article export route must be marked noindex.' >&2
      exit 1
    fi
    continue
  fi
  printf 'page\t%s\n' "${article_detail#"$export_dir/"}"
done <<< "$article_details"

for asset in data/mca-catalog/manifest.v1.json data/mca-catalog/index.v1.json; do
  printf 'file\t%s\n' "$asset"
done
