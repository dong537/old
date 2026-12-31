#!/usr/bin/env bash
set -euo pipefail

# 用一个本地 HTTP 服务模拟 Artifact 直链，验证服务器端的拉取、增量应用与切换。
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
# 在 MSYS 下 mktemp 可能直接给出 Windows 路径，脚本要求 POSIX 绝对路径。
if command -v cygpath > /dev/null; then work="$(cygpath -u -- "$work")"; fi
server_pid=''
cleanup() {
  if [[ -n "$server_pid" ]]; then kill "$server_pid" 2>/dev/null || true; fi
  rm -rf -- "$work" 2>/dev/null || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

# MSYS 没有 flock；Linux runner 上用的是真锁，这里只补一个不阻塞的桩。
if ! command -v flock > /dev/null; then
  mkdir -p "$work/bin"
  printf '#!/bin/sh\nexit 0\n' > "$work/bin/flock"
  chmod +x "$work/bin/flock"
  PATH="$work/bin:$PATH"
  export PATH
fi

win_path() {
  if command -v cygpath > /dev/null; then cygpath -w -- "$1"; else printf '%s' "$1"; fi
}

make_manifest() {
  local tree="$1" out="$2"
  # MSYS 的 sha256sum 用 "*" 标记二进制，CI 的 Linux 版本用两个空格；统一成清单格式。
  ( cd "$tree" && find . -type f | LC_ALL=C sort | while IFS= read -r f; do sha256sum -- "$f" | sed 's/ \*/  /'; done ) > "$out"
}

# 两个版本的静态站点：同名的改动、下线的旧页、新增的页面。
old_tree="$work/old"
new_tree="$work/new"
mkdir -p "$old_tree/quanguo/alpha" "$old_tree/quanguo/legacy" "$old_tree/data"
mkdir -p "$new_tree/quanguo/alpha" "$new_tree/quanguo/fresh" "$new_tree/data"
mkdir -p "$new_tree/industry-chain/g07-3-institution"

sha_old='1111111111111111111111111111111111111111'
sha_new='2222222222222222222222222222222222222222'

printf '<html>home v1</html>\n' > "$old_tree/index.html"
printf '<html>404</html>\n' > "$old_tree/404.html"
printf '%s\n' "$sha_old" > "$old_tree/release.txt"
printf '<html>alpha v1</html>\n' > "$old_tree/quanguo/alpha/index.html"
printf '<html>legacy</html>\n' > "$old_tree/quanguo/legacy/index.html"
printf '{"v":1}\n' > "$old_tree/data/list.v1.json"
printf 'shared asset\n' > "$old_tree/static.css"

printf '<html>home v2 updated</html>\n' > "$new_tree/index.html"
printf '<html>404</html>\n' > "$new_tree/404.html"
printf '%s\n' "$sha_new" > "$new_tree/release.txt"
printf '<html>alpha v2 updated</html>\n' > "$new_tree/quanguo/alpha/index.html"
printf '<html>fresh</html>\n' > "$new_tree/quanguo/fresh/index.html"
printf '<html>new source detail</html>\n' > "$new_tree/industry-chain/g07-3-institution/index.html"
printf 'source detail index\n' > "$new_tree/industry-chain/g07-3-institution/index.txt"
printf '{"v":2}\n' > "$new_tree/data/list.v1.json"
printf 'shared asset\n' > "$new_tree/static.css"
# 让产物超过一个分片，覆盖多路 Range 拼接的路径。
python3 -c 'import os, sys; open(sys.argv[1], "wb").write(os.urandom(2621440))' "$(win_path "$new_tree/data/large.bin")"


# 把“已上线”的旧版本装进 release 根目录，并写入清单供 prepare 复用。
root="$work/deploy-root"
mkdir -p "$root/releases"
old_release="$root/releases/gha-1-1-$sha_old"
mkdir -p "$old_release"
cp -a "$old_tree" "$old_release/eldercare"
make_manifest "$old_release/eldercare" "$old_release/eldercare.manifest.sha256"
ln -s "$old_release" "$root/current"

# 造出与 CI 同形的产物：全量 tar.zst + 清单 + 校验和，再打成一个 zip。
package="$work/package"
mkdir -p "$package"
make_manifest "$new_tree" "$package/eldercare.manifest.sha256"
tar -cf - -C "$new_tree" . | zstd -3 -q -f -o "$package/eldercare.tar.zst"
( cd "$package" && sha256sum eldercare.tar.zst > eldercare.tar.zst.sha256 )
python3 - "$(win_path "$package")" "$(win_path "$package/artifact.zip")" <<'PY'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("eldercare.tar.zst", "eldercare.tar.zst.sha256", "eldercare.manifest.sha256"):
        z.write(os.path.join(src, name), name)
PY

# 支持 Range 的静态服务，模拟 GitHub 的签名下载端点。
python3 - "$(win_path "$package")" 8731 <<'PY' &
import http.server, os, sys
root, port = sys.argv[1], int(sys.argv[2])
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        # 模拟 GitHub 的 artifact API：带令牌请求后 302 到签名直链。
        if self.path.startswith('/api/'):
            if not self.headers.get('Authorization'):
                self.send_error(401)
                return
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1:%d/artifact.zip' % port)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        name = self.path.rsplit('/', 1)[-1]
        target = os.path.join(root, name)
        if not os.path.isfile(target):
            self.send_error(404)
            return
        size = os.path.getsize(target)
        header = self.headers.get('Range', '')
        start, end = 0, size - 1
        status = 200
        if header.startswith('bytes='):
            spec = header[6:].split('-', 1)
            start = int(spec[0]) if spec[0] else 0
            end = int(spec[1]) if len(spec) > 1 and spec[1] else size - 1
            end = min(end, size - 1)
            status = 206
        with open(target, 'rb') as handle:
            handle.seek(start)
            body = handle.read(end - start + 1)
        self.send_response(status)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(len(body)))
        if status == 206:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
        self.end_headers()
        self.wfile.write(body)
    def do_HEAD(self):
        name = self.path.rsplit('/', 1)[-1]
        target = os.path.join(root, name)
        if not os.path.isfile(target):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(os.path.getsize(target)))
        self.end_headers()
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
PY
server_pid=$!

