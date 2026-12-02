"""Versioned MCA continuation after the independently attested V4 cycle 8.

The first V5 cycle recovers only the missing detail stage. Later cycles can
collect new first pages followed by dual-endpoint detail batches. This module
never changes the blocked V4 state or its emergency stop evidence.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
V4 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v4-continuation.py'),
                    run_name='mca_v5_prior_readonly')
ATTEST = runpy.run_path(str(PROJECT / 'scripts/attest-mca-cycle8-recovery-v5.py'),
                        run_name='mca_v5_recovery_attestation_readonly')
PROBE = runpy.run_path(str(PROJECT / 'scripts/mca-windows-probe-v5.py'),
                       run_name='mca_v5_runtime_probe_readonly')
ROOT, MIRROR = V4['ROOT'], V4['MIRROR']
ATTEST_PATH = ATTEST['ATTEST_PATH']
STATUS_REL = Path('batch-runs/interleave-v5-continuation.status.json')
CHECKPOINT_DIR = Path('batch-runs/interleave-v5-continuation-checkpoints')
STOP_REL = Path('batch-runs/interleave-v5-continuation.stop')
FIRST_REL, DETAIL_REL = V4['V3']['FIRST_REL'], V4['V3']['DETAIL_REL']


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def read(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: JSON object required')
    return raw, value


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_ids(number: int) -> tuple[str | None, str]:
    if type(number) is not int or not 1 <= number < 9990:
        raise ValueError('V5 cycle number invalid')
    first = None if number == 1 else f'firstpage-20261119-auto-{number + 21:04d}'
    detail = f'inc-20261119-{number + 15:04d}'
    return first, detail


def cycle_paths(root: Path, number: int) -> dict[str, Path]:
    if type(number) is not int or not 1 <= number < 9990:
        raise ValueError('V5 cycle number invalid')
    base = Path(root) / CHECKPOINT_DIR / f'cycle-{number:04d}'
    return {
        'checkpoint': base.with_suffix('.json'),
        'firstManifest': base.with_name(base.name + '.first-manifest.json'),
        'detailManifest': base.with_name(base.name + '.detail-manifest.json'),
        'ledgerBefore': base.with_name(base.name + '.ledger-before.json'),
        'ledgerFirst': base.with_name(base.name + '.ledger-first.json'),
        'ledgerFinal': base.with_name(base.name + '.ledger-final.json'),
        'waitingStatus': base.with_name(base.name + '.waiting-status.json'),
        'mirrorReceipt': base.with_name(base.name + '.mirror-receipt.json'),
    }


def capacity_plan(slots: list[datetime], now: datetime, *, pending: int,
                  max_areas: int, max_ids: int, detail_only: bool) -> dict | None:
    if (type(pending) is not int or not 0 <= pending <= 3289
            or type(max_areas) is not int or not 1 <= max_areas <= 19
            or type(max_ids) is not int or not 1 <= max_ids <= 5
            or type(detail_only) is not bool or now.tzinfo is None
            or slots != sorted(set(slots))
            or any(slot.tzinfo is None for slot in slots)):
        raise ValueError('invalid bounded V5 continuation plan')
    first_areas = 0 if detail_only else min(max_areas, pending)
    first_cap = first_areas + 1 if first_areas else 0
    detail_cap = max(6, 5 * max_ids + 1)
    recent = sum(slot > now - timedelta(hours=1) for slot in slots)
    available = 60 - recent
    if available < first_cap + detail_cap:
        return None
    return {'firstAreaCap': first_areas, 'firstRequestCap': first_cap,
            'detailIdCap': max_ids, 'detailRequestCap': detail_cap,
            'available': available}


def quiet_runtime(observation: dict) -> None:
    if (not isinstance(observation, dict)
            or not isinstance(observation.get('tasks'), dict)
            or set(observation['tasks']) != set(PROBE['TASK_NAMES'])
            or any(value != 'Disabled'
                   for value in observation['tasks'].values())):
        raise RuntimeError('nine MCA tasks must be Disabled')
    if observation.get('processes') != []:
        raise RuntimeError('MCA collection process is present or unknown')


def report(phase: str, **fields) -> dict:
    return {'schemaVersion': 1, 'kind': 'mca-v5-continuation',
            'phase': phase, **fields,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}


def implementation() -> dict[str, str]:
    hashes = V4['implementation']()
    for name in ('run-mca-interleave-v5-continuation.py',
                 'mca-windows-probe-v5.py',
                 'attest-mca-cycle8-recovery-v5.py'):
        hashes[name] = sha((PROJECT / 'scripts' / name).read_bytes())
    return hashes


def _proof_bytes(proof: dict, stem: str) -> bytes:
    encoded = proof.get(stem + 'RawBase64')
    digest = proof.get(stem + 'Sha256')
    if not isinstance(encoded, str) or not isinstance(digest, str):
        raise RuntimeError(f'{stem}: proof bytes absent')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as error:
        raise RuntimeError(f'{stem}: proof bytes invalid') from error
    if sha(raw) != digest:
        raise RuntimeError(f'{stem}: proof SHA mismatch')
    return raw


def load_proof(root: Path, mirror: Path, *, initial: bool) -> tuple[dict, str]:
    raw, proof = read(ATTEST_PATH)
    if (raw != canonical(proof)
            or proof.get('schemaVersion') != 1
            or proof.get('kind') != 'mca-v5-cycle8-recovery-attestation'
            or proof.get('savedPageCount') != 205
            or proof.get('completedDetailCount') != 58
            or proof.get('firstPageRunId') != 'firstpage-20261119-auto-0022'
            or not isinstance(proof.get('attestedAtUtc'), str)
            or any(proof.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('V5 recovery attestation invalid')
    frozen = {
        'v4BlockedStatus': root / V4['STATUS_REL'],
        'schedulerStop': root / ATTEST['STOP_REL'],
        'firstPageStatus': root / FIRST_REL / 'batch-runs' /
                           (proof['firstPageRunId'] + '.status.json'),
    }
    for stem, path in frozen.items():
        if path.read_bytes() != _proof_bytes(proof, stem):
            raise RuntimeError(f'{stem}: historical original changed')
    for stem, relative in (('firstManifest', FIRST_REL / 'manifest.json'),
                           ('detailManifest', DETAIL_REL / 'manifest.json'),
                           ('recoveryLedger', Path('hourly-request-budget.json'))):
        prior_raw = _proof_bytes(proof, stem)
        if initial and (root / relative).read_bytes() != prior_raw:
            raise RuntimeError(f'{stem}: recovery baseline changed')
    added = proof.get('addedPageSha256')
    if not isinstance(added, dict) or len(added) != 10:
        raise RuntimeError('cycle 8 added page inventory invalid')
    for name, digest in added.items():
        relative = Path(name)
        if (relative.is_absolute() or '..' in relative.parts
                or relative.parts[:1] != FIRST_REL.parts[:1]
                or len(relative.parts) != 4
                or relative.parts[2] != 'pages'
                or relative.name != '00001.json'
                or not isinstance(digest, str)
                or sha((root / relative).read_bytes()) != digest):
            raise RuntimeError('cycle 8 first-page original changed')
    paths7 = V4['cycle_paths'](root, 7)
    if (sha(paths7['checkpoint'].read_bytes()) != proof.get('cycle7CheckpointSha256')
            or sha(paths7['mirrorReceipt'].read_bytes()) !=
            proof.get('cycle7ReceiptSha256')):
        raise RuntimeError('frozen cycle 7 boundary changed')
    snapshot_sha = proof.get('cycle7MirrorSnapshotSha256')
    if (not isinstance(snapshot_sha, str) or len(snapshot_sha) != 64
            or sha((mirror / 'snapshots' / (snapshot_sha + '.json')).read_bytes())
            != snapshot_sha):
        raise RuntimeError('cycle 7 private mirror snapshot changed')
    if initial:
        bundle = ATTEST['load_cycle8'](root, mirror)
        expected = {**ATTEST['validate_cycle8'](bundle),
                    'attestedAtUtc': proof['attestedAtUtc']}
        if proof != expected:
            raise RuntimeError('V5 proof differs from original source audit')
    else:
        prior, _inventory, _frozen = ATTEST['frozen_cycle7'](root, mirror)
        if (prior.get('checkpointSha256') != proof['cycle7CheckpointSha256']
                or prior.get('mirrorSnapshotSha256') != snapshot_sha
                or prior.get('savedPageCount') != 195
                or prior.get('completedDetailCount') != 58):
            raise RuntimeError('frozen cycle 7 chain changed')
    return proof, sha(raw)


def require_stop_and_cooldown(root: Path, proof: dict) -> None:
    old_stop = ATTEST['STOP_REL']
    if sha((root / old_stop).read_bytes()) != proof['schedulerStopSha256']:
        raise RuntimeError('V4 emergency stop changed')
    for candidate in (*V4['STOP_FILES'], STOP_REL):
        relative = Path(candidate)
        if relative != old_stop and (root / relative).exists():
            raise RuntimeError('another MCA stop file is present')
    V4['FIRST']['FETCHER']['enforce_site_cooldown'](root)


def check(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None,
          max_areas: int = 1, max_ids: int = 1,
          scheduler_parent_pid: int | None = None,
          scheduler_allowed_modes: tuple[str, ...] = ('run',)) -> dict:
    """Read-only V5 admission; all checks are repeated under three locks by run_once."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT or mirror != MIRROR:
        raise RuntimeError('V5 source or private mirror root differs')
    observation = (runtime() if runtime is not None else
                   PROBE['observe_quiet_runtime'](
                       scheduler_parent_pid=scheduler_parent_pid,
                       scheduler_allowed_modes=scheduler_allowed_modes))
    quiet_runtime(observation)
    status_path = root / STATUS_REL
    proof, proof_sha = load_proof(root, mirror, initial=not status_path.exists())
    require_stop_and_cooldown(root, proof)
    if status_path.exists():
        _status_raw, state = read(status_path)
        if state.get('phase') not in ('waiting', 'first_pages_complete'):
            raise RuntimeError('V5 continuation blocked or unfinished')
        previous = verify_history(root, mirror, proof, proof_sha, state)
        V4['require_mirror_pointer'](mirror, previous['mirrorSnapshotSha256'])
        number = previous['completedCycles'] + 1
    else:
        V4['require_mirror_pointer'](
            mirror, proof['cycle7MirrorSnapshotSha256'])
        previous = {'checkpointSha256': proof['cycle7CheckpointSha256'],
                    'mirrorSnapshotSha256': proof['cycle7MirrorSnapshotSha256'],
                    'savedPageCount': 205, 'completedDetailCount': 58,
                    'completedCycles': 0,
                    'cumulativeRequestSlots': (proof['priorRequestSlots']
                                               + proof['firstRequestSlots'])}
        number = 1
    first_id, detail_id = run_ids(number)
    paths = cycle_paths(root, number)
    if (any(path.exists() for path in paths.values())
            or (root / DETAIL_REL / 'batch-runs' /
                (detail_id + '.status.json')).exists()
            or (first_id is not None and (root / FIRST_REL / 'batch-runs' /
                (first_id + '.status.json')).exists())):
        raise RuntimeError('V5 successor ID or checkpoint already exists')
    _seeds, observations, seed_sha, ordered = V4['source_audit'](root)
    if (seed_sha != proof['seedSha256']
            or len(observations) != previous['savedPageCount']):
        raise RuntimeError('first-page cache differs from V5 boundary')
    modules = V4['V3']['modules']()
    queue, completed, _ = V4['detail_audit'](root, modules)
    if len(completed) != previous['completedDetailCount']:
        raise RuntimeError('detail cache differs from V5 boundary')
    ledger_raw, slots = V4['ledger'](root)
    if number == 1 and sha(ledger_raw) != proof['recoveryLedgerSha256']:
        raise RuntimeError('recovery shared ledger changed')
    if len(observations) == len(ordered):
        return report('first_pages_complete', cycle=number,
                      savedPageCount=len(observations),
                      completedDetailCount=len(completed),
                      priorCheckpointSha256=previous['checkpointSha256'],
                      priorMirrorSnapshotSha256=previous['mirrorSnapshotSha256'],
                      cumulativeRequestSlots=previous['cumulativeRequestSlots'],
                      requestsSent=0)
    plan = capacity_plan(slots, datetime.now(timezone.utc),
                         pending=len(ordered) - len(observations),
                         max_areas=max_areas, max_ids=max_ids,
                         detail_only=number == 1)
    if plan is None:
        return report('waiting_capacity', cycle=number,
                      savedPageCount=len(observations),
                      completedDetailCount=len(completed),
                      priorCheckpointSha256=previous['checkpointSha256'],
                      priorMirrorSnapshotSha256=previous['mirrorSnapshotSha256'],
                      cumulativeRequestSlots=previous['cumulativeRequestSlots'],
                      requestsSent=0)
    return report('ready', cycle=number,
                  attestationSha256=proof_sha,
                  priorCheckpointSha256=previous['checkpointSha256'],
                  priorMirrorSnapshotSha256=previous['mirrorSnapshotSha256'],
                  priorSavedPageCount=len(observations),
                  priorCompletedDetailCount=len(completed),
                  savedPageCount=len(observations),
                  completedDetailCount=len(completed),
                  cumulativeRequestSlots=previous['cumulativeRequestSlots'],
                  firstRunId=first_id, detailRunId=detail_id,
                  seedSha256=seed_sha, **plan, requestsSent=0)


