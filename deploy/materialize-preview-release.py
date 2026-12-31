#!/usr/bin/env python3
"""Stream a verified static artifact into an isolated, gzip-backed release."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
from typing import BinaryIO


CHUNK_SIZE = 1024 * 1024
MINIMUM_FREE_BYTES = 512 * 1024 * 1024
PRESERVED_HTML_FILES = {"404.html", "quanguo/cankao/index.html"}


def compress_route_file(relative_path: str) -> bool:
    return (relative_path.endswith(".html") and relative_path not in PRESERVED_HTML_FILES) or PurePosixPath(relative_path).name == "index.txt"


def validate_relative_path(value: str) -> str:
    if value.startswith("./"):
        value = value[2:]
    path = PurePosixPath(value)
    if not value or path.is_absolute() or "\\" in value or any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError(f"Unsafe artifact or manifest path: {value!r}")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"Control character in artifact or manifest path: {value!r}")
    return value


def read_manifest(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if len(line) < 68 or line[64:66] != "  ":
            raise ValueError(f"Invalid manifest line {number}: {path}")
        digest = line[:64]
        if any(character not in "0123456789abcdef" for character in digest):
            raise ValueError(f"Invalid manifest digest on line {number}: {path}")
        relative_path = validate_relative_path(line[66:])
        if relative_path in result:
            raise ValueError(f"Duplicate manifest path on line {number}: {path}")
        result[relative_path] = digest
    if not result:
        raise ValueError(f"Manifest is empty: {path}")
    return result


def physical_path_for(relative_path: str, physical_manifest: dict[str, str]) -> str:
    if relative_path in physical_manifest:
        return relative_path
    compressed_path = f"{relative_path}.gz"
    if compressed_path in physical_manifest:
        return compressed_path
    raise ValueError(f"Previous physical manifest has no entry for {relative_path}")


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def filesystem_capacity(path: Path) -> tuple[int, int | None, int]:
    """Return free bytes, free inodes when available, and allocation block size."""
    if hasattr(os, "statvfs"):
        stats = os.statvfs(path)
        return stats.f_frsize * stats.f_bavail, stats.f_favail, stats.f_frsize
    usage = shutil.disk_usage(path)
    return usage.free, None, 4096


def stream_to_stage(source: BinaryIO, destination: Path, compress: bool) -> tuple[str, int]:
    source_digest = hashlib.sha256()
    destination.parent.mkdir(parents=True, exist_ok=True)
    free_bytes, free_inodes, _ = filesystem_capacity(destination.parent)
    if free_bytes < MINIMUM_FREE_BYTES + 1024 * 1024:
        raise ValueError(
            "Not enough free space before staging a changed file: "
            f"available={free_bytes}, reserve={MINIMUM_FREE_BYTES}"
        )
    if free_inodes is not None and free_inodes < 1025:
        raise ValueError(f"Not enough free inodes before staging a changed file: {free_inodes}")
    with destination.open("xb") as raw_output:
        output = gzip.GzipFile(filename="", mode="wb", compresslevel=6, fileobj=raw_output, mtime=0) if compress else raw_output
        try:
            for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
                free_bytes, free_inodes, _ = filesystem_capacity(destination.parent)
                worst_case_output = len(chunk) + len(chunk) // 500 + 256 if compress else len(chunk)
                if free_bytes < MINIMUM_FREE_BYTES + worst_case_output:
                    raise ValueError(
                        "Staging stopped before consuming the reserved free space: "
                        f"available={free_bytes}, next_chunk={worst_case_output}, "
                        f"reserve={MINIMUM_FREE_BYTES}"
                    )
                if free_inodes is not None and free_inodes < 1025:
                    raise ValueError(f"Staging stopped before consuming the inode reserve: {free_inodes}")
                source_digest.update(chunk)
                output.write(chunk)
        finally:
            if compress:
                output.close()
    return source_digest.hexdigest(), destination.stat().st_size


def remove_empty_directories(root: Path) -> None:
    for directory, _, _ in os.walk(root, topdown=False, followlinks=False):
        path = Path(directory)
        if path != root:
            try:
                path.rmdir()
            except OSError:
                pass


def materialize(
    archive: Path,
    source_manifest_path: Path,
    previous_source_manifest_path: Path,
    previous_physical_manifest_path: Path,
    release_tree: Path,
    stage_root: Path,
    physical_manifest_path: Path,
    committed_source_manifest_path: Path,
) -> dict[str, int]:
    source_manifest = read_manifest(source_manifest_path)
    previous_source = read_manifest(previous_source_manifest_path)
    previous_physical = read_manifest(previous_physical_manifest_path)

    previous_physical_by_logical = {
        relative: physical_path_for(relative, previous_physical)
        for relative in previous_source
    }
    current_physical = {
        relative: f"{relative}.gz" if compress_route_file(relative) else relative
        for relative in source_manifest
    }
    changed = {
        relative for relative, digest in source_manifest.items()
        if previous_source.get(relative) != digest or previous_physical_by_logical.get(relative) != current_physical[relative]
    }
    removed = set(previous_source) - set(source_manifest)
    if not release_tree.is_dir() or release_tree.is_symlink():
        raise ValueError("Prepared release tree is missing or unsafe")
    stage_root.mkdir(parents=True, exist_ok=True)
    if os.stat(release_tree).st_dev != os.stat(stage_root).st_dev:
        raise ValueError("Artifact staging and release tree must share a filesystem")

    for path in stage_root.iterdir():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    seen: set[str] = set()
    staged_digests: dict[str, str] = {}
    allocated_bytes = 0
    _, _, filesystem_block_size = filesystem_capacity(release_tree)
    process = subprocess.Popen(["zstd", "--decompress", "--stdout", str(archive)], stdout=subprocess.PIPE)
    assert process.stdout is not None
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as tar:
            for member in tar:
                if member.isdir():
                    if member.name not in {".", "./"}:
                        validate_relative_path(member.name.rstrip("/"))
                    continue
                relative_path = validate_relative_path(member.name)
                if not member.isfile() or relative_path not in source_manifest or relative_path in seen:
                    raise ValueError(f"Unexpected, duplicate or non-regular archive member: {relative_path}")
                seen.add(relative_path)
                content = tar.extractfile(member)
                if content is None:
                    raise ValueError(f"Could not read archive member: {relative_path}")
                if relative_path not in changed:
                    digest = hashlib.sha256()
                    for chunk in iter(lambda: content.read(CHUNK_SIZE), b""):
                        digest.update(chunk)
                    if digest.hexdigest() != source_manifest[relative_path]:
                        raise ValueError(f"Source manifest digest mismatch: {relative_path}")
                    continue

                physical_path = current_physical[relative_path]
                staged_path = stage_root / physical_path
                source_digest, _ = stream_to_stage(content, staged_path, physical_path.endswith(".gz"))
                if source_digest != source_manifest[relative_path]:
                    raise ValueError(f"Source manifest digest mismatch: {relative_path}")
                staged_digests[relative_path] = hash_file(staged_path)
                staged_size = staged_path.stat().st_size
                allocated_bytes += ((staged_size + filesystem_block_size - 1) // filesystem_block_size) * filesystem_block_size
    finally:
        process.stdout.close()

    return_code = process.wait()
    if return_code != 0:
        raise ValueError(f"Could not decompress the static archive with zstd (exit {return_code})")
    if seen != set(source_manifest):
        missing = len(set(source_manifest) - seen)
        raise ValueError(f"Static archive is missing {missing} manifest member(s)")

    free_bytes, free_inodes, _ = filesystem_capacity(release_tree)
    if free_bytes < MINIMUM_FREE_BYTES or (free_inodes is not None and free_inodes < 1024):
        raise ValueError(
            "Not enough release filesystem capacity after staging: "
            f"available={free_bytes}, required={MINIMUM_FREE_BYTES}, "
            f"available_inodes={free_inodes if free_inodes is not None else 'not reported'}"
        )

    previous_paths = dict(previous_physical_by_logical)
    for relative_path in removed | changed:
        old_physical_path = previous_paths.get(relative_path)
        if old_physical_path is not None:
            old_file = release_tree / old_physical_path
            if old_file.is_symlink() or not old_file.is_file():
                raise ValueError(f"Previous release file is missing or unsafe: {old_physical_path}")
            old_file.unlink()

    for relative_path in changed:
        staged_path = stage_root / current_physical[relative_path]
        release_path = release_tree / current_physical[relative_path]
        release_path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staged_path, release_path)

    remove_empty_directories(release_tree)

    physical_entries: list[tuple[str, str]] = []
    for relative_path, source_digest in source_manifest.items():
        physical_path = current_physical[relative_path]
        if relative_path in changed:
            physical_digest = staged_digests[relative_path]
        else:
            if previous_source.get(relative_path) != source_digest:
                raise ValueError(f"Changed source file was not staged: {relative_path}")
            physical_digest = previous_physical[previous_physical_by_logical[relative_path]]
        physical_entries.append((physical_path, physical_digest))

    with physical_manifest_path.open("w", encoding="utf-8", newline="\n") as output:
        for relative_path, digest in sorted(physical_entries, key=lambda item: item[0].encode("utf-8")):
            output.write(f"{digest}  ./{relative_path}\n")
    committed_source_manifest_path.write_bytes(source_manifest_path.read_bytes())

    return {
        "changed_logical_files": len(changed),
        "removed_logical_files": len(removed),
        "unchanged_logical_files": len(source_manifest) - len(changed),
        "staged_allocated_bytes": allocated_bytes,
        "available_inodes_after_staging": free_inodes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--previous-source-manifest", type=Path, required=True)
    parser.add_argument("--previous-physical-manifest", type=Path, required=True)
    parser.add_argument("--release-tree", type=Path, required=True)
    parser.add_argument("--stage-root", type=Path, required=True)
    parser.add_argument("--physical-manifest", type=Path, required=True)
    parser.add_argument("--committed-source-manifest", type=Path, required=True)
    args = parser.parse_args()

    try:
        summary = materialize(
            archive=args.archive,
            source_manifest_path=args.source_manifest,
            previous_source_manifest_path=args.previous_source_manifest,
            previous_physical_manifest_path=args.previous_physical_manifest,
            release_tree=args.release_tree,
            stage_root=args.stage_root,
            physical_manifest_path=args.physical_manifest,
            committed_source_manifest_path=args.committed_source_manifest,
        )
    except (OSError, tarfile.TarError, ValueError) as error:
        parser.error(str(error))

    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