probe="$work/probe.bin"
for _ in $(seq 1 50); do
  if curl -fsS -o "$probe" "http://127.0.0.1:8731/artifact.zip" 2>/dev/null; then break; fi
  sleep 0.1
done
curl -fsS -o "$probe" "http://127.0.0.1:8731/artifact.zip" || fail 'the local artifact server did not start'

upload_dir="$work/upload"
mkdir -p "$upload_dir"
cp "$here/deploy/release-eldercare.sh" "$here/deploy/fetch-and-apply-eldercare.sh" \
   "$here/deploy/materialize-preview-release.py" "$upload_dir/"

# Git Bash 会把这类变量当路径改写成 Windows 形式，CI 的 Linux runner 不需要。
export MSYS2_ENV_CONV_EXCL='ELDERCARE_DEPLOY_ROOT'
# Git Bash 会把这类变量当路径改写成 Windows 形式，CI 的 Linux runner 不需要。
export MSYS2_ENV_CONV_EXCL='ELDERCARE_DEPLOY_ROOT'
printf '%s\n' 'test-token' | env ELDERCARE_DEPLOY_ROOT="$root" ELDERCARE_FETCH_JOBS=4 \
  bash "$upload_dir/fetch-and-apply-eldercare.sh" 2-1 "$sha_new" \
  "http://127.0.0.1:8731/api/artifacts/1/zip" "$upload_dir" > "$work/deploy.log" 2>&1 ||
  { cat "$work/deploy.log" >&2; fail 'the fetch-and-apply script failed'; }

current="$(readlink -f "$root/current")"
[[ "$current" == "$root/releases/gha-2-1-$sha_new" ]] || fail "current release is $current"
tree="$current/eldercare"