def history(root: Path = ROOT, *, mirror: Path = MIRROR,
            scheduler_parent_pid: int | None = None,
            runtime=None) -> dict:
    """Replay the recovery boundary and each frozen V5 cycle without site I/O."""
    admission = check(
        root, mirror=mirror, runtime=runtime, max_areas=1, max_ids=1,
        scheduler_parent_pid=scheduler_parent_pid,
        scheduler_allowed_modes=('run', 'preflight', 'adopt-current'))
    status_path = Path(root).resolve() / STATUS_REL
    if status_path.exists():
        _raw, state = read(status_path)
        expected_cycle = state['completedCycles'] + 1
        if expected_cycle != admission['cycle']:
            raise RuntimeError('V5 state changed during history check')
        phase = ('verified_first_pages_complete'
                 if state['phase'] == 'first_pages_complete'
                 else 'verified_waiting')
        completed = state['completedCycles']
    else:
        phase, completed = 'verified_recovery_baseline', 0
    return report(
        phase, cycle=admission['cycle'], completedCycles=completed,
        savedPageCount=admission['savedPageCount'],
        completedDetailCount=admission['completedDetailCount'],
        checkpointSha256=admission['priorCheckpointSha256'],
        mirrorSnapshotSha256=admission['priorMirrorSnapshotSha256'],
        cumulativeRequestSlots=admission['cumulativeRequestSlots'],
        requestsSent=0)


