"""Serially collect a frozen unified MCA detail queue into the private raw cache.

Only --run can reach the official site. The bounded child collector retains the
shared rolling-hour budget, signed transport, cooldown and stage/tree/site locks.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import runpy
import time


PROJECT = Path(__file__).resolve().parents[1]
RAW = runpy.run_path(
    str(PROJECT / 'scripts/run-mca-unified-detail-collection-v1.py'),
    run_name='unified_detail_auto_raw')
CORE = RAW['CORE']
ROOT = RAW['ROOT']
FLAGS = RAW['FLAGS']
PREFIX = re.compile(r'unifieddetail-[0-9]{8}\Z')


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def resume_state(root, snapshot_id, prefix, max_batches):
    """Trust only a contiguous chain of committed, snapshot-bound child runs."""
    root = RAW['guard'](root, {})
    require(type(prefix) is str and PREFIX.fullmatch(prefix),
            'invalid unified auto batch prefix')
    require(type(max_batches) is int and 1 <= max_batches <= 9999,
            'invalid unified auto batch ceiling')
    RAW['snapshot'](root, snapshot_id)
    runs = RAW['paths'](root)
    indexed = {}
    if runs.exists():
        for path in runs.iterdir():
            if not path.name.startswith(prefix + '-'):
                continue
            match = re.fullmatch(re.escape(prefix) + r'-([0-9]{4})', path.name)
            require(path.is_dir() and not path.is_symlink() and match is not None,
                    'unexpected unified auto batch entry')
            number = int(match.group(1))
            require(number >= 1 and number not in indexed,
                    'duplicate or zero unified auto batch number')
            indexed[number] = path
    require(sorted(indexed) == list(range(1, len(indexed) + 1)),
            'unified auto batch sequence has a gap')
    require(len(indexed) <= max_batches,
            'existing unified auto batches exceed configured ceiling')
    totals = {'snapshotId': snapshot_id, 'batchPrefix': prefix,
              'completedBatches': 0, 'nextBatch': 1,
              'newRawCompletedIds': 0, 'requestSlots': 0, **FLAGS}
    seen = set()
    for number, folder in sorted(indexed.items()):
        run_id = f'{prefix}-{number:04d}'
        verified = RAW['verify_run'](root, run_id)
        _raw, plan = CORE['read'](folder / 'plan.json')
        require(plan.get('snapshotId') == snapshot_id
                and verified.get('runCommitted') is True
                and verified.get('phase') in ('finished', 'waiting_capacity')
                and all(verified.get(flag) is False for flag in FLAGS),
                'unified auto child is incomplete or bound to another snapshot')
        ids = verified['completedIds']
        require(not seen.intersection(ids),
                'duplicate unified detail ID across auto batches')
        seen.update(ids)
        totals['completedBatches'] += 1
        totals['nextBatch'] += 1
        totals['newRawCompletedIds'] += len(ids)
        totals['requestSlots'] += verified['verifiedRequestSlots']
    return totals


def check(root=ROOT, *, snapshot_id, prefix, max_batches=9999):
    totals = resume_state(root, snapshot_id, prefix, max_batches)
    queue = RAW['check'](root, snapshot_id)
    return {**totals, 'phase': queue['phase'],
            'pendingIds': queue['pendingIds'],
            'historicalCompletedIds': queue['historicalCompletedIds'],
            'availableHourlySlots': queue['availableHourlySlots']}


def run_controller(root=ROOT, *, snapshot_id, prefix, max_batches=1,
                   max_idle_seconds=3600, batch=None, capacity=None,
                   locker=None, sleeper=None):
    root = RAW['guard'](root, {'batch': batch, 'capacity': capacity,
                               'locker': locker, 'sleeper': sleeper})
    require(type(prefix) is str and PREFIX.fullmatch(prefix),
            'invalid unified auto batch prefix')
    require(type(max_idle_seconds) is int
            and 0 <= max_idle_seconds <= 86400,
            'invalid unified auto idle ceiling')
    batch = batch or RAW['run_batch']
    capacity = capacity or CORE['capacity']
    locker = locker or CORE['INC']['CONTROLLER_LOCK']
    sleeper = sleeper or time.sleep
    auto = RAW['paths'](root).parent / 'auto'
    auto.mkdir(parents=True, exist_ok=True)
    stop = auto / (prefix + '.stop')
    with locker(auto):
        totals = resume_state(root, snapshot_id, prefix, max_batches)
        idle_wait = 0
        while totals['completedBatches'] < max_batches:
            if stop.exists():
                return {'phase': 'stopped', **totals}
            available = capacity(root)
            require(type(available) is int and 0 <= available <= 60,
                    'unified auto shared capacity invalid')
            if available < 6:
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
                continue
            run_id = f'{prefix}-{totals["nextBatch"]:04d}'
            result = batch(root, snapshot_id=snapshot_id, run_id=run_id,
                           max_ids=5, max_requests=30)
            require(type(result) is dict and result.get('runId') == run_id
                    and all(result.get(flag) is False for flag in FLAGS),
                    'unified auto child result contract differs')
            phase = result.get('phase')
            if phase == 'idle':
                return {'phase': 'observed_scope_exhausted', **totals}
            if phase not in ('finished', 'waiting_capacity'):
                return {'phase': 'blocked',
                        'errorType': result.get('errorType'), **totals}
            verified = RAW['verify_run'](root, run_id)
            _raw, plan = CORE['read'](RAW['paths'](root) / run_id / 'plan.json')
            require(verified == result and verified['runCommitted'] is True
                    and plan.get('snapshotId') == snapshot_id,
                    'unified auto child differs from sealed receipt')
            totals['completedBatches'] += 1
            totals['nextBatch'] += 1
            totals['newRawCompletedIds'] += len(verified['completedIds'])
            totals['requestSlots'] += verified['verifiedRequestSlots']
            if root == ROOT:
                print(json.dumps({'phase': phase, 'runId': run_id,
                                  'newRawCompletedIds': len(verified['completedIds']),
                                  'requestSlots': verified['verifiedRequestSlots'],
                                  'completedBatches': totals['completedBatches']},
                                 ensure_ascii=False), flush=True)
            if phase == 'waiting_capacity':
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
            else:
                idle_wait = 0
        return {'phase': 'batch_limit_reached', **totals}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    parser.add_argument('--snapshot-id', required=True)
    parser.add_argument('--batch-prefix', required=True)
    parser.add_argument('--max-batches', type=int)
    parser.add_argument('--max-idle-seconds', type=int, default=3600)
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.max_batches is None,
                    '--check does not accept a batch ceiling')
            result = check(snapshot_id=args.snapshot_id,
                           prefix=args.batch_prefix)
        else:
            require(args.max_batches is not None,
                    '--run requires an explicit batch ceiling')
            result = run_controller(snapshot_id=args.snapshot_id,
                                    prefix=args.batch_prefix,
                                    max_batches=args.max_batches,
                                    max_idle_seconds=args.max_idle_seconds)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return (0 if result['phase'] in ('ready', 'batch_limit_reached',
                                         'observed_scope_exhausted') else
                3 if result['phase'] in ('waiting_capacity', 'stopped') else 2)
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__,
                          'error': str(error), **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
