"""Collect private dual-endpoint details for IDs in audited *partial* MCA list pages.

This is a bounded, manually invoked bridge while the nationwide list is still
growing. It shares the MCA controller/site locks and hourly ledger. It never
claims national completeness and never writes to the fixed final detail queue.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import shutil


PROJECT = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
TREE_DIR = PRIVATE_ROOT / 'area-tree-20261119'
SEED_PATH = PRIVATE_ROOT / 'national-area-tree-seeds-20261119.json'
FIRST_DIR = PRIVATE_ROOT / 'national-area-first-pages-20261119'
OUTPUT_DIR = PRIVATE_ROOT / 'national-incremental-details-20261119'
FINAL_DIR = PRIVATE_ROOT / 'national-observed-details-20261119'
FOLLOWUP_DIR = PRIVATE_ROOT / 'national-area-followup-pages-20261119'
LARGE_DIR = PRIVATE_ROOT / 'national-area-large-pages-20261119'
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_incremental_first_page_source')
DETAIL = runpy.run_path(str(PROJECT / 'scripts/collect-mca-observed-details.py'),
                        run_name='mca_incremental_detail_checks')
FETCHER = DETAIL['FETCHER']
CONTROLLER_LOCK = DETAIL['CONTROLLER_LOCK']
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}\Z')


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return DETAIL['read_json'](path)


def build_partial_queue(seed_path, tree_dir, first_dir):
    """Verify the growing first-page manifest exactly, then retain observed IDs."""
    seed_path, tree_dir, first_dir = map(Path, (seed_path, tree_dir, first_dir))
    if (seed_path.parent.resolve() != tree_dir.parent.resolve()
            or first_dir.parent.resolve() != tree_dir.parent.resolve()):
        raise ValueError('partial queue inputs must share the private root')
    seed_doc, seed_sha = FIRST['load_verified_seeds'](seed_path, tree_dir)
    manifest_path = first_dir / 'manifest.json'
    manifest_bytes = manifest_path.read_bytes()
    manifest = read_json(manifest_path)
    observations = FIRST['scan_cache'](first_dir, seed_doc['seeds'], seed_sha)
    expected = FIRST['progress_document'](
        seed_path, seed_sha, seed_doc['seeds'], observations)
    expected.pop('auditedAtUtc')
    manifest.pop('auditedAtUtc', None)
    if manifest != expected or not observations:
        raise ValueError('partial first-page manifest differs from verified cache')

    items = {}
    row_count = 0
    for seed in seed_doc['seeds']:
        code = seed['sbcode']
        observation = observations.get(code)
        if observation is None:
            continue
        path = first_dir / f'area-{code}' / 'pages/00001.json'
        wrapper = read_json(path)
        source = {
            'areaCode': code, 'pageNumber': 1, 'pagePath': str(path),
            'storedFileSha256': observation['storedFileSha256'],
            'sourceResponseSha256': observation['sourceResponseSha256'],
            'fetchedAtUtc': observation['fetchedAtUtc'],
        }
        for row in wrapper['response']['data']['records']:
            identifier = row['axbe0001']
            if not DETAIL['IDENTIFIER'].fullmatch(identifier):
                raise ValueError(f'{code}: unsafe or unsupported institution ID')
            row_count += 1
            item = items.setdefault(identifier, {
                'institutionId': identifier, 'sourcePages': [],
                'listCoverageVerified': False,
            })
            item['sourcePages'].append(source)
    ordered = [items[key] for key in sorted(items)]
    inventory = json.dumps(ordered, ensure_ascii=False, sort_keys=True,
                           separators=(',', ':')).encode('utf-8')
    return {
        'schemaVersion': 1, 'scope': 'partial-first-page-observed-ids-only',
        'sourceSeedSha256': seed_sha,
        'sourceFirstPageManifestSha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'sourceInventorySha256': hashlib.sha256(inventory).hexdigest(),
        'seedCount': seed_doc['seedCount'],
        'completedAreaCount': len(observations),
        'pendingAreaCount': seed_doc['seedCount'] - len(observations),
        'sourceObservationCount': row_count, 'uniqueIdCount': len(ordered),
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False, 'items': ordered,
    }


def _source_binding(queue, item):
    source = item['sourcePages'][0]
    return {
        'schemaVersion': 1, 'institutionId': item['institutionId'],
        'sourceSeedSha256': queue['sourceSeedSha256'],
        'firstPageManifestSha256': queue['sourceFirstPageManifestSha256'],
        **source, 'attestedAtUtc': now_utc(),
    }


def scan_incremental_cache(output_dir, queue):
    """Reject every unknown or altered source/detail before any HTTP request."""
    output_dir = Path(output_dir)
    by_id = {item['institutionId']: item for item in queue['items']}
    source_dir = output_dir / 'sources'
    attested = set()
    if source_dir.exists():
        for path in source_dir.iterdir():
            if not path.is_file() or path.suffix != '.json' or path.stem not in by_id:
                raise ValueError(f'{path.name}: unknown source binding')
            binding = read_json(path)
            identifier = path.stem
            if (binding.get('schemaVersion') != 1
                    or binding.get('institutionId') != identifier
                    or binding.get('sourceSeedSha256') != queue['sourceSeedSha256']
                    or binding.get('pageNumber') != 1
                    or not re.fullmatch(r'[0-9a-f]{64}',
                                        str(binding.get('firstPageManifestSha256', '')))):
                raise ValueError(f'{identifier}: source binding metadata invalid')
            try:
                attested_at = datetime.fromisoformat(binding['attestedAtUtc'])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f'{identifier}: source binding time invalid') from error
            if attested_at.tzinfo is None:
                raise ValueError(f'{identifier}: source binding time lacks timezone')
            matched = any(all(binding.get(field) == source[field] for field in (
                'areaCode', 'pageNumber', 'pagePath', 'storedFileSha256',
                'sourceResponseSha256', 'fetchedAtUtc'))
                for source in by_id[identifier]['sourcePages'])
            if not matched:
                raise ValueError(f'{identifier}: source binding no longer matches list')
            attested.add(identifier)
    completed = DETAIL['scan_detail_cache'](output_dir, queue)
    checkpoint_dir = output_dir / 'detail-checkpoints'
    if checkpoint_dir.exists():
        for folder in checkpoint_dir.iterdir():
            if folder.name not in attested:
                raise ValueError(f'{folder.name}: detail checkpoint lacks source binding')
    if not completed <= attested:
        raise ValueError('completed detail lacks source binding')
    return completed, attested


def run_batch(seed_path, tree_dir, first_dir, output_dir, run_id, *,
              max_ids=1, max_requests=6, interval=60, jitter=10, timeout=30):
    """A bounded serial batch; source growth is allowed only between batches."""
    if (not RUN_ID.fullmatch(run_id) or not 1 <= max_ids <= 12
            or not 1 <= max_requests <= 30
            or not math.isfinite(interval) or interval < 60
            or not math.isfinite(jitter) or jitter < 0
            or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError('invalid bounded incremental detail settings')
    seed_path, tree_dir, first_dir, output_dir = map(
        Path, (seed_path, tree_dir, first_dir, output_dir))
    if (seed_path.parent.resolve() != tree_dir.parent.resolve()
            or first_dir.parent.resolve() != tree_dir.parent.resolve()
            or output_dir.parent.resolve() != tree_dir.parent.resolve()
            or output_dir.name != 'national-incremental-details-20261119'):
        raise ValueError('incremental detail paths or output isolation invalid')
    status_path = output_dir / 'batch-runs' / f'{run_id}.status.json'
    status = {
        'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
        'startedAtUtc': now_utc(), 'endedAtUtc': None,
        'sourceInventorySha256': None, 'uniqueIdCount': None,
        'completedDetailCount': 0, 'newlySavedDetails': 0,
        'requestsThisRun': 0, 'requestBudgetReached': False,
        'rateLimited': False, 'nationalComplete': False,
        'snapshotVerified': False, 'publishable': False,
        'exitCode': None, 'error': None,
    }
    DETAIL['write_status'](status_path, status, exclusive=True)
    limiter = None
    queue = None
    completed = set()
    failure = None
    budget_stop = False
    try:
        with CONTROLLER_LOCK(tree_dir.parent / 'batch-runs'):
            with FETCHER['exclusive_run_lock'](tree_dir.parent):
                FETCHER['enforce_site_cooldown'](tree_dir.parent)
                FIRST['require_hourly_ledger'](tree_dir.parent)
                queue = build_partial_queue(seed_path, tree_dir, first_dir)
                status['sourceInventorySha256'] = queue['sourceInventorySha256']
                status['uniqueIdCount'] = queue['uniqueIdCount']
                completed, attested = scan_incremental_cache(output_dir, queue)
                status['completedDetailCount'] = len(completed)
                prior_path = output_dir / 'manifest.json'
                if prior_path.exists():
                    prior = read_json(prior_path)
                    if (prior.get('schemaVersion') != 1
                            or prior.get('scope') != queue['scope']
                            or prior.get('sourceSeedSha256')
                            != queue['sourceSeedSha256']
                            or prior.get('nationalComplete') is not False
                            or prior.get('snapshotVerified') is not False
                            or prior.get('publishable') is not False
                            or not re.fullmatch(r'[0-9a-f]{64}',
                                                str(prior.get('sourceInventorySha256', '')))
                            or not re.fullmatch(r'[0-9a-f]{64}', str(
                                prior.get('sourceFirstPageManifestSha256', '')))
                            or type(prior.get('completedAreaCount')) is not int
                            or not 0 <= prior['completedAreaCount']
                            <= queue['completedAreaCount']
                            or type(prior.get('pendingAreaCount')) is not int
                            or prior['pendingAreaCount'] !=
                            queue['seedCount'] - prior['completedAreaCount']
                            or type(prior.get('uniqueIdCount')) is not int
                            or not 0 <= prior['uniqueIdCount']
                            <= queue['uniqueIdCount']
                            or type(prior.get('completedDetailCount')) is not int
                            or not 0 <= prior['completedDetailCount'] <= len(completed)
                            or prior.get('detailsCompleteForCurrentPartialObservation')
                            is not (prior['completedDetailCount']
                                    == prior['uniqueIdCount'])
                            or (prior['completedAreaCount']
                                == queue['completedAreaCount'] and
                                (prior['sourceInventorySha256']
                                 != queue['sourceInventorySha256']))):
                        raise ValueError('incremental detail manifest or cache differs')
                limiter = FETCHER['RateLimiter'](
                    interval, jitter, max_requests,
                    tree_dir.parent / 'hourly-request-budget.json')
                for item in queue['items']:
                    identifier = item['institutionId']
                    if identifier in completed:
                        continue
                    if status['newlySavedDetails'] >= max_ids or limiter.exhausted.is_set():
                        break
                    if identifier not in attested:
                        FETCHER['save_json'](
                            output_dir / 'sources' / f'{identifier}.json',
                            _source_binding(queue, item))
                        attested.add(identifier)
                    DETAIL['write_status'](status_path, status)
                    try:
                        FETCHER['collect_detail'](
                            identifier, output_dir, limiter, timeout, 1,
                            preserve_raw=True)
                    except FETCHER['BudgetExhausted']:
                        budget_stop = True
                        break
                    completed, attested = scan_incremental_cache(output_dir, queue)
                    status['completedDetailCount'] = len(completed)
                    status['newlySavedDetails'] += 1
                    status['requestsThisRun'] = limiter.requests_started
                    DETAIL['write_status'](status_path, status)
                FETCHER['save_json'](output_dir / 'manifest.json', {
                    'schemaVersion': 1, 'scope': queue['scope'],
                    'sourceSeedSha256': queue['sourceSeedSha256'],
                    'sourceInventorySha256': queue['sourceInventorySha256'],
                    'sourceFirstPageManifestSha256':
                        queue['sourceFirstPageManifestSha256'],
                    'completedAreaCount': queue['completedAreaCount'],
                    'pendingAreaCount': queue['pendingAreaCount'],
                    'uniqueIdCount': queue['uniqueIdCount'],
                    'completedDetailCount': len(completed),
                    'detailsCompleteForCurrentPartialObservation':
                        len(completed) == queue['uniqueIdCount'],
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False, 'auditedAtUtc': now_utc(),
                })
    except (FETCHER['FetchError'], RuntimeError, ValueError, OSError,
            TypeError) as error:
        failure = f'{type(error).__name__}: {error}'
    finally:
        if limiter is not None and limiter.blocked.is_set():
            FETCHER['save_json'](tree_dir.parent / 'rate-limit.json', {
                'reason': limiter.block_reason, 'detectedAtUtc': now_utc(),
                'cooldownUntilUtc': limiter.cooldown_until_utc,
            })
        complete = queue is not None and len(completed) == queue['uniqueIdCount']
        status.update({
            'phase': 'finished', 'endedAtUtc': now_utc(),
            'requestsThisRun': limiter.requests_started if limiter else 0,
            'requestBudgetReached': (limiter.exhausted.is_set() if limiter else False)
                                    or budget_stop,
            'rateLimited': limiter.blocked.is_set() if limiter else False,
            'completedDetailCount': len(completed),
            'exitCode': 2 if failure else 0 if complete else 1,
            'error': failure,
        })
        DETAIL['write_status'](status_path, status)
    return status


def _same_source_in_fixed_queue(binding, item):
    return any(
        (source['areaCode'] == binding['areaCode']
         and source['pageNumber'] == binding['pageNumber'] == 1
         and source['pagePath'] == binding['pagePath']
         and source['storedFileSha256'] == binding['storedFileSha256']
         and source['responseSha256'] == binding['sourceResponseSha256']
         and source['fetchedAtUtc'] == binding['fetchedAtUtc'])
        for source in item['sourcePages'])


def _copy_verified_file(source, destination):
    """Copy already audited JSON bytes without modifying the endpoint wrapper."""
    if destination.exists():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + '.tmp')
    if temporary.exists():
        raise ValueError(f'{destination.name}: stale promotion temporary file')
    shutil.copyfile(source, temporary)
    os.chmod(temporary, 0o600)
    os.replace(temporary, destination)
    return True


def promote_to_final(seed_path, tree_dir, first_dir, followup_dir,
                     partial_dir, final_dir, *, large_dir=None,
                     descendant_seed_path=None):
    """Offline, lock-protected import of raw checkpoints into the fixed queue.

    All source, endpoint and destination conflicts are checked before writes.
    Incomplete one-endpoint checkpoints are copied too, avoiding a duplicate
    request after an earlier budget stop. No request is sent by this function.
    """
    seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir = map(
        Path, (seed_path, tree_dir, first_dir, followup_dir, partial_dir, final_dir))
    if (any(path.parent.resolve() != tree_dir.parent.resolve() for path in
            (seed_path, first_dir, followup_dir, partial_dir, final_dir))
            or partial_dir.name != 'national-incremental-details-20261119'
            or final_dir.name != 'national-observed-details-20261119'):
        raise ValueError('promotion paths or detail output isolation invalid')
    with CONTROLLER_LOCK(tree_dir.parent / 'batch-runs'):
        with FETCHER['exclusive_run_lock'](tree_dir.parent):
            partial_queue = build_partial_queue(seed_path, tree_dir, first_dir)
            partial_done, attested = scan_incremental_cache(
                partial_dir, partial_queue)
            fixed_queue = DETAIL['build_queue'](
                seed_path, tree_dir, first_dir, followup_dir,
                large_dir=large_dir, descendant_seed_path=descendant_seed_path)
            fixed_by_id = {item['institutionId']: item for item in fixed_queue['items']}
            fixed_manifest_path = final_dir / 'manifest.json'
            if fixed_manifest_path.exists():
                prior = read_json(fixed_manifest_path)
                if (prior.get('sourceInventorySha256')
                        != fixed_queue['sourceInventorySha256']
                        or prior.get('sourceSeedSha256')
                        != fixed_queue['sourceSeedSha256']
                        or prior.get('sourceFirstPageManifestSha256')
                        != fixed_queue['sourceFirstPageManifestSha256']
                        or prior.get('sourceFollowupManifestSha256')
                        != fixed_queue['sourceFollowupManifestSha256']
                        or prior.get('sourceLargeManifestSha256')
                        != fixed_queue['sourceLargeManifestSha256']
                        or prior.get('sourceDescendantSeedSha256')
                        != fixed_queue.get('sourceDescendantSeedSha256')):
                    raise ValueError('fixed detail manifest conflicts with current queue')
            DETAIL['scan_detail_cache'](final_dir, fixed_queue)

            # Read and compare every candidate before writing any file.
            planned = []
            for identifier in sorted(attested):
                final_item = fixed_by_id.get(identifier)
                binding = read_json(partial_dir / 'sources' / f'{identifier}.json')
                if final_item is None or not _same_source_in_fixed_queue(
                        binding, final_item):
                    raise ValueError(f'{identifier}: fixed queue source conflict')
                for name in FETCHER['DETAIL_PATHS']:
                    relative = Path('detail-checkpoints') / identifier / f'{name}.json'
                    source = partial_dir / relative
                    if not source.exists():
                        continue
                    destination = final_dir / relative
                    if destination.exists() and read_json(source) != read_json(destination):
                        raise ValueError(f'{identifier}/{name}: endpoint conflict')
                    planned.append((source, destination))
                if identifier in partial_done:
                    relative = Path('details') / f'{identifier}.json'
                    source = partial_dir / relative
                    destination = final_dir / relative
                    if destination.exists():
                        existing = read_json(destination)
                        incoming = read_json(source)
                        if (existing.get('institutionId') != identifier
                                or existing.get('endpoints') != incoming.get('endpoints')):
                            raise ValueError(f'{identifier}: completed detail conflict')
                    planned.append((source, destination))

            copied = [destination for source, destination in planned
                      if _copy_verified_file(source, destination)]
            final_done = DETAIL['scan_detail_cache'](final_dir, fixed_queue)
            if not partial_done <= final_done:
                raise ValueError('fixed queue missing a promoted complete detail')
            report = {
                'schemaVersion': 1,
                'scope': 'verified-incremental-to-fixed-detail-cache',
                'sourceInventorySha256': fixed_queue['sourceInventorySha256'],
                'partialObservedIdCount': partial_queue['uniqueIdCount'],
                'partialCompleteDetailCount': len(partial_done),
                'newlyPromotedCount': sum(path.parent.name == 'details'
                                          for path in copied),
                'newlyPromotedCheckpointCount': sum(
                    path.parent.name != 'details' for path in copied),
                'fixedCompletedDetailCount': len(final_done),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'auditedAtUtc': now_utc(),
            }
            FETCHER['save_json'](partial_dir / 'promotion-final-manifest.json', report)
            return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run-id')
    action.add_argument('--promote-to-final', action='store_true')
    parser.add_argument('--max-ids', type=int, default=1)
    parser.add_argument('--max-requests', type=int, default=6)
    parser.add_argument('--interval', type=float, default=60)
    parser.add_argument('--jitter', type=float, default=10)
    parser.add_argument('--timeout', type=float, default=30)
    parser.add_argument('--official-descendants-overlay-v1', action='store_true')
    args = parser.parse_args(argv)
    if args.promote_to_final:
        report = promote_to_final(
            SEED_PATH, TREE_DIR, FIRST_DIR, FOLLOWUP_DIR, OUTPUT_DIR, FINAL_DIR,
            large_dir=LARGE_DIR,
            descendant_seed_path=(PRIVATE_ROOT /
                'national-area-level4-overlay-seeds.v1.json'
                if args.official_descendants_overlay_v1 else None))
        print(json.dumps(report, ensure_ascii=False), flush=True)
        return 0
    status = run_batch(SEED_PATH, TREE_DIR, FIRST_DIR, OUTPUT_DIR, args.run_id,
                       max_ids=args.max_ids, max_requests=args.max_requests,
                       interval=args.interval, jitter=args.jitter,
                       timeout=args.timeout)
    print(json.dumps(status, ensure_ascii=False), flush=True)
    return status['exitCode']


if __name__ == '__main__':
    raise SystemExit(main())