def freeze_cycle(root: Path, ready: dict, first_raw: bytes, detail_raw: bytes,
                 first_manifest: bytes, detail_manifest: bytes,
                 ledger_before: bytes, ledger_first: bytes, ledger_final: bytes,
                 added_sources: dict[str, str], *, completed_detail_count: int,
                 first_outcome: str,
                 detail_queue_complete: bool = False,
                 implementation_sha: dict[str, str]) -> tuple[dict, str]:
    """Create immutable V5 evidence, without treating cycle 8 pages as new."""
    number = ready['cycle']
    first = json.loads(first_raw)
    detail = json.loads(detail_raw)
    if (detail.get('runId') != ready['detailRunId']
            or detail.get('phase') != 'finished'
            or detail.get('error') is not None
            or detail.get('rateLimited') is not False
            or detail.get('exitCode') not in (0, 1)
            or type(detail.get('newlySavedDetails')) is not int
            or not 0 <= detail['newlySavedDetails'] <= ready['detailIdCap']
            or detail.get('completedDetailCount') != completed_detail_count
            or completed_detail_count != (ready['priorCompletedDetailCount']
                                          + detail['newlySavedDetails'])
            or type(detail.get('requestsThisRun')) is not int
            or not 0 <= detail['requestsThisRun'] <= ready['detailRequestCap']):
        raise RuntimeError('V5 detail child cannot be frozen')
    if number == 1:
        if (ready.get('firstRunId') is not None
                or ready.get('firstRequestCap') != 0
                or first_outcome != 'detail_recovery'
                or first.get('runId') != 'firstpage-20261119-auto-0022'
                or ledger_before != ledger_first):
            raise RuntimeError('V5 recovery cannot replay cycle 8 first pages')
        new_pages, first_requests = 0, 0
    else:
        if (first_outcome not in ('partial', 'complete')
                or first.get('runId') != ready['firstRunId']
                or first.get('phase') != 'finished'
                or first.get('error') is not None
                or first.get('rateLimited') is not False
                or first.get('exitCode') not in (0, 1)
                or type(first.get('newlySaved')) is not int
                or not 1 <= first['newlySaved'] <= ready['firstAreaCap']
                or type(first.get('requestsThisRun')) is not int
                or not first['newlySaved'] <= first['requestsThisRun']
                <= ready['firstRequestCap']):
            raise RuntimeError('V5 first-page child cannot be frozen')
        new_pages = first['newlySaved']
        first_requests = first['requestsThisRun']
    if (detail['newlySavedDetails'] == 0
            and (number == 1 or not detail_queue_complete
                 or new_pages == 0 or detail['exitCode'] != 0
                 or detail['requestsThisRun'] != 0
                 or ledger_first != ledger_final)):
        raise RuntimeError('V5 zero-detail child is not a clean complete queue')
    if (not isinstance(added_sources, dict) or not added_sources
            or not isinstance(implementation_sha, dict)
            or not implementation_sha):
        raise RuntimeError('V5 checkpoint source or implementation absent')
    for name, digest in added_sources.items():
        relative = Path(name)
        if (relative.is_absolute() or '..' in relative.parts
                or not relative.parts
                or relative.parts[0] not in (FIRST_REL.name, DETAIL_REL.name)
                or relative.suffix != '.json'
                or not isinstance(digest, str) or len(digest) != 64
                or sha((root / relative).read_bytes()) != digest):
            raise RuntimeError('V5 new raw source changed before freeze')
    files = {
        'firstStatus': first_raw, 'detailStatus': detail_raw,
        'firstManifest': first_manifest, 'detailManifest': detail_manifest,
        'ledgerBefore': ledger_before, 'ledgerFirst': ledger_first,
        'ledgerFinal': ledger_final,
    }
    checkpoint = {
        'schemaVersion': 1, 'kind': 'mca-v5-continuation-cycle',
        'cycleNumber': number,
        'attestationSha256': ready['attestationSha256'],
        'priorCheckpointSha256': ready['priorCheckpointSha256'],
        'implementationSha256': implementation_sha,
        'firstRunId': ready['firstRunId'],
        'detailRunId': ready['detailRunId'],
        'firstRequestCap': ready['firstRequestCap'],
        'detailRequestCap': ready['detailRequestCap'],
        'firstOutcome': first_outcome,
        'savedPageCount': ready['priorSavedPageCount'] + new_pages,
        'completedDetailCount': completed_detail_count,
        'newListPages': new_pages,
        'newCompleteDetails': detail['newlySavedDetails'],
        'requestSlots': first_requests + detail['requestsThisRun'],
        'fileSha256': {key: sha(raw) for key, raw in files.items()},
        'addedSourceSha256': dict(sorted(added_sources.items())),
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }
    paths = cycle_paths(root, number)
    for key in ('firstManifest', 'detailManifest', 'ledgerBefore',
                'ledgerFirst', 'ledgerFinal'):
        V4['exclusive'](paths[key], files[key])
    cp_raw = canonical(checkpoint)
    V4['exclusive'](paths['checkpoint'], cp_raw)
    return checkpoint, sha(cp_raw)