[[ "$(cat "$tree/release.txt")" == "$sha_new" ]] || fail 'the release marker was not updated'
[[ ! -e "$tree/index.html" ]] || fail 'the old uncompressed homepage is still present'
[[ "$(gzip -cd -- "$tree/index.html.gz")" == '<html>home v2 updated</html>' ]] || fail 'the compressed homepage was not applied'
[[ "$(gzip -cd -- "$tree/quanguo/alpha/index.html.gz")" == '<html>alpha v2 updated</html>' ]] || fail 'the compressed detail page was not applied'
[[ "$(gzip -cd -- "$tree/quanguo/fresh/index.html.gz")" == '<html>fresh</html>' ]] || fail 'the added page is missing'
[[ "$(gzip -cd -- "$tree/industry-chain/g07-3-institution/index.txt.gz")" == 'source detail index' ]] || fail 'the new directory tree was not applied'
[[ ! -e "$tree/quanguo/legacy" ]] || fail 'the removed page is still present'
[[ "$(cat "$tree/data/list.v1.json")" == '{"v":2}' ]] || fail 'the changed data file was not applied'
[[ "$(wc -c < "$tree/data/large.bin")" == '2621440' ]] || fail 'the multi-range payload is incomplete'
cmp -s "$tree/static.css" "$new_tree/static.css" || fail 'the unchanged asset drifted'
[[ -f "$current/eldercare.manifest.sha256" ]] || fail 'the manifest was not stored with the release'
[[ -f "$current/eldercare.source-manifest.sha256" ]] || fail 'the source manifest was not stored with the release'
[[ -f "$root/releases/gha-1-1-$sha_old/eldercare/index.html" ]] || fail 'the previous release was modified'
grep -q 'home v1' "$root/releases/gha-1-1-$sha_old/eldercare/index.html" || fail 'the previous release content changed'

# Publish a second source snapshot to verify that a gzip-backed release is a valid delta baseline.
sha_third='3333333333333333333333333333333333333333'
third_tree="$work/third"
mkdir -p "$third_tree"
cp -a "$new_tree/." "$third_tree/"
printf '%s\n' "$sha_third" > "$third_tree/release.txt"
printf '<html>alpha v3</html>\n' > "$third_tree/quanguo/alpha/index.html"
rm -f -- "$package/eldercare.tar.zst" "$package/eldercare.tar.zst.sha256" "$package/eldercare.manifest.sha256" "$package/artifact.zip"
make_manifest "$third_tree" "$package/eldercare.manifest.sha256"
tar -cf - -C "$third_tree" . | zstd -3 -q -f -o "$package/eldercare.tar.zst"
( cd "$package" && sha256sum eldercare.tar.zst > eldercare.tar.zst.sha256 )
python3 - "$(win_path "$package")" "$(win_path "$package/artifact.zip")" <<'PY'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("eldercare.tar.zst", "eldercare.tar.zst.sha256", "eldercare.manifest.sha256"):
        z.write(os.path.join(src, name), name)
PY
printf '%s\n' 'test-token' | env ELDERCARE_DEPLOY_ROOT="$root" ELDERCARE_FETCH_JOBS=4 \
  bash "$upload_dir/fetch-and-apply-eldercare.sh" 3-1 "$sha_third" \
  "http://127.0.0.1:8731/api/artifacts/1/zip" "$upload_dir" > "$work/deploy-third.log" 2>&1 ||
  { cat "$work/deploy-third.log" >&2; fail 'the follow-up deployment failed'; }
third_current="$(readlink -f "$root/current")"
[[ "$third_current" == "$root/releases/gha-3-1-$sha_third" ]] || fail "follow-up release is $third_current"
[[ "$(gzip -cd -- "$third_current/eldercare/quanguo/alpha/index.html.gz")" == '<html>alpha v3</html>' ]] || fail 'follow-up changed page was not applied'
[[ "$(gzip -cd -- "$third_current/eldercare/index.html.gz")" == '<html>home v2 updated</html>' ]] || fail 'follow-up deployment changed an unchanged page'
[[ -f "$third_current/eldercare.source-manifest.sha256" ]] || fail 'follow-up source manifest was not stored'

grep -E 'range|Delta' "$work/deploy.log" || true
echo 'fetch-and-apply tests passed'
