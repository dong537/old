#!/usr/bin/env python3
"""Remove only the rollback release explicitly confirmed for the 2026-12-18 deploy."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import pathlib
import shutil
import sys


EXPECTED_CURRENT = "gha-50118515841-1-75264889164efbc2d86e2d99827e5a926461adea"
EXPECTED_CURRENT_SHA = "75264889164efbc2d86e2d99827e5a926461adea"
CONFIRMED_ROLLBACK = "gha-50071845543-1-a880664a52c9da32f920fa01871c7945f2c9d035"
CONFIRMED_ROLLBACK_SHA = "a880664a52c9da32f920fa01871c7945f2c9d035"
MINIMUM_RECLAIM_BYTES = 4_500_000_000
MINIMUM_FREE_BYTES = 16_000_000_000


def allocated_bytes(info: os.stat_result) -> int:
    blocks = getattr(info, "st_blocks", None)
    if blocks is not None:
        return blocks * 512
    return ((info.st_size + 4095) // 4096) * 4096


def entries(root: pathlib.Path):
    for directory, names, files in os.walk(root, followlinks=False):
        base = pathlib.Path(directory)
        yield base, base.lstat()
        for name in names + files:
            path = base / name
            if path.is_symlink() or path.is_file():
                yield path, path.lstat()


def reclaimable_bytes(target: pathlib.Path) -> int:
    linked_paths: dict[tuple[int, int], int] = {}
    inode_info: dict[tuple[int, int], os.stat_result] = {}
    directory_bytes = 0
    for path, info in entries(target):
        key = (info.st_dev, info.st_ino)
        if path.is_dir() or path.is_symlink():
            directory_bytes += allocated_bytes(info)
        else:
            linked_paths[key] = linked_paths.get(key, 0) + 1
            inode_info[key] = info
    return directory_bytes + sum(
        allocated_bytes(inode_info[key])
        for key, count in linked_paths.items()
        if count == inode_info[key].st_nlink
    )


def check_process_references(target: pathlib.Path) -> int:
    unreadable_pids: set[str] = set()
    proc = pathlib.Path("/proc")
    if not proc.is_dir():
        raise RuntimeError("/proc is unavailable, process-use check cannot run")
    for process in proc.iterdir():
        if not process.name.isdigit() or process.name == str(os.getpid()):
            continue
        candidates = [process / "cwd", process / "root", process / "exe"]
        try:
            candidates.extend((process / "fd").iterdir())
        except PermissionError:
            unreadable_pids.add(process.name)
        except (FileNotFoundError, OSError):
            pass
        for candidate in candidates:
            try:
                raw = os.readlink(candidate).removesuffix(" (deleted)")
                resolved = pathlib.Path(raw).resolve(strict=False)
            except PermissionError:
                unreadable_pids.add(process.name)
                continue
            except (FileNotFoundError, OSError):
                continue
            if resolved == target or target in resolved.parents:
                raise RuntimeError(
                    f"an active process references the confirmed rollback release: {process.name}"
                )
    return len(unreadable_pids)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path("/var/www/eldercare"))
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        releases = root / "releases"
        lock_path = root / ".release.lock"
        current_link = root / "current"
        if not releases.is_dir() or not lock_path.is_file() or not current_link.is_symlink():
            raise ValueError("the expected release structure is missing")

        with lock_path.open("r+") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError("another release task holds the deployment lock") from error

            current = current_link.resolve(strict=True)
            target_link = releases / CONFIRMED_ROLLBACK
            target = target_link.resolve(strict=True)
            if current.parent != releases.resolve(strict=True) or current.name != EXPECTED_CURRENT:
                raise ValueError(f"current release changed: {current.name}")
            if target.parent != releases.resolve(strict=True) or target.name != CONFIRMED_ROLLBACK:
                raise ValueError("the confirmed rollback path is not a direct release directory")
            if target_link.is_symlink() or not target.is_dir() or target == current:
                raise ValueError("the confirmed rollback path is unsafe")

            current_tree = current / "eldercare"
            target_tree = target / "eldercare"
            if (current_tree / "release.txt").read_text(encoding="utf-8").strip() != EXPECTED_CURRENT_SHA:
                raise ValueError("the current release marker changed")
            if (target_tree / "release.txt").read_text(encoding="utf-8").strip() != CONFIRMED_ROLLBACK_SHA:
                raise ValueError("the rollback release marker changed")
            previous = pathlib.Path((current / ".previous-target").read_text(encoding="utf-8").strip())
            if previous.resolve(strict=True) != target:
                raise ValueError("the current release no longer points to the confirmed rollback")
            if not os.access(current / ".previous-target", os.W_OK) or not os.access(current, os.W_OK | os.X_OK):
                raise PermissionError("the release metadata is not writable by the deploy account")

            # Fail closed if an additional release pointer was added after the audit.
            for path in (*root.iterdir(), *releases.iterdir()):
                if path.is_symlink() and path.resolve(strict=False) == target:
                    raise ValueError(f"another release pointer references the target: {path.name}")

            estimated_reclaim = reclaimable_bytes(target)
            if estimated_reclaim < MINIMUM_RECLAIM_BYTES:
                raise ValueError(f"reclaim estimate changed: {estimated_reclaim} bytes")
            unreadable_processes = check_process_references(target)

            for path, _ in entries(target):
                if path.is_dir() and not os.access(path, os.W_OK | os.X_OK):
                    raise PermissionError(f"release directory cannot be removed: {path}")
            before_stats = os.statvfs(releases)
            available_before = before_stats.f_frsize * before_stats.f_bavail

            shutil.rmtree(target)
            (current / ".previous-target").unlink()

            current_after = current_link.resolve(strict=True)
            if current_after != current:
                raise RuntimeError("the active release pointer changed during cleanup")
            if (current_tree / "release.txt").read_text(encoding="utf-8").strip() != EXPECTED_CURRENT_SHA:
                raise RuntimeError("the current site marker changed during cleanup")
            if (releases / CONFIRMED_ROLLBACK).exists():
                raise RuntimeError("the confirmed rollback release still exists")

            after_stats = os.statvfs(releases)
            available_after = after_stats.f_frsize * after_stats.f_bavail
            freed = available_after - available_before
            if freed < MINIMUM_RECLAIM_BYTES:
                raise RuntimeError(f"actual reclaimed space is below the safe threshold: {freed} bytes")
            if available_after < MINIMUM_FREE_BYTES:
                raise RuntimeError(f"only {available_after} bytes remain free after cleanup")

            json.dump(
                {
                    "current_release_preserved": str(current),
                    "deleted_rollback_release": str(target),
                    "estimated_reclaim_bytes": estimated_reclaim,
                    "filesystem_freed_bytes": freed,
                    "filesystem_available_bytes": available_after,
                    "unreadable_process_count": unreadable_processes,
                    "previous_release_pointer_removed": True,
                },
                sys.stdout,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            print()
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Confirmed rollback cleanup refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
