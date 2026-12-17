#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo 'Usage: zixun-cms-release.sh deploy <40-character-commit-sha> <run-id-attempt> <absolute-tar.gz-path>' >&2
  echo '       zixun-cms-release.sh rollback <40-character-commit-sha> <run-id-attempt>' >&2
}

mode="${1:-}"
commit_sha="${2:-}"
release_id="${3:-}"
archive="${4:-}"
root="${ZIXUN_CMS_DEPLOY_ROOT:-/var/www/eldercare-zixun}"
env_file="${ZIXUN_CMS_ENV_FILE:-/etc/eldercare-zixun/cms.env}"
service_name=eldercare-zixun.service
service_user=eldercare-cms
deploy_group=eldercare-cms-deploy

case "$mode" in
  deploy)
    if [[ $# -ne 4 ]]; then usage; exit 2; fi
    ;;
  rollback)
    if [[ $# -ne 3 ]]; then usage; exit 2; fi
    ;;
  *) usage; exit 2 ;;
esac

if [[ ! "$commit_sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'A full 40-character lowercase commit SHA is required.' >&2
  usage
  exit 2
fi
if [[ ! "$release_id" =~ ^[0-9]+-[0-9]+$ ]]; then
  echo 'A numeric GitHub Actions run-id and attempt are required.' >&2
  usage
  exit 2
fi
if [[ "$root" != /* || "$root" == / || ! -d "$root" || -L "$root" ]]; then
  echo 'The CMS deployment root must be an existing, non-symlink directory.' >&2
  exit 2
fi
if ! command -v sudo >/dev/null || ! command -v systemd-run >/dev/null || ! command -v flock >/dev/null || ! command -v python3 >/dev/null || ! command -v tar >/dev/null || ! command -v curl >/dev/null || ! command -v pg_dump >/dev/null || ! command -v sha256sum >/dev/null; then
  echo 'sudo, systemd-run, flock, python3, tar, curl, pg_dump, and sha256sum are required on the CMS host.' >&2
  exit 2
fi

exec 9>"$root/.release.lock"
flock -x 9

releases="$root/releases"
current="$root/current"
mkdir -p -- "$releases"

active_target=''
if [[ -L "$current" ]]; then
  active_target="$(readlink -f -- "$current")"
  case "$active_target" in
    "$releases"/*) ;;
    *) echo 'The current CMS release points outside the releases directory.' >&2; exit 2 ;;
  esac
elif [[ -e "$current" ]]; then
  echo 'The current CMS path exists but is not a symlink.' >&2
  exit 2
fi

switch_current() {
  local target="$1"
  local temporary="$root/.current-$commit_sha-$release_id-$$"
  if [[ -e "$temporary" || -L "$temporary" ]]; then
    echo 'A temporary current symlink already exists.' >&2
    return 1
  fi
  ln -s -- "$target" "$temporary"
  mv -Tf -- "$temporary" "$current"
}

check_runtime_config() {
  sudo -n test -f "$env_file" || {
    echo "Missing production environment file: $env_file" >&2
    return 1
  }
  local env_metadata
  env_metadata="$(sudo -n stat -c '%U:%a' -- "$env_file")"
  if [[ "$env_metadata" != root:600 ]]; then
    echo 'The production environment file must be owned by root with mode 0600.' >&2
    return 1
  fi

  sudo -n systemd-run --quiet --wait --pipe --collect \
    --unit="zixun-cms-config-$commit_sha" \
    --property=Type=oneshot \
    --property="User=$service_user" \
    --property="Group=$service_user" \
    --property="SupplementaryGroups=$deploy_group" \
    --property="EnvironmentFile=$env_file" \
    --property=Environment=NODE_ENV=production \
    --property=Environment=PATH=/usr/local/bin:/usr/bin:/bin \
    /usr/bin/env node --input-type=module -e '
      const required = ["DATABASE_URL", "PAYLOAD_SECRET", "CMS_SERVER_URL", "PUBLIC_SITE_URL", "S3_ENDPOINT", "S3_REGION", "S3_BUCKET", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"];
      if (required.some((name) => !process.env[name])) throw new Error("Required CMS production setting is missing");
      const database = new URL(process.env.DATABASE_URL);
      const endpoint = new URL(process.env.S3_ENDPOINT);
      if (!["postgres:", "postgresql:"].includes(database.protocol) || !database.hostname || !database.pathname.slice(1) || /CHANGE_ME|REPLACE_WITH/i.test(process.env.DATABASE_URL)) throw new Error("DATABASE_URL must reference a configured PostgreSQL database");
      if (process.env.PAYLOAD_SECRET.length < 32 || /CHANGE_ME|REPLACE_WITH/i.test(process.env.PAYLOAD_SECRET)) throw new Error("PAYLOAD_SECRET is invalid");
      if (new URL(process.env.CMS_SERVER_URL).origin !== "https://yanglaoxy.com" || new URL(process.env.PUBLIC_SITE_URL).origin !== "https://yanglaoxy.com") throw new Error("CMS origins must use https://yanglaoxy.com");
      if (endpoint.protocol !== "https:" || !endpoint.hostname.endsWith(".myqcloud.com")) throw new Error("S3_ENDPOINT must be a Tencent COS HTTPS endpoint");
      if (!/^[a-z0-9][a-z0-9-]*-[0-9]+$/.test(process.env.S3_BUCKET) || process.env.S3_FORCE_PATH_STYLE !== "true") throw new Error("S3_BUCKET or S3_FORCE_PATH_STYLE is invalid");
      if (/CHANGE_ME|REPLACE_WITH/i.test(process.env.S3_ACCESS_KEY_ID + process.env.S3_SECRET_ACCESS_KEY)) throw new Error("S3 credentials are placeholders");
    '
}

backup_database() {
  local backup_dir=/var/backups/eldercare-zixun
  local backup_file="$backup_dir/${commit_sha}-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
  sudo -n test -d "$backup_dir" || {
    echo "Production backup directory is missing: $backup_dir" >&2
    return 1
  }
  sudo -n systemd-run --quiet --wait --pipe --collect \
    --unit="zixun-cms-backup-$commit_sha" \
    --property=Type=oneshot \
    --property="User=$service_user" \
    --property="Group=$service_user" \
    --property="SupplementaryGroups=$deploy_group" \
    --property=RuntimeDirectory=eldercare-zixun-pgdump \
    --property=RuntimeDirectoryMode=0700 \
    --property="EnvironmentFile=$env_file" \
    --property=Environment=NODE_ENV=production \
    --property=Environment=PATH=/usr/local/bin:/usr/bin:/bin \
    /usr/bin/env node --input-type=module -e '
      import { lstat, open, unlink, writeFile } from "node:fs/promises";
      import { createHash } from "node:crypto";
      import { spawnSync } from "node:child_process";
      import { createReadStream } from "node:fs";
      import { dirname, basename } from "node:path";

      const backupFile = process.argv[1];
      const database = new URL(process.env.DATABASE_URL);
      if (!["postgres:", "postgresql:"].includes(database.protocol) || !database.hostname || !database.pathname.slice(1)) throw new Error("DATABASE_URL must include PostgreSQL host and database");
      const backupDir = dirname(backupFile);
      const directory = await lstat(backupDir);
      if (!directory.isDirectory() || directory.isSymbolicLink()) throw new Error("Production backup directory must be a real directory");
      await import("node:fs/promises").then(({ access, constants }) => access(backupDir, constants.W_OK));

      const pgpassPath = "/run/eldercare-zixun-pgdump/pgpass";
      const escapePgpass = (value) => value.replaceAll("\\", "\\\\").replaceAll(":", "\\:").replaceAll("\n", "\\n");
      const passwordFile = await open(pgpassPath, "wx", 0o600);
      try {
        await passwordFile.writeFile(`${escapePgpass(database.hostname)}:${escapePgpass(database.port || "5432")}:${escapePgpass(decodeURIComponent(database.pathname.slice(1)))}:${escapePgpass(decodeURIComponent(database.username))}:${escapePgpass(decodeURIComponent(database.password))}\n`);
        await passwordFile.chmod(0o600);
      } finally {
        await passwordFile.close();
      }

      const databaseName = decodeURIComponent(database.pathname.slice(1));
      const args = ["--format=custom", "--no-owner", "--no-acl", `--host=${database.hostname}`, `--port=${database.port || "5432"}`, `--username=${decodeURIComponent(database.username)}`, `--dbname=${databaseName}`, `--file=${backupFile}`];
      const childEnvironment = { PATH: process.env.PATH || "/usr/local/bin:/usr/bin:/bin", PGPASSFILE: pgpassPath };
      if (database.searchParams.has("sslmode")) childEnvironment.PGSSLMODE = database.searchParams.get("sslmode");
      process.umask(0o077);

      try {
        const created = await open(backupFile, "wx", 0o600);
        await created.close();
        const result = spawnSync("pg_dump", args, { env: childEnvironment, stdio: "inherit" });
        if (result.error) throw result.error;
        if (result.status !== 0) throw new Error(`pg_dump failed with exit status ${result.status}`);
        const hash = createHash("sha256");
        let byteCount = 0;
        for await (const chunk of createReadStream(backupFile)) {
          byteCount += chunk.length;
          hash.update(chunk);
        }
        if (byteCount === 0) throw new Error("pg_dump produced an empty backup");
        const digest = hash.digest("hex");
        const checksumFile = `${backupFile}.sha256`;
        await writeFile(checksumFile, `${digest}  ${basename(backupFile)}\n`, { flag: "wx", mode: 0o600 });
        const verified = spawnSync("sha256sum", ["--check", "--status", checksumFile], { cwd: backupDir, env: childEnvironment, stdio: "inherit" });
        if (verified.error) throw verified.error;
        if (verified.status !== 0) throw new Error("Database backup SHA-256 verification failed");
        console.log(`Database backup verified: ${backupFile} (sha256 ${digest})`);
      } catch (error) {
        await unlink(backupFile).catch(() => {});
        await unlink(`${backupFile}.sha256`).catch(() => {});
        throw error;
      } finally {
        await unlink(pgpassPath);
      }
    ' "$backup_file"
}

run_payload_cli() {
  local release_path="$1"
  shift
  local command_name="${1//:/-}"
  local migration_path="$release_path/migration-runtime"
  sudo -n systemd-run --quiet --wait --pipe --collect \
    --unit="zixun-cms-$command_name-$commit_sha" \
    --property=Type=oneshot \
    --property="User=$service_user" \
    --property="Group=$service_user" \
    --property="SupplementaryGroups=$deploy_group" \
    --property="WorkingDirectory=$migration_path" \
    --property="EnvironmentFile=$env_file" \
    --property=Environment=NODE_ENV=production \
    --property=Environment=PATH=/usr/local/bin:/usr/bin:/bin \
    /usr/bin/env node node_modules/payload/bin.js "$@"
}

check_cos_access() {
  local release_path="$1"
  local migration_path="$release_path/migration-runtime"
  sudo -n systemd-run --quiet --wait --pipe --collect \
    --unit="zixun-cms-cos-check-$commit_sha" \
    --property=Type=oneshot \
    --property="User=$service_user" \
    --property="Group=$service_user" \
    --property="SupplementaryGroups=$deploy_group" \
    --property="WorkingDirectory=$migration_path" \
    --property="EnvironmentFile=$env_file" \
    --property=Environment=NODE_ENV=production \
    --property=Environment=PATH=/usr/local/bin:/usr/bin:/bin \
    /usr/bin/env node --input-type=module -e '
      import { HeadBucketCommand, S3Client } from "@aws-sdk/client-s3";
      const client = new S3Client({
        endpoint: process.env.S3_ENDPOINT,
        region: process.env.S3_REGION,
        forcePathStyle: process.env.S3_FORCE_PATH_STYLE === "true",
        credentials: { accessKeyId: process.env.S3_ACCESS_KEY_ID, secretAccessKey: process.env.S3_SECRET_ACCESS_KEY },
      });
      try {
        await client.send(new HeadBucketCommand({ Bucket: process.env.S3_BUCKET }));
      } catch {
        console.error("Configured private COS bucket is not reachable with the CMS service credentials.");
        process.exitCode = 1;
      } finally {
        client.destroy();
      }
    '
}

wait_for_health() {
  local attempt status
  for attempt in $(seq 1 20); do
    status="$(curl --silent --connect-timeout 3 --max-time 5 \
      --header 'Host: yanglaoxy.com' --output /dev/null --write-out '%{http_code}' \
      http://127.0.0.1:3100/zixun/admin/ || true)"
    if [[ "$status" =~ ^(200|201|202|204|301|302|307|308)$ ]]; then
      echo "CMS health check passed with HTTP $status."
      return 0
    fi
    sleep 2
  done
  echo "CMS health check failed at http://127.0.0.1:3100/zixun/admin/ (last status: ${status:-no response})." >&2
  return 1
}

rollback_release() {
  local candidate="$1"
  if [[ ! -L "$current" || "$(readlink -f -- "$current")" != "$candidate" ]]; then
    echo 'The requested release is not currently active; refusing rollback.' >&2
    return 1
  fi
  if [[ ! -f "$candidate/.previous-target" ]]; then
    echo 'The active release does not record a previous release.' >&2
    return 1
  fi
  local previous
  previous="$(cat -- "$candidate/.previous-target")"
  case "$previous" in
    "$releases"/*) ;;
    *) echo 'The previous CMS release is outside the releases directory.' >&2; return 1 ;;
  esac
  if [[ ! -s "$previous/app/server.js" || ! -s "$previous/migration-runtime/node_modules/payload/bin.js" ]]; then
    echo 'The previous CMS release is incomplete.' >&2
    return 1
  fi
  switch_current "$previous"
  if ! sudo -n systemctl restart "$service_name" || ! wait_for_health; then
    switch_current "$candidate"
    sudo -n systemctl restart "$service_name" || true
    echo 'The previous CMS release failed health checks; restored the active symlink.' >&2
    return 1
  fi
  echo "Rolled back CMS to $previous"
}

case "$mode" in
  deploy)
    if [[ ! "$archive" = /* || ! -f "$archive" ]]; then
      echo 'An absolute path to the uploaded CMS tar.gz archive is required.' >&2
      usage
      exit 2
    fi
    candidate="$releases/$commit_sha-$release_id"
    if [[ -e "$candidate" || -L "$candidate" ]]; then
      echo 'This CMS release already exists; rerun the workflow with a new commit or attempt.' >&2
      exit 2
    fi
    unit_state="$(sudo -n systemctl show --property=LoadState --value "$service_name")"
    if [[ "$unit_state" != loaded ]]; then
      echo "The systemd unit $service_name must be installed and daemon-reloaded before deployment." >&2
      exit 2
    fi
    check_runtime_config

    stage="$releases/.incoming-$commit_sha-$release_id-$$"
    if [[ -e "$stage" || -L "$stage" ]]; then
      echo 'A staging directory already exists.' >&2
      exit 2
    fi
    mkdir -m 2770 -- "$stage"
    cleanup_stage() {
      if [[ -d "$stage" && ! -L "$stage" ]]; then rm -rf -- "$stage"; fi
    }
    trap cleanup_stage EXIT

    python3 - "$archive" <<'PY'
import pathlib
import sys
import tarfile

archive = pathlib.Path(sys.argv[1])
with tarfile.open(archive, "r:gz") as package:
    seen = set()
    for entry in package.getmembers():
        path = pathlib.PurePosixPath(entry.name)
        if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts) or "\\" in entry.name:
            raise SystemExit("CMS archive contains an unsafe path")
        if path.parts[0] not in {"app", "migration-runtime", "release.txt", "manifest.sha256"}:
            raise SystemExit("CMS archive contains an unexpected top-level path")
        if path.parts[0] in {"release.txt", "manifest.sha256"} and len(path.parts) != 1:
            raise SystemExit("CMS release metadata must be stored at the package root")
        if not (entry.isdir() or entry.isfile()):
            raise SystemExit("CMS archive may contain only directories and regular files")
        if entry.name in seen:
            raise SystemExit("CMS archive contains a duplicate path")
        seen.add(entry.name)
    if "release.txt" not in seen or "manifest.sha256" not in seen:
        raise SystemExit("CMS archive is missing release metadata")
PY
    tar --extract --gzip --file="$archive" --directory="$stage" --no-same-owner --no-same-permissions

    if [[ "$(tr -d '\r\n' < "$stage/release.txt")" != "$commit_sha" ]]; then
      echo 'The release marker does not match the requested source commit.' >&2
      exit 1
    fi
    python3 - "$stage" <<'PY'
import hashlib
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
manifest = root / "manifest.sha256"
entries = {}
for line in manifest.read_text(encoding="utf-8").splitlines():
    match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
    if not match:
        raise SystemExit("CMS file manifest has an invalid line")
    digest, relative = match.groups()
    path = pathlib.PurePosixPath(relative)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts) or "\\" in relative:
        raise SystemExit("CMS file manifest contains an unsafe path")
    if relative in entries:
        raise SystemExit("CMS file manifest contains a duplicate path")
    entries[relative] = digest
actual = {item.relative_to(root).as_posix() for item in root.rglob("*") if item.is_file() and item != manifest}
if actual != set(entries):
    raise SystemExit("CMS file manifest does not exactly cover the extracted release")
for relative, expected in entries.items():
    if hashlib.sha256((root / relative).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"CMS file checksum failed: {relative}")
PY

    if [[ ! -s "$stage/app/server.js" || ! -d "$stage/app/.next/static" || ! -s "$stage/migration-runtime/package.json" || ! -s "$stage/migration-runtime/node_modules/payload/bin.js" || ! -s "$stage/migration-runtime/src/payload.config.ts" || ! -s "$stage/migration-runtime/src/migrations/index.ts" ]]; then
      echo 'CMS release is missing standalone files or the Payload migration runtime.' >&2
      exit 1
    fi
    if ! (cd "$stage/migration-runtime" && node --input-type=module -e 'import.meta.resolve("tsx/esm/api")' >/dev/null); then
      echo 'CMS migration runtime is missing the tsx ESM API required by the Payload CLI.' >&2
      exit 1
    fi
    if [[ ! -d "$stage/app/.next/cache" ]]; then mkdir -p "$stage/app/.next/cache"; fi
    find "$stage" -type d -exec chmod 2750 {} +
    find "$stage" -type f -exec chmod 0640 {} +
    chmod 2770 "$stage/app/.next/cache"
    chgrp -R "$deploy_group" "$stage"
    find "$stage" -type d -exec chmod 2750 {} +
    chmod 2770 "$stage/app/.next/cache"
    mv -T -- "$stage" "$candidate"
    trap - EXIT

    check_cos_access "$candidate"
    backup_database
    run_payload_cli "$candidate" migrate:status
    run_payload_cli "$candidate" migrate

    if [[ -L "$current" ]]; then
      active_target="$(readlink -f -- "$current")"
      case "$active_target" in
        "$releases"/*) ;;
        *) echo 'The current CMS release changed to an unsafe path during deployment.' >&2; exit 1 ;;
      esac
      printf '%s\n' "$active_target" > "$candidate/.previous-target"
    fi

    if [[ "$active_target" != "" && "$(readlink -f -- "$current")" != "$active_target" ]]; then
      echo 'The active CMS release changed during migration; refusing to switch.' >&2
      exit 1
    fi
    switch_current "$candidate"
    if ! sudo -n systemctl enable "$service_name" || ! sudo -n systemctl restart "$service_name" || ! wait_for_health; then
      if [[ -n "$active_target" ]]; then
        switch_current "$active_target"
        sudo -n systemctl restart "$service_name" || true
        wait_for_health || true
      else
        rm -f -- "$current"
        sudo -n systemctl stop "$service_name" || true
      fi
      echo 'CMS did not pass health checks; restored the previous active release.' >&2
      exit 1
    fi
    echo "Published CMS release $commit_sha"
    ;;
  rollback)
    if [[ -n "$archive" ]]; then
      usage
      exit 2
    fi
    if [[ -z "$active_target" ]]; then
      echo 'No active CMS release is available to roll back.' >&2
      exit 2
    fi
    if [[ "$active_target" != "$releases/$commit_sha-$release_id" ]]; then
      echo 'The supplied commit SHA and run-id-attempt do not match the active CMS release.' >&2
      exit 2
    fi
    rollback_release "$active_target"
    ;;
  *)
    usage
    exit 2
    ;;
esac
