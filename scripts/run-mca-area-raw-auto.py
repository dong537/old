"""Serially acquire private MCA area-list raw pages in larger batches.

The existing area collector owns HTTP, pacing, shared budget, three locks,
cooldown, raw bytes and immutable receipts. This scheduler never sends HTTP.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import runpy
import tempfile
import time


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
RUNS_REL = Path('national-area-page-observations-v1/runs')
AUTO_REL = Path('national-area-page-observations-v1/auto')
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                      run_name='mca_raw_area_child')
TREE = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'),
                      run_name='mca_raw_area_lock')
PREFIX = re.compile(r'rawarea-[0-9]{8}$')
FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read_json(path):
    require(path.is_file() and not path.is_symlink(),
            f'{path.name}: missing or unsafe file')
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RuntimeError(f'{path.name}: unreadable JSON') from error
    require(type(value) is dict, f'{path.name}: expected object')
    return value


def validate_settings(root, prefix, lane, max_batches, max_idle_seconds,
                      replacements):
    root = Path(root)
    require(not root.is_symlink(), 'source root symlink rejected')
    root = root.resolve()
    require(type(prefix) is str and PREFIX.fullmatch(prefix),
            'batch prefix must be rawarea-YYYYMMDD')
    require(lane in ('first', 'followup', 'both')
            and type(max_batches) is int and 1 <= max_batches <= 9999
            and type(max_idle_seconds) is int
            and 0 <= max_idle_seconds <= 86400,
            'invalid bounded scheduler settings')
    if root == ROOT:
        require(all(item is None for item in replacements),
                'production scheduler cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and all(item is not None for item in replacements),
                'test scheduler requires temporary root and safety adapters')
    return root


def sealed_child(folder, run_id, lane):
    require(folder.is_dir() and not folder.is_symlink(),
            'child run folder missing or unsafe')
    plan = read_json(folder / 'plan.json')
    status = read_json(folder / 'status.json')
    receipt = read_json(folder / 'receipt.json')
    completed = status.get('completedPages')
    requests = status.get('requestsThisRun')
    require(plan.get('schemaVersion') == status.get('schemaVersion') == 1
            and plan.get('runId') == status.get('runId') == run_id
            and plan.get('lane') == lane
            and plan.get('maxPages') == 10
            and plan.get('maxRequests') == 20
            and status.get('phase') in ('finished', 'yielded')
            and status.get('error') is None
            and type(completed) is list and 1 <= len(completed) <= 10
            and all(type(item) is str for item in completed)
            and type(requests) is int and len(completed) <= requests <= 20
            and all(plan.get(flag) is False
                    and status.get(flag) is False
                    and receipt.get(flag) is False for flag in FLAGS)
            and receipt.get('schemaVersion') == 1
            and receipt.get('kind') == 'mca-area-pages-run-receipt'
            and receipt.get('runId') == run_id
            and type(receipt.get('filesSha256')) is dict,
            'child run unsealed or contract differs')
    return status


def resume_state(root, prefix, lane, max_batches):
    """Use only consecutive, sealed scheduler-owned child IDs."""
    runs = Path(root) / RUNS_REL
    indexed = {}
    for folder in runs.glob(prefix + '-*'):
        match = re.fullmatch(re.escape(prefix) + r'-([0-9]{4})', folder.name)
        require(match is not None and folder.is_dir() and not folder.is_symlink(),
                'unknown scheduler child entry')
        indexed[int(match.group(1))] = folder
    require(not indexed or sorted(indexed) == list(range(1, max(indexed) + 1)),
            'scheduler child sequence has a gap')
    require(len(indexed) <= max_batches,
            'existing scheduler batches exceed configured ceiling')
    totals = {'nextBatch': len(indexed) + 1, 'completedBatches': len(indexed),
              'newPages': 0, 'requestSlots': 0, 'lastLane': None,
              'nationalComplete': False, 'snapshotVerified': False,
              'publishable': False}
    seen_followup = False
    for number in sorted(indexed):
        run_id = f'{prefix}-{number:04d}'
        plan = read_json(indexed[number] / 'plan.json')
        child_lane = plan.get('lane')
        require(child_lane in ('first', 'followup')
                and (lane == 'both' or child_lane == lane)
                and not (seen_followup and child_lane == 'first'),
                'scheduler child lane order differs')
        status = sealed_child(indexed[number], run_id, child_lane)
        seen_followup |= child_lane == 'followup'
        totals['newPages'] += len(status['completedPages'])
        totals['requestSlots'] += status['requestsThisRun']
        totals['lastLane'] = child_lane
    return totals


def run_controller(root=ROOT, *, prefix, lane='both', max_batches=9999,
                   max_idle_seconds=3600, batch=None, capacity=None,
                   locker=None, sleeper=None):
    root = validate_settings(root, prefix, lane, max_batches,
                             max_idle_seconds,
                             (batch, capacity, locker, sleeper))
    batch = batch or AREA['run_batch']
    capacity = capacity or AREA['CORE']['capacity']
    locker = locker or TREE['controller_lock']
    sleeper = sleeper or time.sleep
    auto = root / AUTO_REL
    auto.mkdir(parents=True, exist_ok=True)
    stop = auto / (prefix + '.stop')
    with locker(auto):
        totals = resume_state(root, prefix, lane, max_batches)
        current_lane = ('followup' if totals['lastLane'] == 'followup'
                        else 'first' if lane == 'both' else lane)
        idle_wait = 0
        while totals['completedBatches'] < max_batches:
            if stop.exists():
                return {'phase': 'stopped', **totals}
            available = capacity(root)
            require(type(available) is int and 0 <= available <= 60,
                    'shared site capacity differs')
            if available < 2:
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
                continue
            run_id = f'{prefix}-{totals["nextBatch"]:04d}'
            result = batch(root, run_id=run_id, lane=current_lane,
                           max_pages=10, max_requests=20)
            require(type(result) is dict and result.get('runId') == run_id
                    and all(result.get(flag) is False for flag in FLAGS),
                    'child result contract differs')
            phase = result.get('phase')
            if phase == 'idle':
                if lane == 'both' and current_lane == 'first':
                    current_lane = 'followup'
                    continue
                return {'phase': 'observed_scope_exhausted', **totals}
            if phase == 'waiting_capacity':
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
                continue
            if phase not in ('finished', 'yielded'):
                return {'phase': 'blocked', 'errorType': phase or 'unknown',
                        **totals}
            sealed = sealed_child(root / RUNS_REL / run_id, run_id,
                                  current_lane)
            require(sealed == result, 'child result differs from sealed status')
            count = len(sealed['completedPages'])
            totals['completedBatches'] += 1
            totals['nextBatch'] += 1
            totals['newPages'] += count
            totals['requestSlots'] += sealed['requestsThisRun']
            totals['lastLane'] = current_lane
            idle_wait = 0
            if root == ROOT:
                print(json.dumps({'phase': phase, 'runId': run_id,
                                  'lane': current_lane, 'newPages': count,
                                  'requestSlots': sealed['requestsThisRun'],
                                  'completedBatches': totals['completedBatches']},
                                 ensure_ascii=False), flush=True)
        return {'phase': 'batch_limit_reached', **totals}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--check', action='store_true')
    parser.add_argument('--batch-prefix', required=True)
    parser.add_argument('--lane', choices=('first', 'followup', 'both'),
                        default='both')
    parser.add_argument('--max-batches', type=int, default=9999)
    parser.add_argument('--max-idle-seconds', type=int, default=3600)
    args = parser.parse_args(argv)
    try:
        validate_settings(ROOT, args.batch_prefix, args.lane,
                          args.max_batches, args.max_idle_seconds,
                          (None, None, None, None))
        if args.check:
            result = {'phase': 'ready',
                      **resume_state(ROOT, args.batch_prefix, args.lane,
                                     args.max_batches),
                      'availableHourlySlots': AREA['CORE']['capacity'](ROOT)}
        else:
            result = run_controller(
                prefix=args.batch_prefix, lane=args.lane,
                max_batches=args.max_batches,
                max_idle_seconds=args.max_idle_seconds)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if result['phase'] in ('ready', 'observed_scope_exhausted',
                                         'batch_limit_reached') else (
            3 if result['phase'] in ('stopped', 'waiting_capacity') else 2)
    except (RuntimeError, ValueError, OSError) as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__,
                          'reason': str(error)}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
