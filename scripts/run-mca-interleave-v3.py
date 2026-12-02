"""Audited MCA V3 controller after the blocked inc-0005 detail request.

The initial V3 cycle reuses the clean firstpage-0011 response and sends only
inc-0006. V1 and V2 states, checkpoints and source bytes are never rewritten.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
STATUS_REL = Path('batch-runs/interleave-v3.status.json')
CHECKPOINT_REL = Path('batch-runs/interleave-v3-checkpoints')
FIRST_REL = Path('national-area-first-pages-20261119')
DETAIL_REL = Path('national-incremental-details-20261119')
FIRST_PREFIX = 'firstpage-20261119-auto-'
DETAIL_PREFIX = 'inc-20261119-'
ATTEST_PATH = PROJECT / 'scripts/attest-mca-inc-0005-expiry-v3.py'
V2_PATH = PROJECT / 'scripts/run-mca-interleave-v2.py'
FIRST_COLLECTOR_PATH = PROJECT / 'scripts/collect-mca-area-first-pages-v3.py'
DETAIL_COLLECTOR_PATH = PROJECT / 'scripts/collect-mca-incremental-details-v3.py'
SYNC_PATH = PROJECT / 'scripts/sync-mca-newdata.py'
IMPLEMENTATION_FILES = (
    'run-mca-interleave-v3.py', 'collect-mca-area-first-pages-v3.py',
    'collect-mca-incremental-details-v3.py',
    'fetch-mca-detail-expiry-v3.py', 'attest-mca-inc-0005-expiry-v3.py',
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_object(path):
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{Path(path).name}: expected JSON object')
    return raw, value


def exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def save_status(path, value, *, first=False):
    raw = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if first:
        exclusive(path, raw)
        return
    temporary = path.with_suffix(path.suffix + '.tmp')
    exclusive(temporary, raw)
    os.replace(temporary, path)


def modules():
    if not ATTEST_PATH.is_file() or not V2_PATH.is_file():
        raise RuntimeError('reviewed V3 verifier or V2 bridge missing')
    v2 = runpy.run_path(str(V2_PATH), run_name='mca_v3_prior_controller')
    prior = v2['modules']()
    return {**prior, 'v2': v2,
            'attest_v3': runpy.run_path(str(ATTEST_PATH),
                                        run_name='mca_v3_expiry_attestation')}


def implementation():
    return {name: sha((PROJECT / 'scripts' / name).read_bytes())
            for name in IMPLEMENTATION_FILES}


def verify_migration(root, m):
    verifier = m['attest_v3']
    digest = verifier['verify_attestation'](root)
    raw, proof = read_object(verifier['attestation_path'](root))
    old_raw, old = read_object(Path(root) / 'batch-runs/interleave-v2.status.json')
    if (sha(raw) != digest or sha(old_raw) != proof.get('frozenV2StatusSha256')
            or old.get('phase') != 'blocked' or old.get('completedCycles') != 1
            or old.get('activeFirstPageRunId') != FIRST_PREFIX + '0011'
            or old.get('activeDetailRunId') != DETAIL_PREFIX + '0005'
            or old.get('publishable') is not False
            or proof.get('allowedDetailSuccessorRunId') != DETAIL_PREFIX + '0006'
            or proof.get('allowedFirstPageSuccessorRunId') != FIRST_PREFIX + '0012'):
        raise RuntimeError('blocked V2 or reviewed V3 successor differs')
    return proof, digest


def _preflight(root, m):
    if (Path(root) / 'batch-runs/interleave-v3.stop').exists():
        raise RuntimeError('V3 stop file present')
    return m['v2']['_preflight'](root, m)


def first_id(number):
    return FIRST_PREFIX + f'{number + 10:04d}'


def detail_id(number):
    return DETAIL_PREFIX + f'{number + 5:04d}'


def checkpoint_paths(root, number):
    base = Path(root) / CHECKPOINT_REL / f'cycle-{number:04d}'
    return (base.with_suffix('.json'),
            base.with_name(base.name + '.first-manifest.json'),
            base.with_name(base.name + '.detail-manifest.json'))


def _detail_cache(root, m, proof):
    root = Path(root)
    incremental = m['incremental']
    queue = incremental['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / FIRST_REL)
    completed, _bindings = incremental['scan_incremental_cache'](root / DETAIL_REL, queue)
    if (queue.get('sourceSeedSha256') != proof['seedSha256']
            or queue.get('publishable') is not False):
        raise RuntimeError('V3 source seed or private queue differs')
    return queue, completed


def audit_existing_details(root, m, proof, *, first_cycle):
    root = Path(root)
    queue, completed = _detail_cache(root, m, proof)
    manifest_raw, manifest = read_object(root / DETAIL_REL / 'manifest.json')
    first_sha = sha((root / FIRST_REL / 'manifest.json').read_bytes())
    if first_cycle:
        # inc-0005 saved one complete detail after its prior manifest.
        if (sha(manifest_raw) != proof['detailManifestSha256']
                or first_sha != proof['firstPageManifestSha256']
                or queue.get('completedAreaCount') != proof['savedPageCount']
                or len(completed) != proof['incrementalCompletedDetailCount']):
            raise RuntimeError('V3 frozen partial detail cache differs')
    elif (manifest.get('sourceSeedSha256') != proof['seedSha256']
          or manifest.get('sourceInventorySha256') != queue['sourceInventorySha256']
          or manifest.get('sourceFirstPageManifestSha256') != first_sha
          or manifest.get('completedAreaCount') != queue['completedAreaCount']
          or manifest.get('completedDetailCount') != len(completed)
          or manifest.get('publishable') is not False):
        raise RuntimeError('V3 current detail manifest differs from raw cache')
    return len(completed)


def audit_failed_first_page(root, m, proof):
    root = Path(root)
    raw, first = read_object(root / FIRST_REL / 'batch-runs' /
                             (first_id(1) + '.status.json'))
    live_sha = sha((root / FIRST_REL / 'manifest.json').read_bytes())
    if (sha(raw) != proof['failedFirstPageStatusSha256']
            or live_sha != proof['firstPageManifestSha256']
            or first.get('runId') != first_id(1)
            or first.get('phase') != 'finished' or first.get('exitCode') != 1
            or first.get('error') is not None or first.get('rateLimited') is not False
            or first.get('pendingAreas') != 3289 - proof['savedPageCount']
            or first.get('sourceSeedSha256') != proof['seedSha256']
            or first.get('newlySaved', 0) <= 0):
        raise RuntimeError('reviewed V2 first-page successor differs')
    m['first_auto']['audit_yield_cache'](proof['seedSha256'])
    return first


def audit_detail_batch(root, m, run_id, *, previous_completed, max_ids, max_requests):
    return m['legacy']['audit_interleave_details'](
        root, {'incremental': m['incremental']}, run_id,
        previous_completed=previous_completed, max_ids=max_ids,
        max_requests=max_requests)


def freeze_cycle(root, state, proof, *, number, first_status, detail_status):
    root = Path(root)
    first_raw, first = read_object(root / FIRST_REL / 'batch-runs' /
                                   (first_id(number) + '.status.json'))
    detail_raw, detail = read_object(root / DETAIL_REL / 'batch-runs' /
                                     (detail_id(number) + '.status.json'))
    first_manifest = (root / FIRST_REL / 'manifest.json').read_bytes()
    detail_manifest = (root / DETAIL_REL / 'manifest.json').read_bytes()
    first_view, detail_view = json.loads(first_manifest), json.loads(detail_manifest)
    if (first != first_status or detail != detail_status
            or first.get('runId') != first_id(number)
            or detail.get('runId') != detail_id(number)
            or first.get('phase') != 'finished' or first.get('exitCode') != 1
            or first.get('error') is not None or first.get('rateLimited') is not False
            or detail.get('phase') != 'finished' or detail.get('exitCode') not in (0, 1)
            or detail.get('error') is not None or detail.get('rateLimited') is not False
            or first_view.get('pendingAreaCount') != first['pendingAreas']
            or first_view.get('publishable') is not False
            or detail_view.get('sourceFirstPageManifestSha256') != sha(first_manifest)
            or detail_view.get('completedDetailCount') != detail['completedDetailCount']
            or detail_view.get('publishable') is not False):
        raise RuntimeError('V3 child status or manifests disagree')
    checkpoint, first_snapshot, detail_snapshot = checkpoint_paths(root, number)
    if any(path.exists() for path in (checkpoint, first_snapshot, detail_snapshot)):
        raise RuntimeError('V3 checkpoint already exists')
    payload = {
        'schemaVersion': 1, 'kind': 'mca-interleave-v3-cycle',
        'cycleNumber': number, 'priorCheckpointSha256': state['checkpointSha256']
        or proof['v2Cycle1CheckpointSha256'],
        'recoveryAttestationSha256': state['recoveryAttestationSha256'],
        'implementationSha256': state['implementationSha256'],
        'firstPageRunId': first_id(number), 'detailRunId': detail_id(number),
        'pendingAreas': first['pendingAreas'],
        'completedDetailCount': detail['completedDetailCount'],
        'fileSha256': {'firstStatus': sha(first_raw), 'detailStatus': sha(detail_raw),
                       'firstManifest': sha(first_manifest),
                       'detailManifest': sha(detail_manifest)},
        'nationalComplete': False, 'publishable': False,
    }
    serialized = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')) + '\n').encode('utf-8')
    exclusive(first_snapshot, first_manifest)
    exclusive(detail_snapshot, detail_manifest)
    if ((root / FIRST_REL / 'manifest.json').read_bytes() != first_manifest
            or (root / DETAIL_REL / 'manifest.json').read_bytes() != detail_manifest):
        raise RuntimeError('V3 live manifest changed during freeze')
    exclusive(checkpoint, serialized)
    return checkpoint.name, sha(serialized)


def verify_history(root, state, proof):
    root = Path(root)
    count = state.get('completedCycles')
    if type(count) is not int or not 0 <= count < 9990:
        raise RuntimeError('V3 cycle count invalid')
    previous_sha = proof['v2Cycle1CheckpointSha256']
    previous_pending = 3289 - proof['savedPageCount']
    previous_details = proof['incrementalCompletedDetailCount']
    if count == 0:
        if (sha((root / FIRST_REL / 'manifest.json').read_bytes())
                != proof['firstPageManifestSha256']
                or sha((root / DETAIL_REL / 'manifest.json').read_bytes())
                != proof['detailManifestSha256']
                or state.get('checkpointName') is not None
                or state.get('checkpointSha256') is not None):
            raise RuntimeError('V3 initial manifest or pointer differs')
    for number in range(1, count + 1):
        checkpoint, first_snapshot, detail_snapshot = checkpoint_paths(root, number)
        raw, saved = read_object(checkpoint)
        first_raw, first = read_object(root / FIRST_REL / 'batch-runs' /
                                       (first_id(number) + '.status.json'))
        detail_raw, detail = read_object(root / DETAIL_REL / 'batch-runs' /
                                         (detail_id(number) + '.status.json'))
        first_manifest = first_snapshot.read_bytes()
        detail_manifest = detail_snapshot.read_bytes()
        first_view, detail_view = json.loads(first_manifest), json.loads(detail_manifest)
        if (saved.get('schemaVersion') != 1
                or saved.get('kind') != 'mca-interleave-v3-cycle'
                or saved.get('cycleNumber') != number
                or saved.get('priorCheckpointSha256') != previous_sha
                or saved.get('recoveryAttestationSha256') != state['recoveryAttestationSha256']
                or saved.get('implementationSha256') != state['implementationSha256']
                or saved.get('firstPageRunId') != first_id(number)
                or saved.get('detailRunId') != detail_id(number)
                or saved.get('fileSha256') != {
                    'firstStatus': sha(first_raw), 'detailStatus': sha(detail_raw),
                    'firstManifest': sha(first_manifest),
                    'detailManifest': sha(detail_manifest)}
                or saved.get('pendingAreas') != first.get('pendingAreas')
                or saved.get('completedDetailCount') != detail.get('completedDetailCount')
                or saved.get('nationalComplete') is not False
                or saved.get('publishable') is not False
                or first.get('runId') != first_id(number)
                or first.get('phase') != 'finished' or first.get('exitCode') != 1
                or first.get('error') is not None or first.get('rateLimited') is not False
                or first.get('sourceSeedSha256') != proof['seedSha256']
                or type(first.get('pendingAreas')) is not int
                or not 0 <= first['pendingAreas'] <= previous_pending
                or detail.get('runId') != detail_id(number)
                or detail.get('phase') != 'finished'
                or detail.get('exitCode') not in (0, 1)
                or detail.get('error') is not None
                or detail.get('rateLimited') is not False
                or type(detail.get('completedDetailCount')) is not int
                or detail['completedDetailCount'] < previous_details
                or first_view.get('sourceSeedSha256') != proof['seedSha256']
                or first_view.get('pendingAreaCount') != first['pendingAreas']
                or first_view.get('publishable') is not False
                or detail_view.get('sourceFirstPageManifestSha256') != sha(first_manifest)
                or detail_view.get('completedDetailCount') != detail['completedDetailCount']
                or detail_view.get('publishable') is not False):
            raise RuntimeError(f'V3 checkpoint {number} changed or invalid')
        previous_sha = sha(raw)
        previous_pending = first['pendingAreas']
        previous_details = detail['completedDetailCount']
    if count:
        checkpoint, first_snapshot, detail_snapshot = checkpoint_paths(root, count)
        if (state.get('checkpointName') != checkpoint.name
                or state.get('checkpointSha256') != sha(checkpoint.read_bytes())
                or (root / FIRST_REL / 'manifest.json').read_bytes()
                != first_snapshot.read_bytes()
                or (root / DETAIL_REL / 'manifest.json').read_bytes()
                != detail_snapshot.read_bytes()):
            raise RuntimeError('V3 live manifest or state pointer drifted')
    return previous_sha


def arm(root=ROOT):
    root = Path(root)
    m = modules()
    with m['fetcher']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        if (root / STATUS_REL).exists():
            raise RuntimeError('V3 state already exists; no overwrite')
        proof, digest = verify_migration(root, m)
        _preflight(root, m)
        if (root / DETAIL_REL / 'batch-runs' /
                (detail_id(1) + '.status.json')).exists():
            raise RuntimeError('V3 detail successor already exists')
        audit_failed_first_page(root, m, proof)
        audit_existing_details(root, m, proof, first_cycle=True)
        state = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v3',
            'phase': 'waiting', 'stage': 'incremental-detail-controller',
            'armedAtUtc': datetime.now(timezone.utc).isoformat(),
            'recoveryAttestationSha256': digest,
            'frozenV2StatusSha256': proof['frozenV2StatusSha256'],
            'v2Cycle1CheckpointSha256': proof['v2Cycle1CheckpointSha256'],
            'implementationSha256': implementation(),
            'completedCycles': 0, 'checkpointName': None, 'checkpointSha256': None,
            'nationalComplete': False, 'publishable': False,
        }
        verify_history(root, state, proof)
        save_status(root / STATUS_REL, state, first=True)
    return state


def run_once(root=ROOT, *, runner=subprocess.run):
    root = Path(root)
    try:
        m = modules()
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, SyntaxError) as error:
        # A missing verifier/transport must not leave an armed scheduled task
        # repeatedly attempting an unreviewed successor.
        old = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-institutions.py'),
                             run_name='mca_v3_load_failure_lock')
        with old['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
            path = root / STATUS_REL
            if path.exists():
                state = read_object(path)[1]
                if (state.get('phase') == 'waiting'
                        and state.get('kind') == 'mca-reviewed-interleave-v3'):
                    blocked = {**state, 'phase': 'blocked', 'publishable': False,
                               'error': f'{type(error).__name__}: {error}',
                               'endedAtUtc': datetime.now(timezone.utc).isoformat()}
                    save_status(path, blocked)
                    return {'phase': 'blocked', 'error': blocked['error'],
                            'publishable': False}
        raise
    with m['fetcher']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        try:
            proof, digest = verify_migration(root, m)
            state = read_object(root / STATUS_REL)[1]
            first_cycle = state.get('completedCycles') == 0
            if (state.get('kind') != 'mca-reviewed-interleave-v3'
                    or state.get('phase') != 'waiting'
                    or state.get('stage') != ('incremental-detail-controller'
                                               if first_cycle else 'first-page-controller')
                    or state.get('recoveryAttestationSha256') != digest
                    or state.get('frozenV2StatusSha256') != proof['frozenV2StatusSha256']
                    or state.get('v2Cycle1CheckpointSha256')
                    != proof['v2Cycle1CheckpointSha256']
                    or state.get('implementationSha256') != implementation()
                    or state.get('publishable') is not False):
                raise RuntimeError('V3 waiting state or implementation differs')
            verify_history(root, state, proof)
            next_at = _preflight(root, m)
            if next_at > datetime.now(timezone.utc):
                return {'phase': 'waiting', 'resumeAtUtc': next_at.isoformat(),
                        'requestsSent': 0}
            number = state['completedCycles'] + 1
            if ((root / DETAIL_REL / 'batch-runs' /
                    (detail_id(number) + '.status.json')).exists()
                    or (not first_cycle and (root / FIRST_REL / 'batch-runs' /
                        (first_id(number) + '.status.json')).exists())):
                raise RuntimeError('V3 successor ID already exists')
            previous_completed = audit_existing_details(
                root, m, proof, first_cycle=first_cycle)
            if first_cycle:
                first = audit_failed_first_page(root, m, proof)
            else:
                first_before = m['first_auto']['audit_yield_cache'](proof['seedSha256'])
        except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
            path = root / STATUS_REL
            if path.exists():
                current = read_object(path)[1]
                if current.get('phase') == 'waiting' and current.get('kind') == 'mca-reviewed-interleave-v3':
                    blocked = {**current, 'phase': 'blocked', 'publishable': False,
                               'error': f'{type(error).__name__}: {error}',
                               'endedAtUtc': datetime.now(timezone.utc).isoformat()}
                    save_status(path, blocked)
                    return {'phase': 'blocked', 'error': blocked['error'],
                            'publishable': False}
            raise
        active = {**state, 'phase': 'running',
                  'stage': ('incremental-detail-controller' if first_cycle
                            else 'first-page-controller'),
                  'startedAtUtc': datetime.now(timezone.utc).isoformat()}
        save_status(root / STATUS_REL, active)
        try:
            if not first_cycle:
                first_limit, first_requests = 20, 20
                active.update(activeFirstPageRunId=first_id(number))
                save_status(root / STATUS_REL, active)
                child = runner([sys.executable, str(FIRST_COLLECTOR_PATH),
                                '--run-id', first_id(number), '--max-areas',
                                str(first_limit), '--max-requests', str(first_requests),
                                '--interval', '60', '--jitter', '10'],
                               cwd=PROJECT, check=False, timeout=3600)
                first = read_object(root / FIRST_REL / 'batch-runs' /
                                    (first_id(number) + '.status.json'))[1]
                if child.returncode not in (0, 1) or child.returncode != first.get('exitCode'):
                    raise RuntimeError('V3 first-page child failed; detail request not sent')
                m['first_auto']['verify_yield_checkpoint'](
                    first, proof['seedSha256'], first_before,
                    max_areas=first_limit, max_requests=first_requests)
                if (first.get('error') is not None or first.get('rateLimited') is not False
                        or first.get('exitCode') != 1):
                    raise RuntimeError('V3 first-page result not clean partial yield')
                _preflight(root, m)
                queue, done = _detail_cache(root, m, proof)
                previous_completed = len(done)
            detail_limit, detail_requests = (1, 6) if first_cycle else (12, 30)
            active.update(stage='incremental-detail-controller',
                          activeDetailRunId=detail_id(number))
            save_status(root / STATUS_REL, active)
            detail_child = runner([sys.executable, str(DETAIL_COLLECTOR_PATH),
                                   '--run-id', detail_id(number), '--max-ids',
                                   str(detail_limit), '--max-requests',
                                   str(detail_requests), '--interval', '60', '--jitter', '10'],
                                  cwd=PROJECT, check=False, timeout=3600)
            if detail_child.returncode not in (0, 1):
                raise RuntimeError('V3 detail child failed')
            detail = audit_detail_batch(
                root, m, detail_id(number), previous_completed=previous_completed,
                max_ids=detail_limit, max_requests=detail_requests)
            if detail.get('exitCode') != detail_child.returncode:
                raise RuntimeError('V3 detail exit differs from audited status')
            if (first_cycle and detail.get('newlySavedDetails', 0) == 0
                    or not first_cycle and first.get('newlySaved', 0) == 0
                    and detail.get('newlySavedDetails', 0) == 0):
                raise RuntimeError('V3 cycle made no verified list or detail progress')
            with m['fetcher']['exclusive_run_lock'](root):
                name, checkpoint_sha = freeze_cycle(
                    root, state, proof, number=number, first_status=first,
                    detail_status=detail)
            waiting = {**active, 'phase': 'waiting', 'stage': 'first-page-controller',
                       'completedCycles': number, 'checkpointName': name,
                       'checkpointSha256': checkpoint_sha,
                       'endedAtUtc': datetime.now(timezone.utc).isoformat()}
            save_status(root / STATUS_REL, waiting)
            verify_history(root, waiting, proof)
            active = waiting
            sync = runner([sys.executable, str(SYNC_PATH)], cwd=PROJECT,
                          check=False, timeout=600)
            if sync.returncode != 0:
                raise RuntimeError('V3 raw newdata mirror failed')
            return {'phase': 'waiting', 'cycle': number,
                    'newListPages': 0 if first_cycle else first['newlySaved'],
                    'newCompleteDetails': detail['newlySavedDetails'],
                    'checkpointSha256': checkpoint_sha, 'publishable': False}
        except (OSError, RuntimeError, ValueError, TypeError, KeyError,
                subprocess.SubprocessError) as error:
            blocked = {**active, 'phase': 'blocked', 'publishable': False,
                       'error': f'{type(error).__name__}: {error}',
                       'endedAtUtc': datetime.now(timezone.utc).isoformat()}
            save_status(root / STATUS_REL, blocked)
            return {'phase': 'blocked', 'error': blocked['error'], 'publishable': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--arm', action='store_true')
    action.add_argument('--once', action='store_true')
    args = parser.parse_args(argv)
    try:
        value = arm() if args.arm else run_once()
        print(json.dumps(value, ensure_ascii=False), flush=True)
        return 2 if value.get('phase') == 'blocked' else 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                          'error': f'{type(error).__name__}: {error}',
                          'requestsSent': 0}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