def mirror_required(root: Path, ready: dict, checkpoint: dict,
                    checkpoint_sha: str, waiting_sha: str,
                    proof: dict) -> dict[str, str]:
    paths = cycle_paths(root, ready['cycle'])
    first_id = ready['firstRunId'] or proof['firstPageRunId']
    first_status = FIRST_REL / 'batch-runs' / (first_id + '.status.json')
    detail_status = DETAIL_REL / 'batch-runs' / (ready['detailRunId'] + '.status.json')
    hashes = checkpoint['fileSha256']
    return {
        STATUS_REL.as_posix(): waiting_sha,
        V4['STATUS_REL'].as_posix(): proof['v4BlockedStatusSha256'],
        (FIRST_REL / 'manifest.json').as_posix(): hashes['firstManifest'],
        (DETAIL_REL / 'manifest.json').as_posix(): hashes['detailManifest'],
        'hourly-request-budget.json': hashes['ledgerFinal'],
        first_status.as_posix(): hashes['firstStatus'],
        detail_status.as_posix(): hashes['detailStatus'],
        paths['checkpoint'].relative_to(root).as_posix(): checkpoint_sha,
        paths['waitingStatus'].relative_to(root).as_posix(): waiting_sha,
        **{paths[key].relative_to(root).as_posix(): hashes[key]
           for key in ('firstManifest', 'detailManifest', 'ledgerBefore',
                       'ledgerFirst', 'ledgerFinal')},
        **checkpoint['addedSourceSha256'],
    }


def _ledger_slots(raw: bytes) -> list[datetime]:
    value = json.loads(raw)
    if (not isinstance(value, dict)
            or not isinstance(value.get('requestStartedAtUtc'), list)):
        raise RuntimeError('V5 frozen request ledger invalid')
    slots = [V4['V4']['ATTEST']['moment'](item)
             for item in value['requestStartedAtUtc']]
    if slots != sorted(set(slots)) or len(slots) > 60:
        raise RuntimeError('V5 frozen request ledger order invalid')
    return slots


