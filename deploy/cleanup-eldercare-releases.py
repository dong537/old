#!/usr/bin/env python3
"""Delete one audited, exact set of obsolete eldercare releases."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import pathlib
import shutil
import sys


EXPECTED_CURRENT_NAME = "gha-202611301638-1-7928eaf4897fbb7c90b139fff1b7650ffd755632"
EXPECTED_ROLLBACK_NAME = "gha-46364956177-9001-0936a0334bd33873f089782dd472db5f00b4bd7b"
EXPECTED_RECLAIM_BYTES = 9_573_859_328
RELEASE_ALLOWLIST = (
    "20261116T165516-13583595",
    "20261116T191545-33e67f84",
    "gha-44905378199-1-6064dc3a6608b2cf3ae281cea252dca11cb5b17e",
    "gha-45158178687-1-236b9d6137102d3ec71347f53cdff4997f73ac45",
    "gha-45324176851-1-01e6812b2a3a509371e0edc3fad6ce9edaf8770b",
    "gha-45355017458-1-e8a2817d18f0cd50a1db1da25783ccb758422f5b",
    "gha-45459878847-1-ad12b5dd767c8dcffe0fa99c85f8a7adac127e21",
    "gha-45463894107-1-ad12b5dd767c8dcffe0fa99c85f8a7adac127e21",
    "national-20261118-e2c2dd9e",
    "qcc-20261116-61931034",
    "qcc-20261116-dadc439b",
)


def allocated_bytes(info: os.stat_result) -> int:
    blocks = getattr(info, "st_blocks", None)
    if blocks is not None:
        return blocks * 512
    return ((info.st_size + 4095) // 4096) * 4096


def iter_entries(root: pathlib.Path):
    for directory, names, files in os.walk(root, followlinks=False):
        base = pathlib.Path(directory)
        yield base, base.lstat()
        for name in names + files:
            path = base / name
            if path.is_symlink() or path.is_file():
                yield path, path.lstat()


def safe_release_target(path: pathlib.Path, releases: pathlib.Path) -> pathlib.Path:
    target = path.resolve(strict=True)
    if target.parent != releases.resolve(strict=True) or not target.is_dir() or target.is_symlink():
        raise ValueError(f"{path} is not a direct release directory")
    return target


def collective_reclaim_bytes(targets: list[pathlib.Path]) -> int:
    candidate_links: dict[tuple[int, int], int] = {}
    candidate_info: dict[tuple[int, int], os.stat_result] = {}
    directory_and_symlink_bytes = 0
    for release in targets:
        for path, info in iter_entries(release):
            key = (info.st_dev, info.st_ino)
            if path.is_dir() or path.is_symlink():
                directory_and_symlink_bytes += allocated_bytes(info)
            else:
                candidate_links[key] = candidate_links.get(key, 0) + 1
                candidate_info[key] = info
    return directory_and_symlink_bytes + sum(
        allocated_bytes(candidate_info[key])
        for key, count in candidate_links.items()
        if count == candidate_info[key].st_nlink
    )


def is_within(path: pathlib.Path, targets: list[pathlib.Path]) -> bool:
    for target in targets:
        if path == target or target in path.parents:
            return True
    return False


_UNREADABLE_PIDS: list[int] = []


def process_references(targets: list[pathlib.Path], *, allow_unreadable: bool = False) -> list[dict]:
    """Find processes holding a path inside the targets.

    A non-root deploy user cannot read /proc/<root-pid>/cwd, so an "every process
    inspected" guarantee is impossible in practice. With allow_unreadable the
    unreadable PIDs are reported instead of blocking; any process that *can* be
    inspected still blocks the cleanup when it references a target.
    """
    references = []
    denied_pids = set()
    proc = pathlib.Path("/proc")
    if not proc.is_dir():
        raise RuntimeError("/proc is unavailable; process-use safety check cannot run")
    for process in proc.iterdir():
        if not process.name.isdigit() or process.name == str(os.getpid()):
            continue
        candidates = [("cwd", process / "cwd"), ("root", process / "root"), ("exe", process / "exe")]
        fd_root = process / "fd"
        try:
            candidates.extend((f"fd/{fd.name}", fd) for fd in fd_root.iterdir())
        except PermissionError:
            denied_pids.add(int(process.name))
        except (FileNotFoundError, OSError):
            pass
        for label, link in candidates:
            try:
                raw = os.readlink(link)
                if not raw.startswith("/"):
                    continue
                resolved = pathlib.Path(raw.removesuffix(" (deleted)")).resolve(strict=False)
            except PermissionError:
                denied_pids.add(int(process.name))
                continue
            except (FileNotFoundError, OSError):
                continue
            if is_within(resolved, targets):
                references.append({"pid": int(process.name), "reference": label, "path": str(resolved)})
    if denied_pids:
        _UNREADABLE_PIDS[:] = sorted(denied_pids)
        if not allow_unreadable:
            raise RuntimeError(
                "cannot inspect every process for release references; permission denied for PIDs "
                + ",".join(str(pid) for pid in sorted(denied_pids))
            )
        print(
            "warning: tolerated "
            + str(len(denied_pids))
            + " processes whose /proc entries are unreadable (root-owned); "
            + "no inspectable process references a target release",
            file=sys.stderr,
        )
    else:
        _UNREADABLE_PIDS[:] = []
    return references


_DEFAULT_PROCESS_REFERENCES = process_references


def cleanup_releases(
    root: pathlib.Path,
    *,
    minimum_reclaim_bytes: int = EXPECTED_RECLAIM_BYTES,
    minimum_free_bytes: int = 0,
    process_references=process_references,
    allow_unreadable_processes: bool = False,
) -> dict:
    root = root.resolve(strict=True)
    releases = root / "releases"
    current_link = root / "current"
    lock_path = root / ".release.lock"
    if not releases.is_dir() or not current_link.is_symlink() or not lock_path.is_file():
        raise ValueError("release root, current symlink, or existing release lock is missing")

    with lock_path.open("r+") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("another release task holds the deployment lock") from error

        current = safe_release_target(current_link, releases)
        if current.name != EXPECTED_CURRENT_NAME:
            raise ValueError(f"current release changed: {current.name}")
        previous_value = (current / ".previous-target").read_text(encoding="utf-8").strip()
        rollback = safe_release_target(pathlib.Path(previous_value), releases)
        if rollback.name != EXPECTED_ROLLBACK_NAME:
            raise ValueError(f"rollback release changed: {rollback.name}")

        unsafe_allowlisted = [name for name in RELEASE_ALLOWLIST if (releases / name).is_symlink()]
        if unsafe_allowlisted:
            raise ValueError(f"allowlisted targets are not direct release directories: {unsafe_allowlisted}")
        release_dirs = sorted(
            (entry for entry in releases.iterdir() if entry.is_dir() and not entry.is_symlink()),
            key=lambda item: item.name,
        )
        direct_names = {entry.name for entry in release_dirs}
        expected_names = {EXPECTED_CURRENT_NAME, EXPECTED_ROLLBACK_NAME, *RELEASE_ALLOWLIST}
        if direct_names != expected_names:
            missing = sorted(expected_names - direct_names)
            unexpected = sorted(direct_names - expected_names)
            raise ValueError(f"release set changed; missing={missing}, unexpected={unexpected}")

        targets = [safe_release_target(releases / name, releases) for name in RELEASE_ALLOWLIST]
        reclaim = collective_reclaim_bytes(targets)
        if reclaim < minimum_reclaim_bytes:
            raise ValueError(
                f"collective reclaim changed: {reclaim} bytes is below required {minimum_reclaim_bytes}"
            )
        _UNREADABLE_PIDS.clear()
        if allow_unreadable_processes and process_references is _DEFAULT_PROCESS_REFERENCES:
            active = process_references(targets, allow_unreadable=True)
        else:
            active = process_references(targets)
        if active:
            raise RuntimeError(f"an active process references a target release: {active}")

        before = os.statvfs(releases).f_frsize * os.statvfs(releases).f_bavail
        # Releases created by another account (root-owned initial imports) cannot be
        # removed by the deploy user. Skip them before touching anything so a target is
        # never left half-deleted, and report the exact set that still needs root.
        deletable = [target for target in targets if os.access(target, os.W_OK | os.X_OK)]
        blocked = sorted(target.name for target in targets if target not in deletable)
        deleted = []
        for target in deletable:
            shutil.rmtree(target)
            deleted.append(target.name)

        current_after = safe_release_target(current_link, releases)
        rollback_after = safe_release_target(
            pathlib.Path((current_after / ".previous-target").read_text(encoding="utf-8").strip()),
            releases,
        )
        if current_after != current or rollback_after != rollback:
            raise RuntimeError("protected release pointers changed during cleanup")
        remaining_targets = sorted(name for name in RELEASE_ALLOWLIST if (releases / name).exists())
        if remaining_targets != blocked:
            raise RuntimeError(
                "cleanup left releases behind that the deploy user should own: "
                + str(sorted(set(remaining_targets) - set(blocked)))
            )
        after_stats = os.statvfs(releases)
        after = after_stats.f_frsize * after_stats.f_bavail
        if after < minimum_free_bytes:
            raise RuntimeError(
                f"only {after} bytes available after cleanup, below required {minimum_free_bytes}"
            )
        return {
            "schema_version": 1,
            "current_release": str(current_after),
            "rollback_release": str(rollback_after),
            "deleted_releases": deleted,
            "blocked_releases": blocked,
            "estimated_collective_reclaim_bytes": reclaim,
            "filesystem_available_before_bytes": before,
            "filesystem_available_after_bytes": after,
            "filesystem_freed_bytes": after - before,
            "filesystem_available_bytes": after,
            "filesystem_available_inodes": after_stats.f_favail,
            "unreadable_process_count": len(_UNREADABLE_PIDS),
            "unreadable_processes_tolerated": bool(allow_unreadable_processes),
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path("/var/www/eldercare"))
    parser.add_argument("--minimum-reclaim-bytes", type=int, default=EXPECTED_RECLAIM_BYTES)
    parser.add_argument(
        "--minimum-free-bytes",
        type=int,
        default=0,
        help="require this much free space afterwards, for the deploy that follows",
    )
    parser.add_argument(
        "--allow-unreadable-processes",
        action="store_true",
        help="tolerate /proc entries the deploy user cannot read; inspectable references still block",
    )
    args = parser.parse_args()
    try:
        report = cleanup_releases(
            args.root,
            minimum_reclaim_bytes=args.minimum_reclaim_bytes,
            minimum_free_bytes=args.minimum_free_bytes,
            allow_unreadable_processes=args.allow_unreadable_processes,
        )
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Release cleanup refused: {error}", file=sys.stderr)
        return 1
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
