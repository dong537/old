"""Collect frozen MCA detail IDs into a private, lossless, bounded raw cache.

Only --run reaches the official site. Business-field normalization, entity
matching, and publication happen later, outside this collector.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'),
                      run_name='unified_raw_core')
QUEUE = runpy.run_path(str(PROJECT / 'scripts/build-mca-unified-detail-queue-v1.py'),
                       run_name='unified_raw_queue')
ROOT = CORE['ROOT']
FLAGS = CORE['FLAGS']
RUN_ID = re.compile(r'unifieddetail-[0-9]{8}-[0-9]{4}\Z')
SNAPSHOT_ID = QUEUE['SNAPSHOT_ID']


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def guard(root, replacements, *, running=False):
    CORE['safe'](root)
    root = Path(root).resolve()
    if root == ROOT:
        require(all(value is None for value in replacements.values()),
                'production entry cannot replace collection dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents,
                'test collection root must be temporary')
        if running:
            require(all(replacements.get(name) is not None for name in
                        ('history_loader', 'transport', 'limiter_factory',
                         'lockers', 'clock', 'runtime_observer')),
                    'temporary run requires explicit offline dependencies')
    return root


def paths(root):
    return CORE['safe'](Path(root).parent / 'mca-unified-detail-raw-v1/runs')


def snapshot(root, snapshot_id):
    require(type(snapshot_id) is str and SNAPSHOT_ID.fullmatch(snapshot_id),
            'invalid unified snapshot ID')
    queue = QUEUE['verify_snapshot'](root, snapshot_id)
    receipt_path = (root / QUEUE['SNAPSHOTS_REL'] / snapshot_id / 'receipt.json')
    receipt_raw, receipt = CORE['read'](receipt_path)
    require(receipt.get('snapshotId') == snapshot_id
            and queue.get('schemaVersion') == 1
            and queue.get('scope') == 'sealed-three-lane-observed-detail-ids-only'
            and all(queue.get(key) is False for key in FLAGS)
            and type(queue.get('sourceSeedSha256')) is str
            and re.fullmatch(r'[0-9a-f]{64}', queue['sourceSeedSha256'])
            and type(queue.get('rootSnapshotReceiptSha256')) is str
            and re.fullmatch(r'[0-9a-f]{64}',
                             queue['rootSnapshotReceiptSha256']),
            'unified snapshot provenance invalid')
    items = queue['items']
    identifiers = [item.get('institutionId') for item in items]
    require(identifiers == sorted(set(identifiers))
            and all(CORE['TRANSPORT']['ID']['is_supported_id'](item)
                    for item in identifiers),
            'unified snapshot IDs invalid')
    for item in items:
        families = item.get('sourceFamilies')
        require(type(families) is list and families
                and all(type(family) is dict
                        and family.get('lane') in QUEUE['LANES']
                        and type(family.get('sourcePages')) is list
                        and family['sourcePages']
                        and all(type(page) is dict
                                for page in family['sourcePages'])
                        for family in families)
                and len({family['lane'] for family in families}) == len(families),
                'unified source families invalid')
    return queue, CORE['sha'](receipt_raw)


def historical_completed(root, queue):
    """Read previously sealed old-lane completions before spending requests."""
    legacy, new, root_queue, completed, root_receipt_sha = (
        QUEUE['load_inputs'](root, queue['rootSnapshotId']))
    require(root_receipt_sha == queue['rootSnapshotReceiptSha256']
            and legacy['sourceSeedSha256'] == queue['sourceSeedSha256']
            and new['sourceSeedSha256'] == queue['sourceSeedSha256']
            and root_queue['sourceSeedSha256'] == queue['sourceSeedSha256']
            and type(completed) is set,
            'historical completion evidence differs from snapshot')
    return completed


def mini_queue(queue, items):
    """Adapt the full source-family binding to the existing raw-item auditor."""
    return {'sourceSeedSha256': queue['sourceSeedSha256'],
            'items': [{'institutionId': item['institutionId'],
                       'sourcePages': [{
                           'sourceFamilies': item['sourceFamilies']}]}
                      for item in items]}


def _verify_run(root, run_id, *, allow_incomplete=False):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid unified detail run ID')
    folder = paths(root) / run_id
    _raw, plan = CORE['read'](folder / 'plan.json')
    _raw, status = CORE['read'](folder / 'status.json')
    require(plan.get('schemaVersion') == status.get('schemaVersion') == 1
            and plan.get('kind') == 'mca-unified-detail-raw-plan'
            and plan.get('runId') == status.get('runId') == run_id
            and type(plan.get('maxIds')) is int and 1 <= plan['maxIds'] <= 5
            and type(plan.get('maxRequests')) is int
            and 6 <= plan['maxRequests'] <= 30
            and all(plan.get(key) is False and status.get(key) is False
                    for key in FLAGS),
            'unified detail plan or status invalid')
    queue, receipt_sha = snapshot(root, plan.get('snapshotId'))
    selected = plan.get('selectedItems')
    current_by_id = {item['institutionId']: item for item in queue['items']}
    require(plan.get('snapshotReceiptSha256') == receipt_sha
            and type(selected) is list and 0 < len(selected) <= plan['maxIds']
            and selected == [current_by_id.get(item.get('institutionId'))
                             for item in selected]
            and plan.get('selectedItemsSha256')
                == CORE['sha'](CORE['canonical'](selected)),
            'frozen detail selection differs from snapshot')
    identifiers = [item['institutionId'] for item in selected]
    require(identifiers == sorted(set(identifiers)),
            'unified frozen selection ID conflict')
    completed = status.get('completedIds')
    committed = status.get('phase') in ('finished', 'waiting_capacity')
    require(type(completed) is list
            and completed == identifiers[:len(completed)]
            and ((committed and status.get('error') is None)
                 or (allow_incomplete and status.get('phase') in
                     ('running', 'blocked'))),
            'blocked or incomplete unified detail run')
    if committed:
        _raw, receipt = CORE['read'](folder / 'receipt.json')
        require(receipt.get('kind') == 'mca-unified-detail-raw-run-receipt'
                and receipt.get('runId') == run_id
                and receipt.get('filesSha256') == CORE['inventory'](folder)
                and all(receipt.get(key) is False for key in FLAGS),
                'unified run receipt inventory differs')
    else:
        require(not (folder / 'receipt.json').exists(),
                'incomplete unified detail run has a receipt')
    item_root = folder / 'items'
    names = {path.name for path in item_root.iterdir()}
    allowed = set(completed)
    if not committed and len(completed) < len(selected):
        allowed.add(identifiers[len(completed)])
    require(set(completed) <= names <= allowed
            and (not committed or names == set(completed)),
            'unified item folder inventory differs')
    by_id = {item['institutionId']: item for item in selected}
    for identifier in completed:
        _raw, source = CORE['read'](item_root / identifier / 'source.json')
        require(source.get('snapshotId') == plan['snapshotId'],
                'unified item snapshot binding differs')
    verified_slots = sum(
        CORE['verify_item'](item_root / identifier,
                            mini_queue(queue, [by_id[identifier]]), identifier)
        for identifier in completed)
    used = status.get('requestsThisRun')
    require(type(used) is int and verified_slots <= used <= plan['maxRequests']
            and (not committed or used == verified_slots),
            'unified request accounting differs')
    return {**status, 'verified': True, 'runCommitted': committed,
            'verifiedRequestSlots': verified_slots}


def inspect(root):
    completed = set()
    folder = paths(root)
    if not folder.exists():
        return completed
    for path in sorted(folder.iterdir()):
        require(path.is_dir() and not path.is_symlink()
                and RUN_ID.fullmatch(path.name),
                'unexpected unified raw cache entry')
        checked = _verify_run(root, path.name)
        additions = set(checked['completedIds'])
        require(not completed.intersection(additions),
                'duplicate completed unified detail ID')
        completed.update(additions)
    return completed


def check(root=ROOT, snapshot_id=None, *, history_loader=None, clock=None):
    root = guard(root, {'history_loader': history_loader, 'clock': clock})
    queue, _receipt_sha = snapshot(root, snapshot_id)
    historical = (history_loader or historical_completed)(root, queue)
    require(type(historical) is set, 'historical ID inventory invalid')
    own = inspect(root)
    require(not own.intersection(historical),
            'unified details duplicate historical completed IDs')
    CORE['FETCHER']['enforce_site_cooldown'](root)
    available = CORE['capacity'](root, clock)
    all_ids = {item['institutionId'] for item in queue['items']}
    completed = (historical | own) & all_ids
    return {'phase': 'ready' if available >= 6 else 'waiting_capacity',
            'snapshotId': snapshot_id, 'candidateIds': len(all_ids),
            'historicalCompletedIds': len(historical & all_ids),
            'newRawCompletedIds': len(own & all_ids),
            'pendingIds': len(all_ids - completed),
            'availableHourlySlots': available, **FLAGS}


def verify_run(root, run_id):
    root = guard(root, {})
    return _verify_run(root, run_id, allow_incomplete=True)


def run_batch(root=ROOT, *, snapshot_id, run_id, max_ids=1,
              max_requests=6, history_loader=None, transport=None,
              limiter_factory=None, lockers=None, clock=None,
              runtime_observer=None):
    replacements = {'history_loader': history_loader, 'transport': transport,
                    'limiter_factory': limiter_factory, 'lockers': lockers,
                    'clock': clock, 'runtime_observer': runtime_observer}
    root = guard(root, replacements, running=True)
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(max_ids) is int and 1 <= max_ids <= 5
            and type(max_requests) is int and 6 <= max_requests <= 30,
            'invalid bounded unified detail batch limits')
    CORE['quiet_runtime'](runtime_observer)
    stage, tree, site = lockers or (
        CORE['FETCHER']['exclusive_run_lock'], CORE['INC']['CONTROLLER_LOCK'],
        CORE['FETCHER']['exclusive_run_lock'])
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        CORE['quiet_runtime'](runtime_observer)
        queue, receipt_sha = snapshot(root, snapshot_id)
        historical = (history_loader or historical_completed)(root, queue)
        require(type(historical) is set, 'historical ID inventory invalid')
        own = inspect(root)
        require(not historical.intersection(own),
                'unified detail ID already completed by another lane')
        CORE['FETCHER']['enforce_site_cooldown'](root)
        CORE['capacity'](root, clock)
        selected = [item for item in queue['items']
                    if item['institutionId'] not in historical | own][:max_ids]
        if not selected:
            return {'phase': 'idle', 'runId': run_id, 'pendingIds': 0,
                    'requestsThisRun': 0, **FLAGS}
        folder = paths(root) / run_id
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir(exist_ok=False)
        (folder / 'items').mkdir()
        plan = {'schemaVersion': 1, 'kind': 'mca-unified-detail-raw-plan',
                'runId': run_id, 'snapshotId': snapshot_id,
                'snapshotReceiptSha256': receipt_sha,
                'selectedItems': selected,
                'selectedItemsSha256': CORE['sha'](CORE['canonical'](selected)),
                'maxIds': max_ids, 'maxRequests': max_requests, **FLAGS}
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': CORE['now'](clock).isoformat(),
                  'endedAtUtc': None, 'completedIds': [],
                  'requestsThisRun': 0, 'error': None, **FLAGS}
        try:
            CORE['write'](folder / 'plan.json', plan)
            CORE['write'](folder / 'status.json', status)
        except Exception as error:
            return CORE['persist_blocked'](root, folder, status, error,
                                           clock=clock)
        limiter = None
        target = None
        try:
            collect = transport or CORE['TRANSPORT']['bind_fetcher'](CORE['FETCHER'])
            for item in selected:
                if (max_requests - status['requestsThisRun'] < 6
                        or CORE['capacity'](root, clock) < 6):
                    status['phase'] = 'waiting_capacity'
                    break
                current, current_sha = snapshot(root, snapshot_id)
                require(current == queue and current_sha == receipt_sha,
                        'unified snapshot drift before request')
                latest = (history_loader or historical_completed)(root, queue)
                require(latest == historical,
                        'historical detail completion drift before request')
                CORE['FETCHER']['enforce_site_cooldown'](root)
                CORE['quiet_runtime'](runtime_observer)
                identifier = item['institutionId']
                target = folder / 'items' / identifier
                target.mkdir(exist_ok=False)
                started = CORE['now'](clock).isoformat()
                CORE['write'](target / 'source.json', {
                    'schemaVersion': 1, 'institutionId': identifier,
                    'sourceSeedSha256': queue['sourceSeedSha256'],
                    'snapshotId': snapshot_id,
                    'sourceFamilies': item['sourceFamilies'],
                    'attestedAtUtc': started})
                before_raw, _ledger = CORE['read'](
                    root / 'hourly-request-budget.json')
                CORE['write_raw'](target / 'ledger-before.json', before_raw)
                limiter = (limiter_factory or CORE['FETCHER']['RateLimiter'])(
                    60, 10, 6, root / 'hourly-request-budget.json')
                collect(identifier, target, limiter, 30, 1, preserve_raw=True)
                current, current_sha = snapshot(root, snapshot_id)
                require(current == queue and current_sha == receipt_sha,
                        'unified snapshot drift after request')
                after_raw, _ledger = CORE['read'](
                    root / 'hourly-request-budget.json')
                CORE['write_raw'](target / 'ledger-after.json', after_raw)
                item_receipt = {
                    'schemaVersion': 1, 'kind': 'mca-detail-item-receipt',
                    'institutionId': identifier, 'startedAtUtc': started,
                    'endedAtUtc': CORE['now'](clock).isoformat(),
                    'requestSlots': limiter.requests_started,
                    'filesSha256': CORE['inventory'](target), **FLAGS}
                used = CORE['verify_item'](
                    target, mini_queue(queue, [item]), identifier,
                    item_receipt)
                CORE['write'](target / 'receipt.json', item_receipt)
                require(CORE['verify_item'](
                    target, mini_queue(queue, [item]), identifier) == used,
                    'unified raw item read-back differs')
                status['requestsThisRun'] += used
                limiter = None
                status['completedIds'].append(identifier)
                CORE['FETCHER']['save_json'](folder / 'status.json', status)
            else:
                status['phase'] = 'finished'
        except Exception as error:
            return CORE['persist_blocked'](
                root, folder, status, error, limiter=limiter,
                target=target if limiter is not None else None, clock=clock)
        status['endedAtUtc'] = CORE['now'](clock).isoformat()
        CORE['FETCHER']['save_json'](folder / 'status.json', status)
        CORE['write'](folder / 'receipt.json', {
            'schemaVersion': 1,
            'kind': 'mca-unified-detail-raw-run-receipt',
            'runId': run_id, 'filesSha256': CORE['inventory'](folder),
            **FLAGS})
        return _verify_run(root, run_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run', action='store_true')
    parser.add_argument('--snapshot-id')
    parser.add_argument('--run-id')
    parser.add_argument('--max-ids', type=int, default=1)
    parser.add_argument('--max-requests', type=int, default=6)
    args = parser.parse_args(argv)
    try:
        if args.verify_run:
            require(args.run_id is not None and args.snapshot_id is None,
                    '--verify-run requires only --run-id')
            result = verify_run(ROOT, args.run_id)
        elif args.run:
            require(args.snapshot_id is not None and args.run_id is not None,
                    '--run requires snapshot and run IDs')
            result = run_batch(snapshot_id=args.snapshot_id, run_id=args.run_id,
                               max_ids=args.max_ids,
                               max_requests=args.max_requests)
        else:
            require(args.snapshot_id is not None and args.run_id is None,
                    '--check requires only --snapshot-id')
            result = check(ROOT, args.snapshot_id)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return 2 if result.get('phase') == 'blocked' else 0
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__, **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