def verify_history(root: Path, mirror: Path, proof: dict, proof_sha: str,
                   state: dict) -> dict:
    """Replay immutable V5 cycles and their private mirror receipts."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    state_raw = (root / STATUS_REL).read_bytes()
    count = state.get('completedCycles')
    pinned = implementation()
    if (state_raw != canonical(state)
            or type(count) is not int or not 1 <= count < 9990
            or state.get('phase') not in ('waiting', 'first_pages_complete')
            or state.get('attestationSha256') != proof_sha
            or state.get('implementationSha256') != pinned
            or any(state.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('V5 waiting status invalid')
    prior_cp = proof['cycle7CheckpointSha256']
    prior_ledger = proof['recoveryLedgerSha256']
    pages, details = 205, 58
    cumulative = proof['priorRequestSlots'] + proof['firstRequestSlots']
    last = None
    all_added: dict[str, str] = {}
    for number in range(1, count + 1):
        paths = cycle_paths(root, number)
        cp_raw, cp = read(paths['checkpoint'])
        first_id, detail_id = run_ids(number)
        hashes = cp.get('fileSha256')
        if (cp_raw != canonical(cp)
                or cp.get('schemaVersion') != 1
                or cp.get('kind') != 'mca-v5-continuation-cycle'
                or cp.get('cycleNumber') != number
                or cp.get('attestationSha256') != proof_sha
                or cp.get('priorCheckpointSha256') != prior_cp
                or cp.get('implementationSha256') != pinned
                or cp.get('firstRunId') != first_id
                or cp.get('detailRunId') != detail_id
                or cp.get('fileSha256') is None
                or not isinstance(hashes, dict)
                or set(hashes) != {'firstStatus', 'detailStatus',
                                   'firstManifest', 'detailManifest',
                                   'ledgerBefore', 'ledgerFirst', 'ledgerFinal'}
                or cp.get('nationalComplete') is not False
                or cp.get('snapshotVerified') is not False
                or cp.get('publishable') is not False):
            raise RuntimeError(f'V5 cycle {number} checkpoint invalid')
        frozen = {key: paths[key].read_bytes() for key in
                  ('firstManifest', 'detailManifest', 'ledgerBefore',
                   'ledgerFirst', 'ledgerFinal')}
        first_path = (root / FIRST_REL / 'batch-runs' /
                      ((first_id or proof['firstPageRunId']) + '.status.json'))
        detail_path = (root / DETAIL_REL / 'batch-runs' /
                       (detail_id + '.status.json'))
        frozen['firstStatus'] = first_path.read_bytes()
        frozen['detailStatus'] = detail_path.read_bytes()
        if any(sha(raw) != hashes[key] for key, raw in frozen.items()):
            raise RuntimeError(f'V5 cycle {number} frozen evidence changed')
        first = json.loads(frozen['firstStatus'])
        detail = json.loads(frozen['detailStatus'])
        new_pages = cp.get('newListPages')
        new_details = cp.get('newCompleteDetails')
        slots = cp.get('requestSlots')
        if (type(new_pages) is not int or type(new_details) is not int
                or type(slots) is not int or not 0 <= slots <= 60
                or type(cp.get('savedPageCount')) is not int
                or type(cp.get('completedDetailCount')) is not int
                or cp['savedPageCount'] != pages + new_pages
                or cp['completedDetailCount'] != details + new_details
                or hashes['ledgerBefore'] != prior_ledger
                or detail.get('runId') != detail_id
                or detail.get('phase') != 'finished'
                or detail.get('error') is not None
                or detail.get('rateLimited') is not False
                or detail.get('exitCode') not in (0, 1)
                or detail.get('newlySavedDetails') != new_details
                or detail.get('completedDetailCount') != cp['completedDetailCount']
                or type(detail.get('requestsThisRun')) is not int
                or not 0 <= detail['requestsThisRun'] <= cp['detailRequestCap']):
            raise RuntimeError(f'V5 cycle {number} count or child invalid')
        if number == 1:
            if (new_pages != 0 or cp.get('firstOutcome') != 'detail_recovery'
                    or cp.get('firstRequestCap') != 0
                    or frozen['firstStatus'] !=
                    _proof_bytes(proof, 'firstPageStatus')
                    or hashes['firstManifest'] != proof['firstManifestSha256']
                    or hashes['ledgerFirst'] != prior_ledger):
                raise RuntimeError('V5 recovery first pages were counted twice')
            first_requests = 0
        else:
            if (not 1 <= new_pages <= cp.get('firstRequestCap', 0)
                    or cp.get('firstOutcome') not in ('partial', 'complete')
                    or first.get('runId') != first_id
                    or first.get('phase') != 'finished'
                    or first.get('error') is not None
                    or first.get('rateLimited') is not False
                    or first.get('exitCode') not in (0, 1)
                    or first.get('newlySaved') != new_pages
                    or type(first.get('requestsThisRun')) is not int
                    or not new_pages <= first['requestsThisRun']
                    <= cp['firstRequestCap']):
                raise RuntimeError(f'V5 cycle {number} first-page child invalid')
            first_requests = first['requestsThisRun']
            V4['V4']['ledger_delta'](
                _ledger_slots(frozen['ledgerBefore']),
                _ledger_slots(frozen['ledgerFirst']), first,
                cap=cp['firstRequestCap'])
        V4['V4']['ledger_delta'](
            _ledger_slots(frozen['ledgerFirst']),
            _ledger_slots(frozen['ledgerFinal']), detail,
            cap=cp['detailRequestCap'])
        if slots != first_requests + detail['requestsThisRun']:
            raise RuntimeError('V5 checkpoint request slot count invalid')
        if (new_details == 0
                and (number == 1 or new_pages == 0
                     or detail.get('exitCode') != 0
                     or detail['requestsThisRun'] != 0
                     or frozen['ledgerFirst'] != frozen['ledgerFinal'])):
            raise RuntimeError('V5 zero-detail cycle invalid')
        added = cp.get('addedSourceSha256')
        if not isinstance(added, dict) or not added:
            raise RuntimeError('V5 new source inventory absent')
        for name, digest in added.items():
            relative = Path(name)
            if (name in all_added or relative.is_absolute()
                    or '..' in relative.parts or relative.suffix != '.json'
                    or relative.parts[:1] not in
                    (FIRST_REL.parts[:1], DETAIL_REL.parts[:1])
                    or not isinstance(digest, str)
                    or sha((root / relative).read_bytes()) != digest):
                raise RuntimeError('V5 new raw source changed')
        all_added.update(added)
        waiting_raw, waiting = read(paths['waitingStatus'])
        receipt_raw, receipt = read(paths['mirrorReceipt'])
        expected_phase = ('first_pages_complete'
                          if cp['firstOutcome'] == 'complete' else 'waiting')
        cumulative += slots
        if (waiting_raw != canonical(waiting)
                or waiting.get('phase') != expected_phase
                or waiting.get('completedCycles') != number
                or waiting.get('checkpointSha256') != sha(cp_raw)
                or waiting.get('savedPageCount') != cp['savedPageCount']
                or waiting.get('completedDetailCount') != cp['completedDetailCount']
                or waiting.get('cumulativeRequestSlots') != cumulative
                or any(waiting.get(flag) is not False for flag in
                       ('nationalComplete', 'snapshotVerified', 'publishable'))
                or receipt_raw != canonical(receipt)
                or receipt.get('kind') != 'mca-v5-continuation-mirror-receipt'
                or receipt.get('cycleNumber') != number
                or receipt.get('checkpointSha256') != sha(cp_raw)
                or receipt.get('waitingStatusSha256') != sha(waiting_raw)
                or receipt.get('cumulativeRequestSlots') != cumulative
                or receipt.get('publishable') is not False):
            raise RuntimeError(f'V5 cycle {number} waiting or receipt invalid')
        required = mirror_required(root, {
            'cycle': number, 'firstRunId': first_id, 'detailRunId': detail_id},
            cp, sha(cp_raw), sha(waiting_raw), proof)
        snapshot_sha = receipt.get('mirrorSnapshotSha256')
        if not isinstance(snapshot_sha, str) or len(snapshot_sha) != 64:
            raise RuntimeError('V5 mirror receipt snapshot SHA invalid')
        snapshot = V4['snapshot_source'](
            root, mirror, snapshot_sha, required)
        index = {row['sourceRelativePath']: row['sha256']
                 for row in snapshot['files']}
        if (len(index) != snapshot.get('fileCount')
                or sha(canonical(dict(sorted(index.items())))) !=
                receipt.get('sourceInventorySha256')):
            raise RuntimeError('V5 mirror source inventory receipt invalid')
        prior_cp, prior_ledger = sha(cp_raw), hashes['ledgerFinal']
        pages, details = cp['savedPageCount'], cp['completedDetailCount']
        last = (paths, frozen, waiting_raw, snapshot_sha, index)
    if last is None:
        raise RuntimeError('V5 checkpoint chain empty')
    paths, frozen, waiting_raw, snapshot_sha, final_index = last
    if (state_raw != waiting_raw
            or state.get('checkpointName') != paths['checkpoint'].name
            or state.get('checkpointSha256') != prior_cp
            or state.get('mirrorReceiptName') != paths['mirrorReceipt'].name
            or state.get('savedPageCount') != pages
            or state.get('completedDetailCount') != details
            or state.get('cumulativeRequestSlots') != cumulative
            or (root / FIRST_REL / 'manifest.json').read_bytes()
            != frozen['firstManifest']
            or (root / DETAIL_REL / 'manifest.json').read_bytes()
            != frozen['detailManifest']
            or (root / 'hourly-request-budget.json').read_bytes()
            != frozen['ledgerFinal']):
        raise RuntimeError('V5 live pointer differs from last checkpoint')
    V4['require_mirror_pointer'](mirror, snapshot_sha)
    current_index = {
        path.as_posix(): sha((root / path).read_bytes())
        for path in V4['SYNC']['inventory'](root)
        if path != paths['mirrorReceipt'].relative_to(root)
    }
    if current_index != final_index:
        raise RuntimeError('V5 final private mirror omits or changes source')
    baseline = V4['snapshot_source'](
        root, mirror, proof['cycle7MirrorSnapshotSha256'], {})
    raw_categories = {'institutionListPage', 'institutionDetailPair',
                      'detailEndpointCheckpoint', 'detailSourceBinding'}
    baseline_raw = {row['sourceRelativePath']: row['sha256']
                    for row in baseline['files']
                    if row['category'] in raw_categories}
    baseline_raw.update(proof['addedPageSha256'])
    if V4['source_hashes'](root) != {**baseline_raw, **all_added}:
        raise RuntimeError('V5 raw source inventory differs from cycle chain')
    return {'checkpointSha256': prior_cp,
            'mirrorSnapshotSha256': snapshot_sha,
            'savedPageCount': pages,
            'completedDetailCount': details,
            'completedCycles': count,
            'cumulativeRequestSlots': cumulative}


def save_status(root: Path, value: dict, *, first: bool = False) -> bytes:
    target = root / STATUS_REL
    raw = canonical(value)
    if first:
        V4['exclusive'](target, raw)
        return raw
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='.mca-v5-status-',
                                              dir=target.parent)
    try:
        with os.fdopen(descriptor, 'wb') as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return raw


def added_source_hashes(root: Path, before: dict[str, str],
                        added_codes: list[str], known_ids: set[str]) -> dict[str, str]:
    after = V4['source_hashes'](root)
    if any(after.get(name) != digest for name, digest in before.items()):
        raise RuntimeError('V5 historical raw source changed')
    added = {name: digest for name, digest in after.items() if name not in before}
    expected_pages = {
        (FIRST_REL / f'area-{code}' / 'pages/00001.json').as_posix()
        for code in added_codes
    }
    actual_pages = {name for name in added if name.startswith(FIRST_REL.as_posix() + '/')}
    if not added or actual_pages != expected_pages:
        raise RuntimeError('V5 new first-page raw set differs from child')
    for name in set(added) - expected_pages:
        parts = Path(name).parts
        if (not parts or parts[0] != DETAIL_REL.name
                or not ((len(parts) == 3 and parts[1] in ('sources', 'details')
                         and parts[2].endswith('.json')
                         and parts[2][:-5] in known_ids)
                        or (len(parts) == 4 and parts[1] == 'detail-checkpoints'
                            and parts[2] in known_ids
                            and parts[3] in ('orgBaseDetail.json',
                                             'yangLaoOrgDetail.json')))):
            raise RuntimeError('V5 new detail raw path invalid')
    return dict(sorted(added.items()))


def run_once(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None,
             max_areas: int = 1, max_ids: int = 1,
             scheduler_parent_pid: int | None = None,
             first_runner=None, detail_runner=None, mirror_sync=None) -> dict:
    """Run one bounded serial cycle under stage, tree, and site locks."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT or mirror != MIRROR:
        raise RuntimeError('V5 source or private mirror root differs')
    modules = V4['V3']['modules']()
    site_lock = modules['fetcher']['exclusive_run_lock']
    tree_lock = modules['tree']['controller_lock']
    with site_lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with site_lock(root):
                ready = check(
                    root, mirror=mirror, runtime=runtime,
                    max_areas=max_areas, max_ids=max_ids,
                    scheduler_parent_pid=scheduler_parent_pid,
                    scheduler_allowed_modes=('run',))
                if ready['phase'] != 'ready':
                    return ready
                status_path = root / STATUS_REL
                prior_status = read(status_path)[1] if status_path.exists() else None
                if prior_status is not None and (
                        prior_status.get('phase') != 'waiting'
                        or prior_status.get('completedCycles') != ready['cycle'] - 1):
                    raise RuntimeError('V5 prior cycle not waiting')
                proof, proof_sha = load_proof(
                    root, mirror, initial=prior_status is None)
                if proof_sha != ready['attestationSha256']:
                    raise RuntimeError('V5 attestation changed under lock')
                _seeds, before, seed_sha, ordered = V4['source_audit'](root)
                queue_before, completed_before, _ = V4['detail_audit'](
                    root, modules)
                originals_before = V4['source_hashes'](root)
                ledger_before, slots_before = V4['ledger'](root)
                if (len(before) != ready['priorSavedPageCount']
                        or len(completed_before) !=
                        ready['priorCompletedDetailCount']
                        or seed_sha != ready['seedSha256']):
                    raise RuntimeError('V5 source moved under site lock')
                plan = capacity_plan(
                    slots_before, datetime.now(timezone.utc),
                    pending=len(ordered) - len(before),
                    max_areas=max_areas, max_ids=max_ids,
                    detail_only=ready['cycle'] == 1)
                if plan is None:
                    return report(
                        'waiting_capacity', cycle=ready['cycle'],
                        savedPageCount=len(before),
                        completedDetailCount=len(completed_before),
                        priorCheckpointSha256=ready['priorCheckpointSha256'],
                        priorMirrorSnapshotSha256=ready['priorMirrorSnapshotSha256'],
                        cumulativeRequestSlots=ready['cumulativeRequestSlots'],
                        requestsSent=0)
                if any(plan[key] != ready[key] for key in
                       ('firstAreaCap', 'firstRequestCap',
                        'detailIdCap', 'detailRequestCap')):
                    raise RuntimeError('V5 request budget changed under lock')
                current_impl = implementation()
                active = report(
                    'running_first' if ready['firstRunId'] else 'running_detail',
                    stage=('first-page-controller' if ready['firstRunId']
                           else 'incremental-detail-controller'),
                    startedAtUtc=now_utc(), endedAtUtc=None,
                    attestationSha256=proof_sha,
                    implementationSha256=current_impl,
                    completedCycles=ready['cycle'] - 1,
                    checkpointName=(prior_status.get('checkpointName')
                                    if prior_status else None),
                    checkpointSha256=ready['priorCheckpointSha256'],
                    activeFirstPageRunId=ready['firstRunId'],
                    activeDetailRunId=ready['detailRunId'],
                    ledgerBeforeSha256=sha(ledger_before),
                    savedPageCount=len(before),
                    completedDetailCount=len(completed_before),
                    cumulativeRequestSlots=ready['cumulativeRequestSlots'])
                save_status(root, active, first=prior_status is None)
                permit = V4['Permit'](root)
                permit.active = True
                try:
                    if ready['cycle'] == 1:
                        first_raw = (root / FIRST_REL / 'batch-runs' /
                                     (proof['firstPageRunId'] + '.status.json')).read_bytes()
                        first_manifest = (root / FIRST_REL / 'manifest.json').read_bytes()
                        if (sha(first_raw) != proof['firstPageStatusSha256']
                                or sha(first_manifest) != proof['firstManifestSha256']):
                            raise RuntimeError('V5 cycle 8 first-page original changed')
                        first = json.loads(first_raw)
                        after = before
                        first_ledger, first_slots = ledger_before, slots_before
                        first_outcome = 'detail_recovery'
                    else:
                        permit.stage = 'first-page-controller'
                        if implementation() != current_impl:
                            raise RuntimeError('V5 implementation changed before first request')
                        first = (first_runner or V4['LOCKED']['first_page'])(
                            root, ready['firstRunId'], permit=permit,
                            max_areas=ready['firstAreaCap'],
                            max_requests=ready['firstRequestCap'])
                        if (first.get('exitCode') not in (0, 1)
                                or first.get('error') is not None
                                or first.get('rateLimited') is not False):
                            raise RuntimeError('V5 first-page child failed')
                        _seeds, after, after_seed, _ordered = V4['source_audit'](root)
                        if (after_seed != seed_sha
                                or any(after.get(code) != item
                                       for code, item in before.items())):
                            raise RuntimeError('V5 prior first-page raw changed')
                        first_raw, persisted = read(
                            root / FIRST_REL / 'batch-runs' /
                            (ready['firstRunId'] + '.status.json'))
                        if persisted != first:
                            raise RuntimeError('V5 first child status changed')
                        first_outcome = V4['validate_first_progress'](
                            first, ordered[:len(before)], ordered[:len(after)],
                            ordered, run_id=ready['firstRunId'],
                            seed_sha=seed_sha,
                            max_areas=ready['firstAreaCap'],
                            max_requests=ready['firstRequestCap'])
                        first_manifest = (root / FIRST_REL / 'manifest.json').read_bytes()
                        first_ledger, first_slots = V4['ledger'](root)
                        V4['V4']['ledger_delta'](
                            slots_before, first_slots, first,
                            cap=ready['firstRequestCap'])
                    observed = (runtime() if runtime is not None else
                                PROBE['observe_quiet_runtime'](
                                    scheduler_parent_pid=scheduler_parent_pid,
                                    scheduler_allowed_modes=('run',)))
                    quiet_runtime(observed)
                    require_stop_and_cooldown(root, proof)
                    remaining = 60 - sum(
                        item > datetime.now(timezone.utc) - timedelta(hours=1)
                        for item in first_slots)
                    if remaining < ready['detailRequestCap']:
                        raise RuntimeError('V5 detail request budget changed')
                    _queue_now, completed_now, _ = V4['detail_audit'](
                        root, modules)
                    if len(completed_now) != len(completed_before):
                        raise RuntimeError('V5 detail cache changed during first stage')
                    active.update(phase='running_detail',
                                  stage='incremental-detail-controller',
                                  firstStatusSha256=sha(first_raw),
                                  firstManifestSha256=sha(first_manifest),
                                  ledgerAfterFirstSha256=sha(first_ledger))
                    save_status(root, active)
                    permit.stage = 'incremental-detail-controller'
                    if implementation() != current_impl:
                        raise RuntimeError('V5 implementation changed before detail request')
                    detail = (detail_runner or V4['LOCKED']['detail'])(
                        root, ready['detailRunId'], permit=permit,
                        max_ids=ready['detailIdCap'],
                        max_requests=ready['detailRequestCap'])
                    if (detail.get('exitCode') not in (0, 1)
                            or detail.get('error') is not None
                            or detail.get('rateLimited') is not False):
                        raise RuntimeError('V5 dual-endpoint detail child failed')
                    queue_after, completed_after, audited = V4['detail_audit'](
                        root, modules, run_id=ready['detailRunId'],
                        previous=len(completed_now),
                        max_ids=ready['detailIdCap'],
                        max_requests=ready['detailRequestCap'],
                        allow_zero_when_complete=True)
                    detail_raw, persisted_detail = read(
                        root / DETAIL_REL / 'batch-runs' /
                        (ready['detailRunId'] + '.status.json'))
                    if (audited != detail or persisted_detail != detail
                            or (root / FIRST_REL / 'manifest.json').read_bytes()
                            != first_manifest):
                        raise RuntimeError('V5 detail child or first-page source changed')
                    detail_manifest = (root / DETAIL_REL / 'manifest.json').read_bytes()
                    final_ledger, final_slots = V4['ledger'](root)
                    V4['V4']['ledger_delta'](
                        first_slots, final_slots, detail,
                        cap=ready['detailRequestCap'])
                    if (implementation() != current_impl
                            or sha(ATTEST_PATH.read_bytes()) != proof_sha):
                        raise RuntimeError('V5 implementation or proof changed')
                    added_ids = completed_after - completed_now
                    if len(added_ids) != detail['newlySavedDetails']:
                        raise RuntimeError('V5 detail count differs from new IDs')
                    added = added_source_hashes(
                        root, originals_before,
                        ordered[len(before):len(after)],
                        {item['institutionId'] for item in queue_after['items']})
                    active.update(phase='verifying',
                                  stage='source-and-mirror-audit')
                    save_status(root, active)
                    checkpoint, checkpoint_sha = freeze_cycle(
                        root, ready, first_raw, detail_raw,
                        first_manifest, detail_manifest,
                        ledger_before, first_ledger, final_ledger, added,
                        completed_detail_count=len(completed_after),
                        first_outcome=first_outcome,
                        detail_queue_complete=(len(completed_after) ==
                                               queue_after['uniqueIdCount']),
                        implementation_sha=current_impl)
                    paths = cycle_paths(root, ready['cycle'])
                    phase = ('first_pages_complete' if first_outcome == 'complete'
                             else 'waiting')
                    cumulative = (ready['cumulativeRequestSlots']
                                  + checkpoint['requestSlots'])
                    waiting = {**active, 'phase': phase,
                               'stage': 'first-page-controller',
                               'endedAtUtc': now_utc(),
                               'completedCycles': ready['cycle'],
                               'checkpointName': paths['checkpoint'].name,
                               'checkpointSha256': checkpoint_sha,
                               'mirrorReceiptName': paths['mirrorReceipt'].name,
                               'savedPageCount': checkpoint['savedPageCount'],
                               'completedDetailCount':
                               checkpoint['completedDetailCount'],
                               'newListPages': checkpoint['newListPages'],
                               'newCompleteDetails': checkpoint['newCompleteDetails'],
                               'cumulativeRequestSlots': cumulative,
                               'ledgerFinalSha256': sha(final_ledger)}
                    waiting_raw = save_status(root, waiting)
                    V4['exclusive'](paths['waitingStatus'], waiting_raw)
                    required = mirror_required(
                        root, ready, checkpoint, checkpoint_sha,
                        sha(waiting_raw), proof)
                    mirror_sha = (mirror_sync or V4['default_mirror_sync'])(
                        root, mirror)
                    V4['require_mirror_pointer'](mirror, mirror_sha)
                    snapshot = V4['snapshot_source'](
                        root, mirror, mirror_sha, required, complete=True)
                    index = {item['sourceRelativePath']: item['sha256']
                             for item in snapshot['files']}
                    receipt = {'schemaVersion': 1,
                               'kind': 'mca-v5-continuation-mirror-receipt',
                               'cycleNumber': ready['cycle'],
                               'checkpointSha256': checkpoint_sha,
                               'waitingStatusSha256': sha(waiting_raw),
                               'mirrorSnapshotSha256': mirror_sha,
                               'sourceInventorySha256':
                               sha(canonical(dict(sorted(index.items())))),
                               'cumulativeRequestSlots': cumulative,
                               'publishable': False}
                    V4['exclusive'](paths['mirrorReceipt'], canonical(receipt))
                    verified = verify_history(
                        root, mirror, proof, proof_sha, waiting)
                    if (verified['checkpointSha256'] != checkpoint_sha
                            or verified['mirrorSnapshotSha256'] != mirror_sha):
                        raise RuntimeError('V5 post-cycle independent replay differs')
                    return report(
                        phase, cycle=ready['cycle'],
                        savedPageCount=checkpoint['savedPageCount'],
                        completedDetailCount=checkpoint['completedDetailCount'],
                        newListPages=checkpoint['newListPages'],
                        newCompleteDetails=checkpoint['newCompleteDetails'],
                        requestSlots=checkpoint['requestSlots'],
                        requestsSent=checkpoint['requestSlots'],
                        cumulativeRequestSlots=cumulative,
                        checkpointSha256=checkpoint_sha,
                        mirrorSnapshotSha256=mirror_sha)
                except Exception as error:
                    failure = f'{type(error).__name__}: {error}'
                    blocked = {**active, 'phase': 'blocked',
                               'endedAtUtc': now_utc(), 'error': failure,
                               'publishable': False}
                    save_status(root, blocked)
                    if not (root / STOP_REL).exists():
                        V4['exclusive'](root / STOP_REL, canonical(report(
                            'blocked', reasonCode='controller_once_failed',
                            recordedAtUtc=now_utc(), error=failure)))
                    return report('blocked', cycle=ready['cycle'],
                                  error=failure, requestsSent=None)
                finally:
                    permit.active = False
                    permit.stage = None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--once', action='store_true')
    action.add_argument('--history', action='store_true')
    parser.add_argument('--max-areas', type=int, default=1)
    parser.add_argument('--max-ids', type=int, default=1)
    parser.add_argument('--scheduler-parent-pid', type=int)
    args = parser.parse_args(argv)
    try:
        if args.check:
            result = check(
                max_areas=args.max_areas, max_ids=args.max_ids,
                scheduler_parent_pid=args.scheduler_parent_pid,
                scheduler_allowed_modes=('run', 'preflight', 'adopt-current'))
        elif args.history:
            result = history(scheduler_parent_pid=args.scheduler_parent_pid)
        else:
            result = run_once(
                max_areas=args.max_areas, max_ids=args.max_ids,
                scheduler_parent_pid=args.scheduler_parent_pid)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result['phase'] == 'blocked' else 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        result = report('blocked', error=f'{type(error).__name__}: {error}',
                        requestsSent=None if args.once else 0)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
