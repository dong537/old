#!/usr/bin/env python3
"""Read-only inventory and hardlink-aware reclaim estimate for eldercare releases."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from collections import defaultdict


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


def release_stats(release: pathlib.Path) -> tuple[dict, dict]:
    inodes = {}
    immediate = 0
    apparent = 0
    paths = 0
    for path, info in iter_entries(release):
        key = (info.st_dev, info.st_ino)
        paths += 1
        apparent += info.st_size
        inodes.setdefault(key, info)
        if path.is_dir() or path.is_symlink() or info.st_nlink == 1:
            immediate += allocated_bytes(info)
    return (
        {
            "path_count": paths,
            "inode_count": len(inodes),
            "apparent_bytes": apparent,
            "allocated_bytes": sum(allocated_bytes(info) for info in inodes.values()),
            "immediate_reclaim_bytes": immediate,
        },
        inodes,
    )


def safe_release_target(path: pathlib.Path, releases: pathlib.Path) -> pathlib.Path:
    target = path.resolve(strict=True)
    if target.parent != releases.resolve(strict=True) or not target.is_dir():
        raise ValueError(f"{path} points outside the direct releases directory")
    return target


def read_short(path: pathlib.Path) -> str | None:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None
    return value if len(value) <= 512 else None


def build_report(root: pathlib.Path) -> dict:
    releases = root / "releases"
    current_link = root / "current"
    if not releases.is_dir() or not current_link.is_symlink():
        raise ValueError("release root or current symlink is missing")
    current = safe_release_target(current_link, releases)

    rollback = None
    rollback_raw = read_short(current / ".previous-target")
    warnings = []
    if rollback_raw:
        try:
            rollback = safe_release_target(pathlib.Path(rollback_raw), releases)
        except (OSError, ValueError) as error:
            warnings.append(f"unsafe rollback target: {error}")
    else:
        warnings.append("current release has no readable .previous-target")

    release_dirs = sorted(
        (entry for entry in releases.iterdir() if entry.is_dir() and not entry.is_symlink()),
        key=lambda item: item.name,
    )
    protected = {current}
    if rollback is not None:
        protected.add(rollback)
    deletable = [release for release in release_dirs if release not in protected]

    rows = []
    inode_maps = {}
    for release in release_dirs:
        stats, inode_map = release_stats(release)
        inode_maps[release] = inode_map
        if release == current:
            status = "current"
        elif rollback is not None and release == rollback:
            status = "rollback"
        elif (release / ".activation-attempted").exists():
            status = "history"
        else:
            status = "candidate-or-legacy"
        manifest = release / "eldercare.manifest.sha256"
        manifest_lines = None
        if manifest.is_file():
            with manifest.open("rb") as handle:
                manifest_lines = sum(1 for _ in handle)
        rows.append(
            {
                "name": release.name,
                "path": str(release),
                "status": status,
                "release_commit": read_short(release / "eldercare" / "release.txt"),
                "manifest_files": manifest_lines,
                **stats,
            }
        )

    candidate_links = defaultdict(int)
    candidate_info = {}
    directory_and_symlink_bytes = 0
    for release in deletable:
        for path, info in iter_entries(release):
            key = (info.st_dev, info.st_ino)
            if path.is_dir() or path.is_symlink():
                directory_and_symlink_bytes += allocated_bytes(info)
            else:
                candidate_links[key] += 1
                candidate_info[key] = info
    collective = directory_and_symlink_bytes + sum(
        allocated_bytes(candidate_info[key])
        for key, count in candidate_links.items()
        if count == candidate_info[key].st_nlink
    )

    disk = os.statvfs(releases)
    return {
        "schema_version": 1,
        "root": str(root),
        "current_release": str(current),
        "rollback_release": str(rollback) if rollback is not None else None,
        "rollback_verified": rollback is not None,
        "filesystem_total_bytes": disk.f_frsize * disk.f_blocks,
        "filesystem_available_bytes": disk.f_frsize * disk.f_bavail,
        "filesystem_available_inodes": disk.f_favail,
        "releases": rows,
        "deletable_releases": [release.name for release in deletable] if rollback is not None else [],
        "collective_reclaim_bytes": collective if rollback is not None else 0,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path("/var/www/eldercare"))
    args = parser.parse_args()
    try:
        report = build_report(args.root.resolve(strict=True))
    except (OSError, ValueError) as error:
        print(f"Storage audit failed: {error}", file=sys.stderr)
        return 1
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
