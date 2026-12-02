"""Bounded, serial MCA collection across list and detail lanes.

Only existing run_batch functions send HTTP. This controller never bypasses
their runtime probe, site locks, request ledger, pacing or cooldown. It runs
all lanes in one Python process so the probe does not mistake a parent process
for a second collector. Private progress is not a national completion claim.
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
import tempfile
import time


PROJECT = Path(__file__).resolve().parents[1]
SOURCE = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
TARGET = Path('C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119')
RUN_ID = re.compile(r'cycle-[0-9]{8}-[a-z0-9]{1,8}\Z')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
LANES = ('first', 'followup', 'legacy_detail', 'newpage_detail')
# Three list batches and twelve detail batches per full circuit give roughly
# one list page per four detail institutions at the present 5-item bounds.
# The first-page turn leads both followup turns so discovery can grow first.
ORDER = ('first', 'legacy_detail', 'newpage_detail',
         'legacy_detail', 'newpage_detail', 'followup',
         'legacy_detail', 'newpage_detail', 'legacy_detail',
         'newpage_detail', 'followup', 'legacy_detail',
         'newpage_detail', 'legacy_detail', 'newpage_detail')
MIN_SLOTS = {'first': 2, 'followup': 2,
             'legacy_detail': 6, 'newpage_detail': 6}
TERMINAL = {'batch_limit_reached', 'observed_scope_exhausted',
            'waiting_capacity'}
PROBE_STAGES = {'tasks', 'processes'}
PROBE_REASONS = {'timeout', 'spawn_failed', 'command_failed',
                 'invalid_json', 'incomplete', 'invalid_shape',
                 'task_not_disabled', 'scheduler_parent_invalid',
                 'command_line_unavailable', 'collector_process_present',
                 'scheduler_parent_missing'}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_modules():
    files = {
        'core': 'run-mca-detail-collection.py',
        'area': 'run-mca-area-page-observations-v1.py',
        'auto': 'run-mca-detail-observed-auto.py',
        'new': 'run-mca-newpage-detail-collection.py',
        'sync': 'sync-mca-newdata.py',
        'newsync': 'sync-mca-newpage-details.py',
        'lock': 'run-mca-tree-auto-resume.py',
        'attest': 'attest-mca-interleaved-blocked-v1.py',
    }
    return {name: runpy.run_path(str(PROJECT / 'scripts' / file),
                                 run_name=f'mca_interleave_{name}')
            for name, file in files.items()}


def utc(clock):
    value = clock()
    require(isinstance(value, datetime) and value.tzinfo is not None,
            'controller clock invalid')
    return value.astimezone(timezone.utc).isoformat()


def save_status(folder: Path, status: dict):
    raw = (json.dumps(status, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    fd, name = tempfile.mkstemp(prefix='.status-', dir=folder)
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, folder / 'status.json')
    finally:
        path.unlink(missing_ok=True)


def seal_status(folder: Path, status: dict):
    require(status.get('phase') in TERMINAL and status.get('endedAtUtc'),
            'controller terminal status invalid')
    save_status(folder, status)
    receipt = {'schemaVersion': 1,
               'kind': 'mca-interleaved-controller-receipt',
               'controllerRunId': status['controllerRunId'],
               'statusSha256': digest((folder / 'status.json').read_bytes()),
               **FLAGS}
    path = folder / 'receipt.json'
    with path.open('xb') as stream:
        stream.write((json.dumps(receipt, ensure_ascii=False,
                                 sort_keys=True, separators=(',', ':'))
                      + '\n').encode('utf-8'))
        stream.flush()
        os.fsync(stream.fileno())


def checked_report(value: dict, counts: tuple[str, ...], origin: str):
    require(isinstance(value, dict)
            and all(value.get(flag) is False for flag in FLAGS)
            and all(type(value.get(key)) is int and value[key] >= 0
                    for key in counts),
            f'{origin} progress or publication flags invalid')
    return value


def probe_failure_fields(error):
    """Keep only enumerated probe diagnostics; never persist exception text."""
    if type(error).__name__ != 'RuntimeProbeError':
        return {'probeStage': None, 'probeReason': None}
    stage, reason = getattr(error, 'stage', None), getattr(error, 'reason', None)
    return {'probeStage': stage if stage in PROBE_STAGES else 'unknown',
            'probeReason': reason if reason in PROBE_REASONS else 'unknown'}


def progress(source: Path, modules: dict):
    modules['core']['quiet_runtime']()
    area = checked_report(modules['area']['check'](source),
                          ('observedFirstPages', 'pendingFirstPages',
                           'observedFollowupPages', 'pendingFollowupPages'),
                          'area')
    old = checked_report(modules['core']['check'](source),
                         ('observedIds', 'completedIds', 'pendingIds',
                          'availableHourlySlots'), 'legacy detail')
    new = checked_report(modules['new']['check'](source),
                         ('observedIds', 'completedIds', 'pendingIds',
                          'availableHourlySlots'), 'new-page detail')
    require(area.get('phase') == 'ready'
            and old.get('phase') in ('ready', 'waiting_capacity')
            and new.get('phase') in ('ready', 'waiting_capacity')
            and old['observedIds'] == old['completedIds'] + old['pendingIds']
            and new['observedIds'] == new['completedIds'] + new['pendingIds']
            and 0 <= old['availableHourlySlots'] <= 60
            and 0 <= new['availableHourlySlots'] <= 60,
            'collection progress inconsistent')
    # A rolling slot can expire between independent checks. Use the lower
    # observed capacity; each actual batch rechecks the live shared ledger.
    slots = min(old['availableHourlySlots'], new['availableHourlySlots'])
    return {'counts': {
        'first': area['observedFirstPages'],
        'followup': area['observedFollowupPages'],
        'legacy_detail': old['completedIds'],
        'newpage_detail': new['completedIds']},
        'pending': {
        'first': area['pendingFirstPages'],
        'followup': area['pendingFollowupPages'],
        'legacy_detail': old['pendingIds'],
        'newpage_detail': new['pendingIds']},
        'availableHourlySlots': slots,
        'sourceSeedSha256': area['sourceSeedSha256'],
        'legacySourceInventorySha256':
            modules['core']['checked_queue'](source)['sourceInventorySha256'],
        'candidateInventorySha256': new['candidateInventorySha256']}


def mirror_sha(value, label):
    sha = value.get('snapshotSha256') if isinstance(value, dict) else None
    require(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{64}', sha)
            and (value.get('verified') is True or
                 value.get('unchanged') in (True, False)),
            f'{label} mirror report invalid')
    return sha


def sync_and_verify(source, target, sync_fn, verify_fn, label):
    written = sync_fn(source, target)
    verified = verify_fn(source, target)
    require(verified.get('verified') is True
            and mirror_sha(written, label) == mirror_sha(verified, label),
            f'{label} mirror SHA differs')
    return verified['snapshotSha256']


def mirror_prior(source, target, modules):
    before = digest((target / 'latest.json').read_bytes())
    area_runs = source / 'national-area-page-observations-v1/runs'
    new_runs = source.parent / 'mca-newpage-detail-collection/runs'
    old_runs = source.parent / 'mca-detail-collection/runs'
    if old_runs.is_dir() and any(path.is_dir() for path in old_runs.iterdir()):
        verified = modules['sync']['verify_committed_details'](source, target)
        require(verified.get('verified') is True,
                'prior legacy detail mirror invalid')
    if area_runs.is_dir() and any(path.is_dir() for path in area_runs.iterdir()):
        sync_and_verify(source, target,
                        modules['sync']['sync_area_page_observations'],
                        modules['sync']['verify_area_page_observations'], 'area')
    if new_runs.is_dir() and any(path.is_dir() for path in new_runs.iterdir()):
        sync_and_verify(source, target,
                        modules['newsync']['sync_newpage_details'],
                        modules['newsync']['verify_newpage_details'], 'new-page detail')
    require(digest((target / 'latest.json').read_bytes()) == before,
            'old newdata latest pointer changed')


def batch_id(controller_id: str, lane: str, number: int):
    date = controller_id.split('-')[1]
    if lane == 'legacy_detail':
        suffix = digest(controller_id.encode('ascii'))[:4] + f'{number:04d}'
        return f'detailauto-{date}-{suffix}'
    tag = {'first': 'f', 'followup': 'p', 'newpage_detail': 'n'}[lane]
    return f'{controller_id}-{tag}{number:04d}'


def run_one(source, target, modules, lane, identifier, before):
    prior_pointer = digest((target / 'latest.json').read_bytes())
    prior_count = before['counts'][lane]
    if lane in ('first', 'followup'):
        result = modules['area']['run_batch'](
            source, run_id=identifier, lane=lane, max_pages=5,
            max_requests=12)
        require(result.get('phase') in ('finished', 'yielded')
                and isinstance(result.get('completedPages'), list)
                and type(result.get('requestsThisRun')) is int,
                'area child batch blocked or invalid')
        after = checked_report(modules['area']['check'](source),
                               ('observedFirstPages', 'observedFollowupPages'),
                               'area')
        key = 'observedFirstPages' if lane == 'first' else 'observedFollowupPages'
        count = len(result['completedPages'])
        require(after[key] == prior_count + count
                and 0 <= result['requestsThisRun'] <= 12,
                'area child receipt or progress differs')
        snapshot = sync_and_verify(
            source, target, modules['sync']['sync_area_page_observations'],
            modules['sync']['verify_area_page_observations'], 'area')
        phase = result['phase']
        slots = result['requestsThisRun']
    elif lane == 'legacy_detail':
        result = modules['auto']['run_scheduler'](
            source, target, identifier, 1, max_ids=5, max_requests=30)
        require(result.get('phase') in ('batch_limit_reached',
                                        'waiting_capacity')
                and isinstance(result.get('batches'), list)
                and len(result['batches']) <= 1,
                'legacy detail scheduler blocked or invalid')
        if not result['batches']:
            require(result['phase'] == 'waiting_capacity',
                    'legacy detail scheduler made no progress')
            return {'lane': lane, 'runId': identifier,
                    'newlyCompleted': 0, 'requestSlots': 0,
                    'phase': 'waiting_capacity', 'snapshotSha256': None}
        child = result['batches'][0]
        count, slots = child.get('newlyCompleted'), child.get('requestSlots')
        require(type(count) is int and 0 <= count <= 5
                and type(slots) is int and 0 <= slots <= 30,
                'legacy detail child receipt invalid')
        after = checked_report(modules['core']['check'](source),
                               ('completedIds',), 'legacy detail')
        require(after['completedIds'] == prior_count + count,
                'legacy detail completion drift')
        verified = modules['sync']['verify_committed_details'](source, target)
        snapshot = mirror_sha(verified, 'legacy detail')
        require(verified.get('verified') is True
                and child.get('snapshotSha256') == snapshot,
                'legacy detail mirror differs')
        phase = result['phase']
    else:
        result = modules['new']['run_batch'](
            source, run_id=identifier, max_ids=5, max_requests=30)
        require(result.get('phase') in ('finished', 'waiting_capacity')
                and isinstance(result.get('completedIds'), list),
                'new-page detail child blocked or invalid')
        verified = modules['new']['verify_run'](source, identifier)
        require(verified.get('verified') is True
                and verified.get('runCommitted') is True
                and verified.get('completedIds') == result['completedIds'],
                'new-page detail receipt differs')
        count = len(result['completedIds'])
        slots = verified.get('verifiedRequestSlots')
        require(type(slots) is int and 0 <= slots <= 30,
                'new-page detail request slots invalid')
        after = checked_report(modules['new']['check'](source),
                               ('completedIds',), 'new-page detail')
        require(after['completedIds'] == prior_count + count,
                'new-page detail completion drift')
        snapshot = sync_and_verify(
            source, target, modules['newsync']['sync_newpage_details'],
            modules['newsync']['verify_newpage_details'], 'new-page detail')
        phase = result['phase']
    require(digest((target / 'latest.json').read_bytes()) == prior_pointer,
            'old newdata latest pointer changed')
    return {'lane': lane, 'runId': identifier, 'newlyCompleted': count,
            'requestSlots': slots, 'phase': phase, 'snapshotSha256': snapshot}


def inspect_prior_controllers(root: Path, source: Path, target: Path,
                              attestation_verifier):
    if not root.exists():
        return
    for folder in root.iterdir():
        if folder.is_file() and folder.name == 'tree-auto-controller.lock':
            continue
        require(folder.is_dir() and not folder.is_symlink()
                and RUN_ID.fullmatch(folder.name),
                'unknown controller cache entry')
        path = folder / 'status.json'
        require(path.is_file() and not path.is_symlink(),
                'prior controller status missing')
        raw = path.read_bytes()
        status = json.loads(raw)
        require(status.get('controllerRunId') == folder.name
                and all(status.get(key) is False for key in FLAGS),
                'prior controller requires manual audit')
        if status.get('phase') == 'blocked' and folder.name == 'cycle-20261120-live1':
            require(status.get('errorType') == 'RuntimeProbeError',
                    'prior controller requires manual audit')
            verified = attestation_verifier(source, target, folder)
            require(isinstance(verified, dict) and verified.get('verified') is True,
                    'blocked controller attestation invalid')
            continue
        require(status.get('phase') in TERMINAL,
                'prior controller requires manual audit')
        receipt_path = folder / 'receipt.json'
        require(receipt_path.is_file() and not receipt_path.is_symlink(),
                'prior controller receipt missing')
        receipt = json.loads(receipt_path.read_bytes())
        require(receipt.get('kind') == 'mca-interleaved-controller-receipt'
                and receipt.get('controllerRunId') == folder.name
                and receipt.get('statusSha256') == digest(raw)
                and all(receipt.get(key) is False for key in FLAGS),
                'prior controller receipt differs')


def check_controller(source=SOURCE, *, modules=None):
    """Read-only preflight: it never creates a controller run or sends HTTP."""
    source = Path(source)
    require(not source.is_symlink(), 'controller source symlink rejected')
    source = source.resolve()
    if source == SOURCE:
        require(modules is None,
                'production controller check cannot replace modules')
    else:
        require(Path(tempfile.gettempdir()).resolve() in source.parents
                and modules is not None,
                'test controller check requires temporary source and modules')
    modules = modules or load_modules()
    state = progress(source, modules)
    phase = ('observed_scope_exhausted' if all(
        value == 0 for value in state['pending'].values()) else
        'ready' if any(state['pending'][lane]
                       and state['availableHourlySlots'] >= MIN_SLOTS[lane]
                       for lane in LANES) else 'waiting_capacity')
    return {'phase': phase, **state, **FLAGS}


def run_controller(source=SOURCE, target=TARGET, *, controller_run_id,
                   max_batches=4, max_wait_seconds=600,
                   modules=None, locker=None, sleeper=None, clock=None):
    require(isinstance(controller_run_id, str)
            and RUN_ID.fullmatch(controller_run_id)
            and type(max_batches) is int and 1 <= max_batches <= 9999
            and type(max_wait_seconds) is int
            and 0 <= max_wait_seconds <= 86400,
            'bounded controller settings invalid')
    source, target = Path(source), Path(target)
    require(not source.is_symlink() and not target.is_symlink(),
            'controller source or target symlink rejected')
    source, target = source.resolve(), target.resolve()
    require(source != target and source not in target.parents
            and target not in source.parents,
            'controller source and target must be separate')
    if source == SOURCE:
        require(all(value is None for value in (modules, locker, sleeper, clock)),
                'production controller cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in source.parents,
                'test controller source must be temporary')
        require(all(value is not None for value in (modules, locker, sleeper, clock)),
                'test controller requires explicit safety dependencies')
    modules = modules or load_modules()
    locker = locker or modules['lock']['controller_lock']
    sleeper = sleeper or time.sleep
    clock = clock or (lambda: datetime.now(timezone.utc))
    root = source.parent / 'mca-interleaved-controller/runs'
    root.mkdir(parents=True, exist_ok=True)
    with locker(root):
        inspect_prior_controllers(
            root, source, target, modules['attest']['verify_attestation'])
        folder = root / controller_run_id
        require(not folder.exists(), 'controller run ID already exists')
        modules['core']['quiet_runtime']()
        initial = progress(source, modules)
        mirror_prior(source, target, modules)
        folder.mkdir(exist_ok=False)
        status = {'schemaVersion': 1, 'kind': 'mca-interleaved-controller',
                  'controllerRunId': controller_run_id,
                  'startedAtUtc': utc(clock), 'endedAtUtc': None,
                  'phase': 'running', 'completedBatches': 0,
                  'maxBatches': max_batches, 'cursor': 0,
                  'idleWaitSeconds': 0, 'batches': [],
                  'counts': initial['counts'], 'pending': initial['pending'],
                  'errorType': None, 'probeStage': None,
                  'probeReason': None, **FLAGS}
        save_status(folder, status)
        try:
            while True:
                current = progress(source, modules)
                pending = current['pending']
                if all(value == 0 for value in pending.values()):
                    status['phase'] = 'observed_scope_exhausted'
                    break
                if status['completedBatches'] >= max_batches:
                    status['phase'] = 'batch_limit_reached'
                    break
                chosen = None
                for offset in range(len(ORDER)):
                    index = (status['cursor'] + offset) % len(ORDER)
                    lane = ORDER[index]
                    if pending[lane] and current['availableHourlySlots'] >= MIN_SLOTS[lane]:
                        chosen = (index, lane)
                        break
                if chosen is None:
                    remaining = max_wait_seconds - status['idleWaitSeconds']
                    if remaining <= 0:
                        status['phase'] = 'waiting_capacity'
                        break
                    duration = min(60, remaining)
                    sleeper(duration)
                    status['idleWaitSeconds'] += duration
                    save_status(folder, status)
                    continue
                status['idleWaitSeconds'] = 0
                index, lane = chosen
                number = status['completedBatches'] + 1
                identifier = batch_id(controller_run_id, lane, number)
                record = run_one(source, target, modules, lane, identifier, current)
                status['batches'].append(record)
                status['counts'][lane] += record['newlyCompleted']
                status['cursor'] = (index + 1) % len(ORDER)
                if record['newlyCompleted']:
                    status['completedBatches'] += 1
                    require(status['counts'][lane] ==
                            progress(source, modules)['counts'][lane],
                            'controller child count drift')
                save_status(folder, status)
                if record['newlyCompleted'] == 0:
                    status['phase'] = 'waiting_capacity'
                    break
            final = progress(source, modules)
            status['counts'], status['pending'] = final['counts'], final['pending']
            status['endedAtUtc'] = utc(clock)
            seal_status(folder, status)
            return status
        except KeyboardInterrupt:
            status.update(phase='interrupted', endedAtUtc=utc(clock),
                          errorType='KeyboardInterrupt')
            save_status(folder, status)
            return status
        except Exception as error:
            status.update(phase='blocked', endedAtUtc=utc(clock),
                          errorType=type(error).__name__,
                          **probe_failure_fields(error))
            save_status(folder, status)
            return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    parser.add_argument('--controller-run-id')
    parser.add_argument('--max-batches', type=int, default=4)
    parser.add_argument('--max-wait-seconds', type=int, default=600)
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.controller_run_id is None
                    and args.max_batches == 4
                    and args.max_wait_seconds == 600,
                    'run settings require --run')
            result = check_controller()
        else:
            require(args.controller_run_id is not None,
                    '--run requires controller run ID')
            result = run_controller(
                controller_run_id=args.controller_run_id,
                max_batches=args.max_batches,
                max_wait_seconds=args.max_wait_seconds)
        visible = {key: value for key, value in result.items()
                   if key not in ('errorType',)}
        visible['errorType'] = result.get('errorType')
        print(json.dumps(visible, ensure_ascii=False, sort_keys=True), flush=True)
        return 0 if result['phase'] in ('ready', 'batch_limit_reached',
                                        'observed_scope_exhausted') else (
            3 if result['phase'] == 'waiting_capacity' else 2)
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__,
                          **probe_failure_fields(error), **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
