#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

repo="$(cd "$(dirname "$0")/.." && pwd)"
script="$repo/deploy/prune-eldercare-releases.sh"
work="$(mktemp -d)"
# MSYS 的 mktemp 返回 C:\... 混写路径，重定向会失败；统一成 POSIX 路径。
if command -v cygpath > /dev/null; then work="$(cygpath -u "$work")"; fi
trap 'rm -rf -- "$work"' EXIT

# MSYS 没有 flock；Linux runner 上用的是真锁，这里只补一个不阻塞的桩。
if ! command -v flock > /dev/null; then
  mkdir -p "$work/bin"
  printf '#!/bin/sh\nexit 0\n' > "$work/bin/flock"
  chmod +x "$work/bin/flock"
  PATH="$work/bin:$PATH"
  export PATH
fi

fail() { echo "$*" >&2; exit 1; }
prune() { ELDERCARE_DEPLOY_ROOT="$1" bash "$script" "${@:2}"; }

seed() {
  local root="$1"
  mkdir -p "$root/releases/live/eldercare" "$root/releases/rollback/eldercare" \
    "$root/releases/orphan-a/eldercare" "$root/releases/orphan-b/eldercare"
  printf 'live\n' > "$root/releases/live/eldercare/index.html"
  printf 'rollback\n' > "$root/releases/rollback/eldercare/index.html"
  printf 'stale\n' > "$root/releases/orphan-a/eldercare/index.html"
  dd if=/dev/zero of="$root/releases/orphan-b/eldercare/big.bin" bs=1024 count=64 status=none
  ln -s "$root/releases/live" "$root/current"
  printf '%s\n' "$root/releases/rollback" > "$root/releases/live/.previous-target"
}

# 1) 试运行：一个都不删，但仍要指出会删哪些。
dry="$work/dry"
mkdir -p "$dry"
seed "$dry"
output="$(prune "$dry" --dry-run)"
[[ -d "$dry/releases/orphan-a" && -d "$dry/releases/orphan-b" ]] || fail 'A dry run removed a release.'
[[ "$output" == *'Would remove orphan-a'* ]] || fail 'A dry run did not report the orphan releases.'
[[ "$output" == *'Would remove orphan-b'* ]] || fail 'A dry run did not report the second orphan.'

# 2) 真跑：只留下当前版本和回滚目标。
real="$work/real"
mkdir -p "$real"
seed "$real"
output="$(prune "$real")"
[[ -d "$real/releases/live" ]] || fail 'Pruning removed the live release.'
[[ -d "$real/releases/rollback" ]] || fail 'Pruning removed the rollback target.'
[[ ! -e "$real/releases/orphan-a" ]] || fail 'Pruning left an orphan release behind.'
[[ ! -e "$real/releases/orphan-b" ]] || fail 'Pruning left the second orphan behind.'
[[ "$output" == *'Pruned 2 release(s)'* ]] || fail 'Pruning did not report what it removed.'
[[ -f "$real/releases/live/eldercare/index.html" ]] || fail 'Pruning damaged the live release.'
[[ -f "$real/releases/rollback/eldercare/index.html" ]] || fail 'Pruning damaged the rollback target.'

# 3) 重复执行必须是什么都不做。
output="$(prune "$real")"
[[ "$output" == *'Nothing to prune'* ]] || fail 'A second run should find nothing to prune.'

# 4) 回滚指针写成带斜杠或含 .. 的等价路径时，同样不能删掉目标。
odd="$work/odd"
mkdir -p "$odd"
seed "$odd"
printf '%s/\n' "$odd/releases/rollback" > "$odd/releases/live/.previous-target"
prune "$odd" > /dev/null
[[ -d "$odd/releases/rollback" ]] || fail 'Pruning removed a rollback target written with a trailing slash.'

# 5) 缺少回滚指针：只发告警，绝不删除。
noptr="$work/noptr"
mkdir -p "$noptr/releases/live/eldercare" "$noptr/releases/orphan/eldercare"
ln -s "$noptr/releases/live" "$noptr/current"
output="$(prune "$noptr")"
[[ -d "$noptr/releases/orphan" ]] || fail 'Pruning deleted a release without knowing the rollback target.'
[[ "$output" == *'::warning::'* ]] || fail 'A missing rollback pointer should surface a warning.'

# 6) 回滚指针指向 releases 之外：拒绝执行。
outside="$work/outside"
mkdir -p "$outside/releases/live/eldercare" "$outside/elsewhere" "$outside/releases/orphan/eldercare"
ln -s "$outside/releases/live" "$outside/current"
printf '%s\n' "$outside/elsewhere" > "$outside/releases/live/.previous-target"
if prune "$outside" > /dev/null 2>&1; then fail 'A rollback target outside the releases directory must be refused.'; fi
[[ -d "$outside/releases/orphan" ]] || fail 'Pruning deleted a release while refusing an unsafe rollback target.'

# 7) current 不是软链接：拒绝执行，且不动任何版本目录。
dir="$work/dir"
mkdir -p "$dir/releases/live/eldercare" "$dir/releases/orphan/eldercare"
printf '%s\n' "$dir/releases/orphan" > "$dir/releases/live/.previous-target"
if prune "$dir" > /dev/null 2>&1; then fail 'A directory in place of the current symlink must be refused.'; fi
[[ -d "$dir/releases/orphan" ]] || fail 'Pruning deleted a release while refusing an unsafe current link.'

# 8) 版本根不安全（相对路径、根目录本身）：拒绝执行。
if ELDERCARE_DEPLOY_ROOT='relative/root' bash "$script" > /dev/null 2>&1; then fail 'A relative release root must be refused.'; fi
if ELDERCARE_DEPLOY_ROOT='/' bash "$script" > /dev/null 2>&1; then fail 'The filesystem root must be refused.'; fi

echo 'prune-eldercare-releases: ok'
