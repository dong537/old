"""Resume the private MCA list/detail cycle after the audited -0009 failure.

This is a new generation. It never edits the V1 Stage, enable file, failed
batch, or V1 checkpoints. A separate, reviewed recovery proof is required.
One invocation runs at most one serial list/detail cycle and stops on any
uncertainty. It does not make the partial observation publishable.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
STATUS_REL = Path('batch-runs/interleave-v2.status.json')
CHECKPOINT_REL = Path('batch-runs/interleave-v2-checkpoints')
FIRST_REL = Path('national-area-first-pages-20261119')
DETAIL_REL = Path('national-incremental-details-20261119')
LEGACY_STAGE = Path('batch-runs/stage-handoff.status.json')
FIRST_PREFIX = 'firstpage-20261119-auto-'
DETAIL_PREFIX = 'inc-20261119-'
ATTEST_PATH = PROJECT / 'scripts/attest-mca-firstpage-0009-recovery.py'
LEGACY_PATH = PROJECT / 'scripts/run-mca-stage-handoff.py'
FIRST_AUTO_PATH = PROJECT / 'scripts/run-mca-area-first-pages-auto.py'
FIRST_COLLECTOR_PATH = PROJECT / 'scripts/collect-mca-area-first-pages.py'
DETAIL_COLLECTOR_PATH = PROJECT / 'scripts/collect-mca-incremental-details.py'
SYNC_PATH = PROJECT / 'scripts/sync-mca-newdata.py'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_object(path):
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{Path(path).name}: expected JSON object')
    return raw, value


def utc(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise RuntimeError('timestamp without timezone')
    return parsed.astimezone(timezone.utc)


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
    if not ATTEST_PATH.is_file():
        raise RuntimeError('reviewed -0009 recovery verifier missing')
    legacy = runpy.run_path(str(LEGACY_PATH), run_name='mca_v2_legacy_stage')
    return {
        'attest': runpy.run_path(str(ATTEST_PATH), run_name='mca_v2_attest'),
        'legacy': legacy,
        'first_auto': runpy.run_path(str(FIRST_AUTO_PATH), run_name='mca_v2_first_auto'),
        'tree': legacy['TREE_AUTO'],
        'fetcher': legacy['ROOT_RECAPTURE']['CORE'],
        'incremental': runpy.run_path(str(DETAIL_COLLECTOR_PATH),
                                      run_name='mca_v2_incremental'),
        'checkpoint': runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'),
                                     run_name='mca_v2_prior_checkpoint'),
    }


def implementation():
    # V1's own credential verifies every frozen V1 implementation file.
    return {name: sha((PROJECT / 'scripts' / name).read_bytes()) for name in (
        'run-mca-interleave-v2.py', 'attest-mca-firstpage-0009-recovery.py')}


def verify_original(root, m):
    root = Path(root)
    attestation_sha = m['attest']['verify_attestation'](root)
    proof = read_object(m['attest']['attestation_path'](root))[1]
    stage_raw, stage = read_object(root / LEGACY_STAGE)
    if (sha(stage_raw) != proof.get('oldStageStatusSha256')
            or stage.get('phase') != 'blocked'
            or stage.get('stage') != 'first-page-controller'
            or stage.get('activeFirstPageRunId') != FIRST_PREFIX + '0009'
            or stage.get('firstPageExitCode') != 2
            or stage.get('completedCycles') != 3
            or stage.get('interleaveCheckpointName') != proof.get('oldCheckpointName')
            or stage.get('interleaveCheckpointSha256') != proof.get('oldCheckpointSha256')
            or stage.get('publishable') is not False):
        raise RuntimeError('V1 blocked Stage differs from frozen recovery')
    enable = root / m['legacy']['INTERLEAVE_ENABLE']
    if sha(enable.read_bytes()) != proof.get('oldEnableSha256'):
        raise RuntimeError('V1 enable bytes differ from frozen recovery')
    m['legacy']['verify_interleave_enable'](root)
    if m['checkpoint']['_verify_chain'](
            root, proof['oldCheckpointName'], proof['oldCheckpointSha256']) != 3:
        raise RuntimeError('V1 three-cycle chain differs from frozen recovery')
    return proof, attestation_sha


def checkpoint_paths(root, number):
    base = Path(root) / CHECKPOINT_REL / f'cycle-{number:04d}'
    return (base.with_suffix('.json'),
            base.with_name(base.name + '.first-manifest.json'),
            base.with_name(base.name + '.detail-manifest.json'))


def verify_history(root, state, proof):
    count = state.get('completedCycles')
    if type(count) is not int or not 0 <= count < 9990:
        raise RuntimeError('V2 cycle count invalid')
    previous_sha = proof['oldCheckpointSha256']
    seed_count = proof.get('seedCount')
    if type(seed_count) is not int:
        seed_count = read_object(Path(root) / 'national-area-tree-seeds-20261119.json')[1]['seedCount']
    previous_pending = seed_count - proof['savedPageCount']
    old_cycle = read_object(
        Path(root) / 'batch-runs/interleave-checkpoints/cycle-0003.json')[1]
    previous_details = old_cycle['completedDetailCount']
    if count == 0:
        prior_detail = Path(root) / 'batch-runs/interleave-checkpoints/cycle-0003.detail-manifest.json'
        live_detail = Path(root) / DETAIL_REL / 'manifest.json'
        if live_detail.read_bytes() != prior_detail.read_bytes():
            raise RuntimeError('V1 detail manifest drifted before V2 first cycle')
    for number in range(1, count + 1):
        path, first_snapshot, detail_snapshot = checkpoint_paths(root, number)
        raw, saved = read_object(path)
        expected_first = FIRST_PREFIX + f'{number + 9:04d}'
        expected_detail = DETAIL_PREFIX + f'{number + 3:04d}'
        first_raw, first = read_object(
            Path(root) / FIRST_REL / 'batch-runs' / f'{expected_first}.status.json')
        detail_raw, detail = read_object(
            Path(root) / DETAIL_REL / 'batch-runs' / f'{expected_detail}.status.json')
        first_manifest = first_snapshot.read_bytes()
        detail_manifest = detail_snapshot.read_bytes()
        first_view = json.loads(first_manifest)
        detail_view = json.loads(detail_manifest)
        if (saved.get('schemaVersion') != 1
                or saved.get('kind') != 'mca-interleave-v2-cycle'
                or saved.get('cycleNumber') != number
                or saved.get('priorCheckpointSha256') != previous_sha
                or saved.get('recoveryAttestationSha256') != state['recoveryAttestationSha256']
                or saved.get('implementationSha256') != state['implementationSha256']
                or saved.get('firstPageRunId') != expected_first
                or saved.get('detailRunId') != expected_detail
                or saved.get('fileSha256') != {
                    'firstStatus': sha(first_raw), 'detailStatus': sha(detail_raw),
                    'firstManifest': sha(first_manifest),
                    'detailManifest': sha(detail_manifest)}
                or saved.get('nationalComplete') is not False
                or saved.get('publishable') is not False
                or first.get('phase') != 'finished' or first.get('exitCode') not in (0, 1)
                or first.get('error') is not None or first.get('rateLimited') is not False
                or first.get('runId') != expected_first
                or detail.get('phase') != 'finished' or detail.get('exitCode') not in (0, 1)
                or detail.get('error') is not None or detail.get('rateLimited') is not False
                or detail.get('runId') != expected_detail
                or type(first.get('pendingAreas')) is not int
                or not 0 <= first['pendingAreas'] <= previous_pending
                or type(detail.get('completedDetailCount')) is not int
                or detail['completedDetailCount'] < previous_details
                or saved.get('pendingAreas') != first['pendingAreas']
                or saved.get('completedDetailCount') != detail['completedDetailCount']
                or first.get('sourceSeedSha256') != proof['seedSha256']
                or first_view.get('sourceSeedSha256') != proof['seedSha256']
                or first_view.get('pendingAreaCount') != first['pendingAreas']
                or first_view.get('publishable') is not False
                or detail_view.get('sourceFirstPageManifestSha256') != sha(first_manifest)
                or detail_view.get('completedDetailCount') != detail['completedDetailCount']
                or detail_view.get('publishable') is not False):
            raise RuntimeError(f'V2 checkpoint {number} changed or invalid')
        previous_sha = sha(raw)
        previous_pending = first['pendingAreas']
        previous_details = detail['completedDetailCount']
    if count:
        path, first_snapshot, detail_snapshot = checkpoint_paths(root, count)
        if (state.get('checkpointName') != path.name
                or state.get('checkpointSha256') != sha(path.read_bytes())
                or (Path(root) / FIRST_REL / 'manifest.json').read_bytes()
                != first_snapshot.read_bytes()
                or (Path(root) / DETAIL_REL / 'manifest.json').read_bytes()
                != detail_snapshot.read_bytes()):
            raise RuntimeError('V2 live manifest or state pointer drifted')
    else:
        if state.get('checkpointName') is not None or state.get('checkpointSha256') is not None:
            raise RuntimeError('V2 initial checkpoint pointer invalid')
    return previous_sha


def _stop_present(root):
    root = Path(root)
    return any((root / name).exists() for name in (
        'batch-runs/stage-handoff.stop',
        'batch-runs/interleave-v2.stop',
        'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop'))


def _preflight(root, m):
    if _stop_present(root):
        raise RuntimeError('MCA stop file present')
    with m['tree']['controller_lock'](Path(root) / 'batch-runs'):
        with m['fetcher']['exclusive_run_lock'](root):
            m['fetcher']['enforce_site_cooldown'](root)
            m['first_auto']['COLLECTOR']['require_hourly_ledger'](root)
            now = datetime.now(timezone.utc)
            next_at = m['tree']['next_available_utc'](root, now)
            # Each fresh child process needs its own clock HEAD. Reserve room
            # for one list page (HEAD + POST) and one detail (HEAD + 2 POSTs).
            # The collector still owns the authoritative per-request booking.
            ledger = read_object(Path(root) / 'hourly-request-budget.json')[1]
            recent = sorted(utc(value) for value in ledger['requestStartedAtUtc']
                            if utc(value) > now - timedelta(hours=1))
            if len(recent) > 55:
                next_at = max(next_at, recent[len(recent) - 55 - 1] + timedelta(seconds=3602))
    return next_at


def audit_existing_details(root, m, proof, *, require_current_source=False):
    """Reject missing or changed detail evidence before a new list request."""
    root = Path(root)
    incremental = m['incremental']
    queue = incremental['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / FIRST_REL)
    completed, _bindings = incremental['scan_incremental_cache'](root / DETAIL_REL, queue)
    manifest = read_object(root / DETAIL_REL / 'manifest.json')[1]
    if (manifest.get('sourceSeedSha256') != proof['seedSha256']
            or type(manifest.get('completedDetailCount')) is not int
            or manifest['completedDetailCount'] != len(completed)
            or type(manifest.get('completedAreaCount')) is not int
            or not 0 < manifest['completedAreaCount'] <= queue['completedAreaCount']
            or manifest.get('publishable') is not False
            or (require_current_source and (
                manifest['completedAreaCount'] != queue['completedAreaCount']
                or manifest.get('sourceInventorySha256') != queue['sourceInventorySha256']
                or manifest.get('sourceFirstPageManifestSha256')
                != queue['sourceFirstPageManifestSha256']))):
        raise RuntimeError('existing detail manifest differs from audited raw cache')
    return len(completed)


def arm(root=ROOT):
    root = Path(root)
    m = modules()
    with m['fetcher']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        if (root / STATUS_REL).exists():
            raise RuntimeError('V2 state already exists; no overwrite')
        proof, attestation_sha = verify_original(root, m)
        _preflight(root, m)
        if any((root / path).exists() for path in (
                FIRST_REL / 'batch-runs' / (FIRST_PREFIX + '0010.status.json'),
                DETAIL_REL / 'batch-runs' / (DETAIL_PREFIX + '0004.status.json'))):
            raise RuntimeError('V2 successor exists before arm')
        value = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v2',
            'phase': 'waiting', 'stage': 'first-page-controller',
            'armedAtUtc': datetime.now(timezone.utc).isoformat(),
            'recoveryAttestationSha256': attestation_sha,
            'oldStageStatusSha256': proof['oldStageStatusSha256'],
            'oldCheckpointSha256': proof['oldCheckpointSha256'],
            'implementationSha256': implementation(),
            'completedCycles': 0, 'checkpointName': None, 'checkpointSha256': None,
            'nationalComplete': False, 'publishable': False,
        }
        verify_history(root, value, proof)
        save_status(root / STATUS_REL, value, first=True)
    return value


def freeze_cycle(root, state, proof, *, number, first_status, detail_status):
    root = Path(root)
    first_id = FIRST_PREFIX + f'{number + 9:04d}'
    detail_id = DETAIL_PREFIX + f'{number + 3:04d}'
    first_path = root / FIRST_REL / 'batch-runs' / f'{first_id}.status.json'
    detail_path = root / DETAIL_REL / 'batch-runs' / f'{detail_id}.status.json'
    first_raw, first = read_object(first_path)
    detail_raw, detail = read_object(detail_path)
    if (first != first_status or detail != detail_status
            or first.get('runId') != first_id or detail.get('runId') != detail_id):
        raise RuntimeError('child status changed before V2 freeze')
    first_live = root / FIRST_REL / 'manifest.json'
    detail_live = root / DETAIL_REL / 'manifest.json'
    first_manifest = first_live.read_bytes()
    detail_manifest = detail_live.read_bytes()
    first_value = json.loads(first_manifest)
    detail_value = json.loads(detail_manifest)
    if (first_value.get('pendingAreaCount') != first['pendingAreas']
            or detail_value.get('completedDetailCount') != detail['completedDetailCount']
            or detail_value.get('sourceFirstPageManifestSha256') != sha(first_manifest)
            or first_value.get('publishable') is not False
            or detail_value.get('publishable') is not False):
        raise RuntimeError('V2 child manifests disagree')
    path, first_snapshot, detail_snapshot = checkpoint_paths(root, number)
    if any(item.exists() for item in (path, first_snapshot, detail_snapshot)):
        raise RuntimeError('V2 checkpoint already exists')
    prior = state['checkpointSha256'] or proof['oldCheckpointSha256']
    payload = {
        'schemaVersion': 1, 'kind': 'mca-interleave-v2-cycle',
        'cycleNumber': number, 'priorCheckpointSha256': prior,
        'recoveryAttestationSha256': state['recoveryAttestationSha256'],
        'implementationSha256': state['implementationSha256'],
        'firstPageRunId': first_id, 'detailRunId': detail_id,
        'pendingAreas': first['pendingAreas'],
        'completedDetailCount': detail['completedDetailCount'],
        'fileSha256': {
            'firstStatus': sha(first_raw), 'detailStatus': sha(detail_raw),
            'firstManifest': sha(first_manifest), 'detailManifest': sha(detail_manifest)},
        'nationalComplete': False, 'publishable': False,
    }
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    exclusive(first_snapshot, first_manifest)
    exclusive(detail_snapshot, detail_manifest)
    if first_live.read_bytes() != first_manifest or detail_live.read_bytes() != detail_manifest:
        raise RuntimeError('live manifest changed during V2 freeze')
    exclusive(path, raw)
    return path.name, sha(raw)


def run_once(root=ROOT, *, runner=subprocess.run):
    root = Path(root)
    try:
        m = modules()
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, SyntaxError) as error:
        # The verifier itself can disappear or fail to load. Use the frozen
        # site's local lock helper to stop a previously armed V2 generation.
        fetcher = runpy.run_path(
            str(PROJECT / 'scripts/fetch-mca-institutions.py'),
            run_name='mca_v2_load_failure_lock')
        with fetcher['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
            path = root / STATUS_REL
            if path.exists():
                state = read_object(path)[1]
                if state.get('phase') == 'waiting' and state.get('kind') == 'mca-reviewed-interleave-v2':
                    blocked = {**state, 'phase': 'blocked', 'publishable': False,
                               'error': f'{type(error).__name__}: {error}',
                               'endedAtUtc': datetime.now(timezone.utc).isoformat()}
                    save_status(path, blocked)
                    return {'phase': 'blocked', 'error': blocked['error'], 'publishable': False}
        raise
    with m['fetcher']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        try:
            proof, attestation_sha = verify_original(root, m)
            _raw, state = read_object(root / STATUS_REL)
            if (state.get('kind') != 'mca-reviewed-interleave-v2'
                    or state.get('phase') != 'waiting'
                    or state.get('stage') != 'first-page-controller'
                    or state.get('recoveryAttestationSha256') != attestation_sha
                    or state.get('oldStageStatusSha256') != proof['oldStageStatusSha256']
                    or state.get('oldCheckpointSha256') != proof['oldCheckpointSha256']
                    or state.get('implementationSha256') != implementation()
                    or state.get('publishable') is not False):
                raise RuntimeError('V2 waiting state or implementation differs')
            verify_history(root, state, proof)
            now = datetime.now(timezone.utc)
            earliest = utc(proof['earliestResumeAtUtc'])
            if now < earliest:
                return {'phase': 'waiting', 'resumeAtUtc': earliest.isoformat(), 'requestsSent': 0}
            next_at = _preflight(root, m)
            if next_at > datetime.now(timezone.utc):
                return {'phase': 'waiting', 'resumeAtUtc': next_at.isoformat(), 'requestsSent': 0}
            number = state['completedCycles'] + 1
            first_id = FIRST_PREFIX + f'{number + 9:04d}'
            detail_id = DETAIL_PREFIX + f'{number + 3:04d}'
            if any((root / path).exists() for path in (
                    FIRST_REL / 'batch-runs' / (first_id + '.status.json'),
                    DETAIL_REL / 'batch-runs' / (detail_id + '.status.json'))):
                raise RuntimeError('V2 successor ID already exists')
            first_limit = 1 if number == 1 else 20
            first_requests = 2 if number == 1 else 20
            detail_limit = 1 if number == 1 else 12
            detail_requests = 6 if number == 1 else 30
            first_before = m['first_auto']['audit_yield_cache'](proof['seedSha256'])
            audit_existing_details(
                root, m, proof, require_current_source=state['completedCycles'] > 0)
        except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
            status_path = root / STATUS_REL
            if status_path.exists():
                current = read_object(status_path)[1]
                if current.get('phase') == 'waiting' and current.get('kind') == 'mca-reviewed-interleave-v2':
                    blocked = {**current, 'phase': 'blocked', 'publishable': False,
                               'error': f'{type(error).__name__}: {error}',
                               'endedAtUtc': datetime.now(timezone.utc).isoformat()}
                    save_status(status_path, blocked)
                    return {'phase': 'blocked', 'error': blocked['error'], 'publishable': False}
            raise
        active = {**state, 'phase': 'running', 'stage': 'first-page-controller',
                  'activeFirstPageRunId': first_id,
                  'startedAtUtc': now.isoformat()}
        save_status(root / STATUS_REL, active)
        try:
            child = runner([sys.executable, str(FIRST_COLLECTOR_PATH),
                            '--run-id', first_id, '--max-areas', str(first_limit),
                            '--max-requests', str(first_requests), '--interval', '60',
                            '--jitter', '10'], cwd=PROJECT, check=False, timeout=3600)
            first = read_object(root / FIRST_REL / 'batch-runs' / (first_id + '.status.json'))[1]
            if child.returncode not in (0, 1) or child.returncode != first.get('exitCode'):
                raise RuntimeError('V2 first-page child failed; detail request not sent')
            m['first_auto']['verify_yield_checkpoint'](
                first, proof['seedSha256'], first_before,
                max_areas=first_limit, max_requests=first_requests)
            if first.get('error') is not None or first.get('rateLimited') is not False:
                raise RuntimeError('V2 first-page result not clean')
            if first['exitCode'] == 0:
                raise RuntimeError('V2 all first pages reached; final queue requires review')
            _preflight(root, m)
            runtime = m['legacy']['interleave_modules']()
            incremental = runtime['incremental']
            queue = incremental['build_partial_queue'](
                root / 'national-area-tree-seeds-20261119.json',
                root / 'area-tree-20261119', root / FIRST_REL)
            done, _bindings = incremental['scan_incremental_cache'](root / DETAIL_REL, queue)
            previous_completed = len(done)
            active.update(stage='incremental-detail-controller',
                          activeDetailRunId=detail_id)
            save_status(root / STATUS_REL, active)
            detail_child = runner([sys.executable, str(DETAIL_COLLECTOR_PATH),
                                   '--run-id', detail_id, '--max-ids', str(detail_limit),
                                   '--max-requests', str(detail_requests), '--interval', '60',
                                   '--jitter', '10'], cwd=PROJECT, check=False, timeout=3600)
            if detail_child.returncode not in (0, 1):
                raise RuntimeError('V2 detail child failed')
            detail = m['legacy']['audit_interleave_details'](
                root, runtime, detail_id, previous_completed=previous_completed,
                max_ids=detail_limit, max_requests=detail_requests)
            if detail.get('exitCode') != detail_child.returncode:
                raise RuntimeError('V2 detail child exit differs from audited status')
            if first.get('newlySaved', 0) == 0 and detail.get('newlySavedDetails', 0) == 0:
                raise RuntimeError('V2 cycle made no verified list or detail progress')
            with m['fetcher']['exclusive_run_lock'](root):
                name, digest = freeze_cycle(
                    root, state, proof, number=number,
                    first_status=first, detail_status=detail)
            waiting = {**active, 'phase': 'waiting', 'stage': 'first-page-controller',
                       'completedCycles': number, 'checkpointName': name,
                       'checkpointSha256': digest,
                       'endedAtUtc': datetime.now(timezone.utc).isoformat()}
            save_status(root / STATUS_REL, waiting)
            verify_history(root, waiting, proof)
            # A subsequent mirror failure must retain the completed cycle's
            # immutable pointer rather than reverting to the running state.
            active = waiting
            sync = runner([sys.executable, str(SYNC_PATH)], cwd=PROJECT,
                          check=False, timeout=600)
            if sync.returncode != 0:
                raise RuntimeError('V2 raw newdata mirror failed')
            return {'phase': 'waiting', 'cycle': number,
                    'newListPages': first['newlySaved'],
                    'newCompleteDetails': detail['newlySavedDetails'],
                    'checkpointSha256': digest, 'publishable': False}
        except (OSError, ValueError, RuntimeError, TypeError, KeyError,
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
        result = arm() if args.arm else run_once()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result.get('phase') == 'blocked' else 0
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                          'error': f'{type(error).__name__}: {error}',
                          'requestsSent': 0}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
