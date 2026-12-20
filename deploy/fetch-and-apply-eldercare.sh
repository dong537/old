#!/usr/bin/env bash
set -euo pipefail

# 服务器端部署：从 GitHub Artifact 并行拉取本次构建产物，只把与当前版本不同的
# 文件写进候选版本。
#
# 背景：跨境链路上 GitHub runner 的上行只有 12 KB/s，1 GB 增量要跑十几小时；而
# 这台服务器多路 Range 取回可达数百 KB/s。所以传输方向从“runner 推”改成
# “服务器拉”，带宽瓶颈就从限制最严的一段挪到了能叠加的一段。
#
# Artifact 的签名直链只有十几分钟有效期，下载和重试都可能越过它，因此这里用
# 部署令牌现取现用；令牌只从标准输入读，不落到命令行或磁盘。

usage() {
  cat >&2 <<'EOF'
Usage: fetch-and-apply-eldercare.sh RUN_KEY COMMIT_SHA ARTIFACT_API_URL WORK_DIR < token
EOF
  exit 2
}

if [[ $# -ne 4 ]]; then usage; fi
run_key="$1"
commit_sha="$2"
api_url="$3"
work_dir="$4"

if [[ ! "$run_key" =~ ^[0-9]+-[0-9]+$ ]]; then
  echo 'Expected RUN_ID-ATTEMPT as the run key.' >&2
  exit 2
fi
if [[ ! "$commit_sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'Expected a 40-character commit SHA.' >&2
  exit 2
fi
safe_url() {
  [[ "$1" =~ ^https:// ]] || [[ "$1" =~ ^http://(127\.0\.0\.1|localhost)(:|/) ]]
}

if ! safe_url "$api_url"; then
  echo 'Expected the artifact API URL.' >&2
  exit 2
fi

fetch_jobs="${ELDERCARE_FETCH_JOBS:-32}"
if [[ ! "$fetch_jobs" =~ ^[0-9]+$ ]] || (( fetch_jobs < 1 || fetch_jobs > 64 )); then
  echo 'ELDERCARE_FETCH_JOBS must be an integer between 1 and 64.' >&2
  exit 2
fi

artifact_token=''
if ! IFS= read -r artifact_token || [[ -z "$artifact_token" ]]; then
  echo 'The deployment token must be supplied on standard input.' >&2
  exit 2
fi

root=/var/www/eldercare
if [[ -v ELDERCARE_DEPLOY_ROOT ]]; then root="$ELDERCARE_DEPLOY_ROOT"; fi
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p -- "$work_dir"
work_dir="$(readlink -f -- "$work_dir")"
zip_path="$work_dir/eldercare-artifact.zip"
parts_dir="$work_dir/parts"
bundle="$work_dir/bundle"
delta="$work_dir/delta"
rm -rf -- "$parts_dir" "$bundle" "$delta" "$zip_path"
mkdir -p -- "$parts_dir" "$bundle" "$delta"

url=''
refresh_url() {
  local next
  next="$(curl -fsS -o /dev/null -w '%{redirect_url}' \
    -H "Authorization: Bearer $artifact_token" \
    -H 'Accept: application/vnd.github+json' \
    --max-time 30 "$api_url" 2>/dev/null || true)"
  if safe_url "$next"; then
    url="$next"
    return 0
  fi
  return 1
}

if ! refresh_url; then
  echo 'Could not resolve a signed artifact URL with the deployment token.' >&2
  exit 1
fi

probe_bytes() {
  local value
  value="$(curl -fsSIL --max-time 30 "$url" 2>/dev/null |
    awk 'tolower($1) == "content-length:" { printf "%s", $2 }' | tr -d '\r' || true)"
  if [[ "$value" =~ ^[0-9]+$ ]] && (( value > 0 )); then
    printf '%s' "$value"
    return 0
  fi
  # 有的对象存储不允许 HEAD，退回用一次小范围请求读总长度。
  curl -fsS --max-time 60 -r 0-1048575 -D - -o /dev/null "$url" 2>/dev/null |
    awk 'tolower($1) == "content-range:" { split($3, parts, "/"); printf "%s", parts[2] }' || true
}

artifact_bytes="$(probe_bytes)"
if [[ ! "$artifact_bytes" =~ ^[0-9]+$ ]] || (( artifact_bytes < 1024 )); then
  echo 'Could not determine the artifact size from the download endpoint.' >&2
  exit 1
fi

# 磁盘闸门：分片 + 拼接后的包 + 解出的归档 + 候选版本里真正变化的文件。
free_bytes="$(df -PB1 "$work_dir" | tail -1 | awk '{print $4}')"
required_bytes=$(( artifact_bytes * 3 + 3221225472 ))
if [[ ! "$free_bytes" =~ ^[0-9]+$ ]] || (( free_bytes < required_bytes )); then
  echo "Not enough free space under $work_dir: ${free_bytes} < ${required_bytes}." >&2
  exit 1
fi

align=1048576
chunk_bytes=$(( (artifact_bytes + fetch_jobs - 1) / fetch_jobs ))
chunk_bytes=$(( (chunk_bytes + align - 1) / align * align ))
range_count=$(( (artifact_bytes + chunk_bytes - 1) / chunk_bytes ))
echo "Fetching $artifact_bytes bytes as $range_count range(s) with up to $fetch_jobs parallel request(s)."

# 每个分片写自己的文件，避免多个 dd 抢同一文件的 inode 锁。
fetch_range() {
  local index="$1" start="$2" end="$3"
  local part attempt=1 want got
  part="$(printf '%s/part-%05d' "$parts_dir" "$index")"
  want=$(( end - start + 1 ))
  while (( attempt <= 4 )); do
    refresh_url || true
    # 连续 45 秒低于 2 KB/s 视为挂死，放弃后由下一轮重试接手。
    if curl -fsS -L --connect-timeout 20 --max-time 900 \
        --speed-limit 2048 --speed-time 45 --retry 0 \
        -r "${start}-${end}" -o "$part" "$url"; then
      got="$(stat -c %s "$part" 2>/dev/null || echo 0)"
      if [[ "$got" == "$want" ]]; then
        return 0
      fi
      echo "Range $index attempt $attempt read $got of $want bytes." >&2
    fi
    echo "Range $index attempt $attempt failed; retrying." >&2
    attempt=$(( attempt + 1 ))
    sleep 2
  done
  return 1
}

fetch_all() {
  local index=0 failed=0 batch_pids pid start end batch_end
  while (( index < range_count )); do
    batch_pids=()
    batch_end=$(( index + fetch_jobs ))
    while (( index < batch_end && index < range_count )); do
      start=$(( index * chunk_bytes ))
      end=$(( start + chunk_bytes - 1 ))
      if (( end >= artifact_bytes )); then end=$(( artifact_bytes - 1 )); fi
      fetch_range "$index" "$start" "$end" &
      batch_pids+=("$!")
      index=$(( index + 1 ))
    done
    for pid in "${batch_pids[@]}"; do
      if ! wait "$pid"; then failed=1; fi
    done
    if (( failed != 0 )); then return 1; fi
  done
  return 0
}

if ! fetch_all; then
  echo 'One or more ranges could not be downloaded.' >&2
  exit 1
fi

: > "$zip_path"
for (( index = 0; index < range_count; index += 1 )); do
  cat -- "$(printf '%s/part-%05d' "$parts_dir" "$index")" >> "$zip_path"
done
rm -rf -- "$parts_dir"

if command -v unzip > /dev/null; then
  unzip -q -o -- "$zip_path" -d "$bundle"
else
  python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$zip_path" "$bundle"
fi

archive="$bundle/eldercare.tar.zst"
manifest="$bundle/eldercare.manifest.sha256"
if [[ ! -s "$archive" || ! -s "$manifest" || ! -s "$bundle/eldercare.tar.zst.sha256" ]]; then
  echo 'The artifact is missing the archive, manifest or archive checksum.' >&2
  exit 1
fi
(cd "$bundle" && sha256sum -c --quiet eldercare.tar.zst.sha256)
echo "Archive checksum verified ($(wc -c < "$archive") bytes)."
rm -f -- "$zip_path"

release_tree="$(bash "$script_dir/release-eldercare.sh" prepare "$run_key" "$commit_sha")"
release="$root/releases/gha-$run_key-$commit_sha"
case "$release_tree" in
  "$release/eldercare") ;;
  *) echo 'The prepared candidate path did not match this run.' >&2; exit 1 ;;
esac

python3 "$script_dir/plan-eldercare-sync.py" \
  --previous "$release/.previous-manifest.sha256" \
  --next "$manifest" \
  --changed "$delta/changed.paths.nul" \
  --removed "$delta/removed.paths.nul" \
  --summary "$delta/summary.json"
echo "Delta: $(cat "$delta/summary.json")"

unsafe_path() {
  local rel="$1"
  [[ "$rel" == ./* && "$rel" != './' && "$rel" != *'//'* && "$rel" != *'/./'* &&
     "$rel" != *'/../'* && "$rel" != *'/.' && "$rel" != *'/..' && "$rel" != */ &&
     "$rel" != *$'\n'* ]]
}

while IFS= read -r -d '' rel; do
  if ! unsafe_path "$rel"; then
    echo "Refusing an unsafe removed path: $rel" >&2
    exit 1
  fi
  rm -f -- "$release_tree/$rel"
done < "$delta/removed.paths.nul"
find "$release_tree" -mindepth 1 -depth -type d -empty -delete

if [[ -s "$delta/changed.paths.nul" ]]; then
  tr '\0' '\n' < "$delta/changed.paths.nul" > "$delta/changed.list"
  while IFS= read -r rel || [[ -n "$rel" ]]; do
    if ! unsafe_path "$rel"; then
      echo "Refusing an unsafe changed path: $rel" >&2
      exit 1
    fi
  done < "$delta/changed.list"
  # --no-recursion excludes directory entries, so prepare every changed file's parent.
  while IFS= read -r rel || [[ -n "$rel" ]]; do
    parent="${rel%/*}"
    mkdir -p -- "$release_tree/${parent#./}"
  done < "$delta/changed.list"
  echo "Extracting $(wc -l < "$delta/changed.list") changed file(s) from the archive."
  tar --zstd --extract --file="$archive" --directory="$release_tree" \
      --no-recursion --unlink-first --no-same-owner --no-same-permissions \
      --verbatim-files-from --files-from="$delta/changed.list"
else
  echo 'No changed files in this release.'
fi

bash "$script_dir/release-eldercare.sh" activate "$run_key" "$commit_sha" "$bundle"
rm -rf -- "$bundle" "$delta" "$zip_path"
echo 'Deployment complete.'
