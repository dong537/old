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
require_file data/mca-catalog/manifest.v1.json
require_file data/mca-catalog/index.v1.json

institution_detail="$(find "$export_dir/quanguo/pingtai" -mindepth 2 -maxdepth 2 -type f -name index.html -print -quit)"
policy_detail="$(find "$export_dir/zhengce" -mindepth 2 -maxdepth 2 -type f -name index.html -print -quit)"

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
  "${policy_detail#"$export_dir/"}"; do
  printf 'page\t%s\n' "$page"
done

for asset in data/mca-catalog/manifest.v1.json data/mca-catalog/index.v1.json; do
  printf 'file\t%s\n' "$asset"
done
