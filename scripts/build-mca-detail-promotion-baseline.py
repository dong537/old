"""Audit an offline incremental-detail promotion into the fixed MCA queue.

The baseline records already saved, raw-response-verified endpoint files as a
local predecessor to the first real detail batch. It is not a network batch or
a claim that the national institution inventory is complete or publishable.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
TREE_DIR = PRIVATE_ROOT / 'area-tree-20261119'
SEED_PATH = PRIVATE_ROOT / 'national-area-tree-seeds-20261119.json'
FIRST_DIR = PRIVATE_ROOT / 'national-area-first-pages-20261119'
FOLLOWUP_DIR = PRIVATE_ROOT / 'national-area-followup-pages-20261119'
LARGE_DIR = PRIVATE_ROOT / 'national-area-large-pages-20261119'
PARTIAL_DIR = PRIVATE_ROOT / 'national-incremental-details-20261119'
FINAL_DIR = PRIVATE_ROOT / 'national-observed-details-20261119'
BASELINE_NAME = 'promotion-baseline.v1.json'
INCREMENTAL = runpy.run_path(
    str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
    run_name='mca_promotion_incremental_checks')
DETAIL = INCREMENTAL['DETAIL']
FETCHER = INCREMENTAL['FETCHER']


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _paths(seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir,
           large_dir=None, descendant_seed_path=None):
    seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir = map(
        Path, (seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir))
    root = tree_dir.parent.resolve()
    paths = (seed_path, first_dir, followup_dir, partial_dir, final_dir)
    if (any(path.parent.resolve() != root for path in paths)
            or partial_dir.name != 'national-incremental-details-20261119'
            or final_dir.name != 'national-observed-details-20261119'
            or (large_dir is not None and Path(large_dir).parent.resolve() != root)
            or (descendant_seed_path is not None
                and Path(descendant_seed_path).parent.resolve() != root)):
        raise ValueError('promotion baseline paths or output isolation invalid')
    return (seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir,
            Path(large_dir) if large_dir is not None else None,
            Path(descendant_seed_path) if descendant_seed_path is not None else None)


def _network_statuses(final_dir):
    return sorted((final_dir / 'batch-runs').glob('*.status.json'))


def _audited_inputs(paths):
    (seed, tree, first, followup, partial, final, large, descendant) = paths
    partial_queue = INCREMENTAL['build_partial_queue'](seed, tree, first)
    partial_done, attested = INCREMENTAL['scan_incremental_cache'](
        partial, partial_queue)
    fixed_queue = DETAIL['build_queue'](
        seed, tree, first, followup, large_dir=large,
        descendant_seed_path=descendant)
    fixed_by_id = {item['institutionId']: item for item in fixed_queue['items']}
    for identifier in sorted(attested):
        binding = DETAIL['read_json'](partial / 'sources' / f'{identifier}.json')
        item = fixed_by_id.get(identifier)
        if item is None or not INCREMENTAL['_same_source_in_fixed_queue'](
                binding, item):
            raise ValueError(f'{identifier}: fixed queue source conflict')
    final_done = DETAIL['scan_detail_cache'](final, fixed_queue)
    return partial_queue, partial_done, attested, fixed_queue, final_done


def _attested_entries(paths, attested, partial_done, *, allow_future):
    """Compare every existing target file to its independently audited origin."""
    partial, final = paths[4:6]
    entries = []
    attributed_endpoints = set()
    for identifier in sorted(attested):
        binding = partial / 'sources' / f'{identifier}.json'
        endpoint_files = {}
        for name in FETCHER['DETAIL_PATHS']:
            relative = Path('detail-checkpoints') / identifier / f'{name}.json'
            origin, target = partial / relative, final / relative
            if origin.is_file():
                if not target.is_file():
                    raise ValueError(f'{identifier}/{name}: promoted endpoint missing')
                if origin.read_bytes() != target.read_bytes():
                    raise ValueError(f'{identifier}/{name}: promoted endpoint conflict')
                endpoint_files[name] = sha256_file(target)
                attributed_endpoints.add((identifier, name))
        detail_sha = None
        if identifier in partial_done:
            origin = partial / 'details' / f'{identifier}.json'
            target = final / 'details' / f'{identifier}.json'
            if not target.is_file() or origin.read_bytes() != target.read_bytes():
                raise ValueError(f'{identifier}: promoted detail missing or changed')
            detail_sha = sha256_file(target)
        entries.append({
            'institutionId': identifier,
            'sourceBindingSha256': sha256_file(binding),
            'endpointFiles': endpoint_files,
            'detailFileSha256': detail_sha,
        })
    if not allow_future:
        endpoint_root = final / 'detail-checkpoints'
        if endpoint_root.exists():
            for folder in endpoint_root.iterdir():
                for path in folder.iterdir():
                    if (folder.name, path.stem) not in attributed_endpoints:
                        raise ValueError(
                            f'{folder.name}/{path.stem}: unattributed final endpoint')
        detail_root = final / 'details'
        if detail_root.exists():
            for path in detail_root.iterdir():
                if path.stem not in partial_done:
                    raise ValueError(f'{path.stem}: unattributed final detail')
    return entries


def _validated_report(paths, partial_queue, partial_done, fixed_queue):
    partial = paths[4]
    report_path = partial / 'promotion-final-manifest.json'
    report = DETAIL['read_json'](report_path)
    if (report.get('schemaVersion') != 1
            or report.get('scope') != 'verified-incremental-to-fixed-detail-cache'
            or report.get('sourceInventorySha256')
            != fixed_queue['sourceInventorySha256']
            or type(report.get('partialObservedIdCount')) is not int
            or report['partialObservedIdCount'] != partial_queue['uniqueIdCount']
            or type(report.get('partialCompleteDetailCount')) is not int
            or report['partialCompleteDetailCount'] != len(partial_done)
            or type(report.get('fixedCompletedDetailCount')) is not int
            or report['fixedCompletedDetailCount'] != len(partial_done)
            or report.get('nationalComplete') is not False
            or report.get('snapshotVerified') is not False
            or report.get('publishable') is not False):
        raise ValueError('incremental promotion report differs from audited cache')
    return sha256_file(report_path)


def _candidate(paths, *, allow_future):
    (partial_queue, partial_done, attested, fixed_queue, final_done) = (
        _audited_inputs(paths))
    if not allow_future and final_done != partial_done:
        raise ValueError('unattributed final completed details')
    entries = _attested_entries(
        paths, attested, partial_done, allow_future=allow_future)
    report_sha = _validated_report(
        paths, partial_queue, partial_done, fixed_queue)
    return {
        'schemaVersion': 1,
        'scope': 'verified-incremental-detail-promotion-baseline',
        'sourceSeedSha256': fixed_queue['sourceSeedSha256'],
        'sourceFirstPageManifestSha256':
            fixed_queue['sourceFirstPageManifestSha256'],
        'sourceFollowupManifestSha256':
            fixed_queue['sourceFollowupManifestSha256'],
        'sourceLargeManifestSha256': fixed_queue['sourceLargeManifestSha256'],
        'sourceDescendantSeedSha256':
            fixed_queue.get('sourceDescendantSeedSha256'),
        'sourceInventorySha256': fixed_queue['sourceInventorySha256'],
        'uniqueIdCount': fixed_queue['uniqueIdCount'],
        'incrementalObservedIdCount': partial_queue['uniqueIdCount'],
        'completedDetailCount': len(partial_done),
        'promotionReportSha256': report_sha,
        'entries': entries,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }


def check_baseline(seed_path, tree_dir, first_dir, followup_dir, partial_dir,
                   final_dir, *, large_dir=None, descendant_seed_path=None):
    """Read-only revalidation; later real batch caches may coexist."""
    paths = _paths(seed_path, tree_dir, first_dir, followup_dir, partial_dir,
                   final_dir, large_dir, descendant_seed_path)
    path = paths[5] / BASELINE_NAME
    baseline = DETAIL['read_json'](path)
    try:
        created = datetime.fromisoformat(baseline['createdAtUtc'])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('promotion baseline creation time invalid') from error
    if created.tzinfo is None:
        raise ValueError('promotion baseline creation time lacks timezone')
    candidate = _candidate(paths, allow_future=bool(_network_statuses(paths[5])))
    expected = {**candidate, 'createdAtUtc': baseline['createdAtUtc']}
    if baseline != expected:
        raise ValueError('promotion baseline differs from audited source files')
    return baseline


def apply_baseline(seed_path, tree_dir, first_dir, followup_dir, partial_dir,
                   final_dir, *, large_dir=None, descendant_seed_path=None):
    """Promote offline, then create exactly one immutable local count anchor."""
    paths = _paths(seed_path, tree_dir, first_dir, followup_dir, partial_dir,
                   final_dir, large_dir, descendant_seed_path)
    baseline_path = paths[5] / BASELINE_NAME
    if baseline_path.exists():
        return check_baseline(*paths[:6], large_dir=paths[6],
                              descendant_seed_path=paths[7])
    if _network_statuses(paths[5]):
        raise RuntimeError('network status chain already exists without a baseline')
    # Reject unrelated target files before the existing promotion routine writes.
    _, partial_done, attested, _, final_done = _audited_inputs(paths)
    if not final_done <= partial_done:
        raise ValueError('unattributed final completed details')
    _preflight_target(paths, attested, partial_done)
    INCREMENTAL['promote_to_final'](
        *paths[:6], large_dir=paths[6], descendant_seed_path=paths[7])
    with INCREMENTAL['CONTROLLER_LOCK'](paths[1].parent / 'batch-runs'):
        with FETCHER['exclusive_run_lock'](paths[1].parent):
            if baseline_path.exists() or _network_statuses(paths[5]):
                raise RuntimeError('network status or baseline appeared during promotion')
            candidate = _candidate(paths, allow_future=False)
            baseline = {**candidate,
                        'createdAtUtc': datetime.now(timezone.utc).isoformat()}
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(baseline, ensure_ascii=False, indent=2) + '\n'
            fd = os.open(baseline_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
    return check_baseline(*paths[:6], large_dir=paths[6],
                          descendant_seed_path=paths[7])


def _preflight_target(paths, attested, partial_done):
    """Allow missing target files, but reject orphan or conflicting ones."""
    partial, final = paths[4:6]
    endpoint_root = final / 'detail-checkpoints'
    if endpoint_root.exists():
        for folder in endpoint_root.iterdir():
            for path in folder.iterdir():
                origin = partial / 'detail-checkpoints' / folder.name / path.name
                if (folder.name not in attested or not origin.is_file()
                        or origin.read_bytes() != path.read_bytes()):
                    raise ValueError(f'{folder.name}/{path.stem}: unattributed final endpoint')
    detail_root = final / 'details'
    if detail_root.exists():
        for path in detail_root.iterdir():
            origin = partial / 'details' / path.name
            if (path.stem not in partial_done or not origin.is_file()
                    or origin.read_bytes() != path.read_bytes()):
                raise ValueError(f'{path.stem}: unattributed final detail')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--apply', action='store_true')
    parser.add_argument('--official-descendants-overlay-v1', action='store_true')
    args = parser.parse_args(argv)
    descendant = (PRIVATE_ROOT / 'national-area-level4-overlay-seeds.v1.json'
                  if args.official_descendants_overlay_v1 else None)
    operation = check_baseline if args.check else apply_baseline
    result = operation(
        SEED_PATH, TREE_DIR, FIRST_DIR, FOLLOWUP_DIR, PARTIAL_DIR, FINAL_DIR,
        large_dir=LARGE_DIR, descendant_seed_path=descendant)
    print(json.dumps({
        'baselinePath': str(FINAL_DIR / BASELINE_NAME),
        'sourceInventorySha256': result['sourceInventorySha256'],
        'uniqueIdCount': result['uniqueIdCount'],
        'completedDetailCount': result['completedDetailCount'],
        'promotedSourceCount': len(result['entries']),
        'networkBatch': False, 'publishable': False,
    }, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
