#!/usr/bin/env bash
set -euo pipefail

# 只删除 releases 下既不是当前版本、也不是回滚目标的目录。
# 回滚指针缺失或指向外部时一律不动：宁可留着占盘，也不能删掉还能回退的那一份。
root=/var/www/eldercare
if [[ -v ELDERCARE_DEPLOY_ROOT ]]; then root="$ELDERCARE_DEPLOY_ROOT"; fi

dry_run=false
if [[ $# -gt 0 ]]; then
  case "$1" in
    --dry-run) dry_run=true ;;
    *) echo 'Usage: prune-eldercare-releases.sh [--dry-run]' >&2; exit 2 ;;
  esac
fi

if [[ "$root" != /* || "$root" == / || ! -d "$root/releases" ]]; then
  echo 'The eldercare release root is missing or unsafe.' >&2
  exit 2
fi
releases="$root/releases"

# 与 release-eldercare.sh 共用一把锁，避免删到正在 prepare 的新版本目录。
exec 9> "$root/.release.lock"
flock -x 9

current_link="$root/current"
if [[ ! -L "$current_link" ]]; then
  echo 'The current release must be a symlink; refusing to prune.' >&2
  exit 2
fi
current="$(readlink -f -- "$current_link")"
case "$current" in
  "$releases"/*) ;;
  *) echo 'The current release points outside the eldercare releases directory.' >&2; exit 2 ;;
esac
if [[ ! -d "$current" ]]; then
  echo 'The current release directory is missing; refusing to prune.' >&2
  exit 2
fi

pointer="$current/.previous-target"
if [[ ! -s "$pointer" ]]; then
  echo '::warning::No rollback target is recorded, so every release is left in place.'
  exit 0
fi
pointer_target="$(cat -- "$pointer")"
previous="$(readlink -f -- "$pointer_target")"
case "$previous" in
  "$releases"/*) ;;
  *) echo 'The rollback target points outside the eldercare releases directory.' >&2; exit 2 ;;
esac

uid_now="$(id -u)"
kept=0
removed=0
skipped=0
freed=0
for entry in "$releases"/*; do
  if [[ ! -d "$entry" || -L "$entry" ]]; then continue; fi
  resolved="$(readlink -f -- "$entry")"
  if [[ "$resolved" == "$current" || "$resolved" == "$previous" ]]; then
    kept=$((kept + 1))
    continue
  fi
  owner="$(stat -c %u -- "$entry")"
  if [[ "$owner" != "$uid_now" ]]; then
    echo "::warning::Skipping $(basename -- "$entry"): owned by uid $owner, not by the deploy user."
    skipped=$((skipped + 1))
    continue
  fi
  bytes="$(du -sB1 -- "$entry" | awk '{print $1}')"
  if [[ "$dry_run" == true ]]; then
    echo "Would remove $(basename -- "$entry") ($bytes bytes)."
  else
    rm -rf --one-file-system -- "$entry"
    echo "Removed $(basename -- "$entry") ($bytes bytes)."
  fi
  removed=$((removed + 1))
  freed=$((freed + bytes))
done

if [[ "$removed" -eq 0 ]]; then
  echo "Nothing to prune: $kept release(s) reachable, $skipped left in place."
else
  printf 'Pruned %s release(s), freed %s bytes; kept %s reachable, %s skipped.\n' \
    "$removed" "$freed" "$kept" "$skipped"
fi
