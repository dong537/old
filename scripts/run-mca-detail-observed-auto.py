"""Serially continue the verified observed MCA detail queue at low frequency.

This script never starts itself. Actual HTTP remains solely in core.run_batch,
under its runtime probe, three locks, shared ledger, pacing and cooldown rules.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import time


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT / 'data/private/mca-institutions-2026-11-18'
DEFAULT_TARGET = Path('C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119')
CORE_PATH = PROJECT / 'scripts/run-mca-detail-collection.py'
SYNC_PATH = PROJECT / 'scripts/sync-mca-newdata.py'
LOCK_PATH = PROJECT / 'scripts/run-mca-tree-auto-resume.py'
SCHEDULER_ID = re.compile(r'detailauto-[0-9]{8}-[a-z0-9]{1,8}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
CAPACITY_WAIT_SECONDS = 60
BETWEEN_BATCH_SECONDS = 300


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def timestamp(clock) -> str:
    value = clock()
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError('scheduler UTC clock invalid')
    return value.astimezone(timezone.utc).isoformat()


def save_status(folder: Path, status: dict) -> None:
    """Atomically replace only this scheduler's private status."""
    raw = (json.dumps(status, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    descriptor, name = tempfile.mkstemp(prefix='.status-', dir=folder)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, folder / 'status.json')
    finally:
        temporary.unlink(missing_ok=True)


def sync_cli(source: Path, target: Path) -> dict:
    """Run the existing offline mirror and independently verify its SHA."""
    def invoke(flag):
        result = subprocess.run(
            [sys.executable, str(SYNC_PATH), flag, '--source', str(source),
             '--target', str(target)], cwd=PROJECT, capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=600,
            check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f'offline newdata detail {flag} exited with code {result.returncode}')
        try:
            value = json.loads(result.stdout)
        except ValueError as error:
            raise RuntimeError('offline newdata detail report invalid') from error
        if not isinstance(value, dict):
            raise RuntimeError('offline newdata detail report invalid')
        return value

    synced = invoke('--committed-details')
    verified = invoke('--verify-committed-details')
    sync_sha, verify_sha = synced.get('snapshotSha256'), verified.get('snapshotSha256')
    if (not isinstance(sync_sha, str) or SHA.fullmatch(sync_sha) is None or
            sync_sha != verify_sha or verified.get('verified') is not True):
        raise RuntimeError('offline newdata detail snapshot SHA differs')
    return {'syncSha': sync_sha, 'verifySha': verify_sha, 'verified': True}


def checked_progress(core, source: Path, *, source_sha=None, observed=None,
                     completed=None) -> dict:
    value = core['check'](source)
    queue = core['checked_queue'](source)
    sha = queue.get('sourceInventorySha256')
    total, done, pending, slots = (value.get(key) for key in
                                   ('observedIds', 'completedIds', 'pendingIds',
                                    'availableHourlySlots'))
    if (not isinstance(sha, str) or SHA.fullmatch(sha) is None or
            any(value.get(key) is not False for key in FLAGS) or
            type(total) is not int or type(done) is not int or
            type(pending) is not int or type(slots) is not int or
            not 0 <= done <= total or pending != total - done or
            not 0 <= slots <= 60 or
            value.get('phase') not in ('ready', 'waiting_capacity') or
            (value['phase'] == 'ready') != (slots >= 6) or
            queue.get('uniqueIdCount') != total):
        raise RuntimeError('observed detail queue progress invalid')
    if ((source_sha is not None and sha != source_sha) or
            (observed is not None and total != observed) or
            (completed is not None and done != completed)):
        raise RuntimeError('observed detail queue source or completion drift')
    return {**value, 'sourceInventorySha256': sha}


def audit_existing_mirror(source: Path, target: Path, core) -> dict:
    """Require all previously sealed child receipts in the verified sidecar."""
    mirror = runpy.run_path(str(SYNC_PATH))
    report = mirror['verify_committed_details'](source, target)
    snapshot = mirror['load_latest'](target / 'detail-collection')
    if snapshot is None or report.get('verified') is not True:
        raise RuntimeError('prior detail sidecar missing or unverified')
    actual_receipts = {row['sourceRelativePath'] for row in snapshot['files']
                       if row['category'] == 'committedDetailItemReceipt'}
    actual_salvages = {row['sourceRelativePath'] for row in snapshot['files']
                       if row['category'] == 'salvageAttestation'}
    runs = source.parent / 'mca-detail-collection' / 'runs'
    expected_receipts = set()
    for folder in sorted(runs.iterdir()):
        checked = core['verify_run'](source, folder.name)
        for identifier in checked['completedIds']:
            expected_receipts.add(f'{folder.name}/items/{identifier}/receipt.json')
    salvages = runs.parent / 'salvages'
    expected_salvages = ({'salvages/' + path.name for path in salvages.glob('*.json')}
                         if salvages.exists() else set())
    if (actual_receipts != expected_receipts or
            actual_salvages != expected_salvages or
            report.get('committedItems') != len(expected_receipts) or
            report.get('salvagedItems') != len(expected_salvages)):
        raise RuntimeError('prior detail run not mirrored in verified sidecar')
    return report


def run_scheduler(source: Path, target: Path, scheduler_run_id: str,
                  max_batches: int, *, max_ids: int = 5, max_requests: int = 30,
                  core=None, syncer=None, sleeper=None, controller_lock=None,
                  clock=None, mirror_auditor=None) -> dict:
    """One bounded scheduler invocation; a failed ID requires manual audit."""
    if (not isinstance(scheduler_run_id, str) or
            SCHEDULER_ID.fullmatch(scheduler_run_id) is None or
            type(max_batches) is not int or not 1 <= max_batches <= 9999 or
            type(max_ids) is not int or not 1 <= max_ids <= 20 or
            type(max_requests) is not int or not 6 <= max_requests <= 60):
        raise ValueError('scheduler ID or bounded batch limits invalid')
    if source.is_symlink() or target.is_symlink():
        raise ValueError('scheduler source or mirror symlink rejected')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('scheduler source and mirror must be separate')
    if (source == DEFAULT_SOURCE.resolve() and
            any(value is not None for value in
                (core, syncer, sleeper, controller_lock, clock, mirror_auditor))):
        raise ValueError('production scheduler cannot replace safety dependencies')
    if source != DEFAULT_SOURCE.resolve() and Path(tempfile.gettempdir()).resolve() not in source.parents:
        raise ValueError('test scheduler source must be temporary')
    if core is None:
        core = runpy.run_path(str(CORE_PATH))
    if syncer is None:
        syncer = sync_cli
    if sleeper is None:
        sleeper = time.sleep
    if controller_lock is None:
        controller_lock = runpy.run_path(str(LOCK_PATH))['controller_lock']
    if clock is None:
        clock = lambda: datetime.now(timezone.utc)
    if mirror_auditor is None:
        mirror_auditor = audit_existing_mirror
    scheduler_root = source.parent / 'mca-detail-collection' / 'schedulers'
    folder = scheduler_root / scheduler_run_id
    scheduler_root.mkdir(parents=True, exist_ok=True)
    with controller_lock(scheduler_root):
        if folder.exists():
            raise RuntimeError('scheduler run ID already exists; manual audit required')
        # Both checks are read-only. An existing live run blocks before status creation.
        core['quiet_runtime']()
        initial = checked_progress(core, source)
        prior_mirror = mirror_auditor(source, target, core)
        if (not isinstance(prior_mirror, dict) or
                prior_mirror.get('verified') is not True or
                not isinstance(prior_mirror.get('snapshotSha256'), str) or
                SHA.fullmatch(prior_mirror['snapshotSha256']) is None):
            raise RuntimeError('prior detail sidecar audit invalid')
        folder.mkdir(exist_ok=False)
        status = {'schemaVersion': 1, 'kind': 'mca-detail-observed-auto',
                  'schedulerRunId': scheduler_run_id,
                  'phase': 'running', 'startedAtUtc': timestamp(clock),
                  'endedAtUtc': None, 'sourceInventorySha256': initial['sourceInventorySha256'],
                  'observedIds': initial['observedIds'],
                  'completedIds': initial['completedIds'],
                  'pendingIds': initial['pendingIds'],
                  'maxBatches': max_batches, 'maxIdsPerBatch': max_ids,
                  'maxRequestsPerBatch': max_requests,
                  'initialSnapshotSha256': prior_mirror['snapshotSha256'],
                  'completedBatches': 0, 'batches': [], 'error': None, **FLAGS}
        save_status(folder, status)
        try:
            capacity_waits = 0
            while True:
                current = checked_progress(
                    core, source, source_sha=status['sourceInventorySha256'],
                    observed=status['observedIds'], completed=status['completedIds'])
                if current['pendingIds'] == 0:
                    status['phase'] = 'observed_queue_exhausted'
                    break
                if status['completedBatches'] >= max_batches:
                    status['phase'] = 'batch_limit_reached'
                    break
                if current['phase'] == 'waiting_capacity':
                    status['phase'] = 'waiting_capacity'
                    if capacity_waits >= 1:
                        break
                    capacity_waits += 1
                    save_status(folder, status)
                    sleeper(CAPACITY_WAIT_SECONDS)
                    continue
                capacity_waits = 0
                status['phase'] = 'running'
                save_status(folder, status)
                core['quiet_runtime']()
                number = status['completedBatches'] + 1
                run_id = f'{scheduler_run_id}-{number:04d}'
                run_folder = source.parent / 'mca-detail-collection' / 'runs' / run_id
                if run_folder.exists():
                    raise RuntimeError('child run ID already exists; manual audit required')
                child = core['run_batch'](source, run_id=run_id, max_ids=max_ids,
                                          max_requests=max_requests)
                if child.get('phase') not in ('finished', 'waiting_capacity'):
                    raise RuntimeError('child detail batch blocked or invalid')
                verified = core['verify_run'](source, run_id)
                identifiers = verified.get('completedIds')
                if (verified.get('runId') != run_id or
                        verified.get('phase') != child.get('phase') or
                        verified.get('verified') is not True or
                        verified.get('runCommitted') is not True or
                        not isinstance(identifiers, list) or
                        identifiers != child.get('completedIds') or
                        not 0 <= len(identifiers) <= max_ids or
                        verified.get('requestsThisRun') != child.get('requestsThisRun') or
                        type(verified.get('requestsThisRun')) is not int or
                        not 0 <= verified['requestsThisRun'] <= max_requests or
                        (not identifiers and child['phase'] == 'finished')):
                    raise RuntimeError('child detail receipt or progress invalid')
                expected_done = status['completedIds'] + len(identifiers)
                after = checked_progress(
                    core, source, source_sha=status['sourceInventorySha256'],
                    observed=status['observedIds'], completed=expected_done)
                receipt = run_folder / 'receipt.json'
                if receipt.is_symlink():
                    raise RuntimeError('child run receipt symlink rejected')
                receipt_sha = digest(receipt.read_bytes())
                old_pointer = digest((target / 'latest.json').read_bytes())
                mirror = syncer(source, target)
                if (not isinstance(mirror, dict) or mirror.get('verified') is not True or
                        not isinstance(mirror.get('syncSha'), str) or
                        SHA.fullmatch(mirror['syncSha']) is None or
                        mirror.get('syncSha') != mirror.get('verifySha')):
                    raise RuntimeError('offline newdata detail snapshot SHA differs')
                if digest((target / 'latest.json').read_bytes()) != old_pointer:
                    raise RuntimeError('old newdata latest pointer changed')
                fresh_mirror = mirror_auditor(source, target, core)
                if (not isinstance(fresh_mirror, dict) or
                        fresh_mirror.get('verified') is not True or
                        fresh_mirror.get('snapshotSha256') != mirror['syncSha']):
                    raise RuntimeError('post-sync detail mirror snapshot SHA differs')
                checked_progress(
                    core, source, source_sha=status['sourceInventorySha256'],
                    observed=status['observedIds'], completed=expected_done)
                status['batches'].append({'runId': run_id,
                                          'newlyCompleted': len(identifiers),
                                          'requestSlots': verified['requestsThisRun'],
                                          'receiptSha256': receipt_sha,
                                          'snapshotSha256': mirror['syncSha']})
                status['completedBatches'] = number
                status['completedIds'] = expected_done
                status['pendingIds'] = after['pendingIds']
                save_status(folder, status)
                if not identifiers and child['phase'] == 'waiting_capacity':
                    status['phase'] = 'waiting_capacity'
                    break
                if status['pendingIds'] and number < max_batches:
                    sleeper(BETWEEN_BATCH_SECONDS)
            status['endedAtUtc'] = timestamp(clock)
            save_status(folder, status)
            return status
        except KeyboardInterrupt:
            status.update(phase='interrupted', endedAtUtc=timestamp(clock),
                          error='KeyboardInterrupt: manual audit required')
            save_status(folder, status)
            return status
        except Exception as error:
            status.update(phase='blocked', endedAtUtc=timestamp(clock),
                          error=f'{type(error).__name__}: {error}')
            save_status(folder, status)
            return status


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scheduler-run-id', required=True)
    parser.add_argument('--max-batches', type=int, default=1)
    parser.add_argument('--max-ids', type=int, default=5)
    parser.add_argument('--max-requests', type=int, default=30)
    args = parser.parse_args(argv)
    try:
        result = run_scheduler(DEFAULT_SOURCE, DEFAULT_TARGET,
                               args.scheduler_run_id, args.max_batches,
                               max_ids=args.max_ids, max_requests=args.max_requests)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        if result['phase'] == 'waiting_capacity':
            return 3
        return 0 if result['phase'] in ('observed_queue_exhausted',
                                        'batch_limit_reached') else 2
    except (RuntimeError, ValueError, OSError) as error:
        print(json.dumps({'phase': 'blocked',
                          'error': f'{type(error).__name__}: {error}', **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
