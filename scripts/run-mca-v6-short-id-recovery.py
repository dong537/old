"""One manual, private MCA V6 short-ID detail recovery under three locks.

--check reads only. --once requires the independently written incident proof
and is the only supported HTTP entry for this V6 grey run. No scheduler is
installed or enabled here. Never use this script to claim public coverage.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
ATTEST = runpy.run_path(
    str(PROJECT / 'scripts/attest-mca-v5-cycle3-short-id-v6.py'),
    run_name='mca_v6_controller_incident_attester')
ADAPTER = runpy.run_path(
    str(PROJECT / 'scripts/collect-mca-incremental-details-v6.py'),
    run_name='mca_v6_controller_one_id_adapter')
QUEUE = runpy.run_path(
    str(PROJECT / 'scripts/build-mca-partial-queue-v6.py'),
    run_name='mca_v6_controller_verified_queue')
V5, V4 = ATTEST['V5'], ATTEST['V4']
SYNC = V4['SYNC']
FETCHER = V4['FIRST']['FETCHER']
ROOT = Path(ATTEST['ROOT']).resolve()
REAL_ROOT = ROOT
OLD_MIRROR = Path(ATTEST['MIRROR']).resolve()
OUTPUT = (PROJECT / 'data/private/mca-v6-short-id-recovery-20261120').resolve()
MIRROR_TARGET = (PROJECT / 'data/private/'
                 'mca-v6-short-id-recovery-mirror-20261120').resolve()
ATTEST_PATH = OUTPUT / 'attestation.json'
FIRST_ID = '7451'
RUN_ID = 'inc-v6-20261120-0001'
STATUS_REL = Path('batch-runs/v6-short-id-controller.status.json')
STOP_REL = Path('batch-runs/v6-short-id-controller.stop')
CHECKPOINT_REL = Path('batch-runs/v6-short-id-controller.checkpoint.json')
RECEIPT_REL = Path('batch-runs/v6-short-id-controller.receipt.json')
FALSE_FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')


class ChildFailure(RuntimeError):
    """Preserve the adapter's original failure in V6 stop/status."""


class Permit:
    """An in-process, one-ID capability active only within three locks."""

    def __init__(self, root: Path, institution_id: str):
        self.root = Path(root).resolve()
        self.institution_id = institution_id
        self.stage = 'v6-short-id-detail'
        self.active = True
        self._v6_token = ADAPTER['_PERMIT_TOKEN']


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: JSON object required')
    return raw, value


def write_exclusive(path: Path, value: dict) -> bytes:
    return write_raw_exclusive(path, canonical(value))


def write_raw_exclusive(path: Path, raw: bytes) -> bytes:
    """Keep source bytes intact for later independent ledger replay."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if path.read_bytes() != raw:
        raise RuntimeError(f'{path.name}: exclusive write read-back differs')
    return raw


def replace_status(path: Path, value: dict) -> bytes:
    raw = canonical(value)
    with tempfile.NamedTemporaryFile(
            mode='wb', prefix='.v6-status-', dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    if path.read_bytes() != raw:
        raise RuntimeError('V6 controller status write read-back differs')
    return raw


def source_inventory(root: Path) -> dict[str, str]:
    return {relative.as_posix(): sha((root / relative).read_bytes())
            for relative in SYNC['inventory'](root)}


def preserved_files(root: Path, old_mirror: Path, proof: dict,
                    legacy: dict) -> dict[str, str]:
    """Bind V4/V5 blocked evidence, the old detail manifest, and ten pages."""
    case = proof['incidentFileSha256']
    paths = {
        'v4BlockedStatus': (root / V4['STATUS_REL'],
                            legacy['v4BlockedStatusSha256']),
        'v4Stop': (root / V5['ATTEST']['STOP_REL'],
                   legacy['schedulerStopSha256']),
        'v5BlockedStatus': (root / V5['STATUS_REL'], case['blockedStatus']),
        'v5Stop': (root / V5['STOP_REL'], case['stop']),
        'firstManifest': (root / ATTEST['FIRST_REL'] / 'manifest.json',
                          case['currentFirstManifest']),
        'detailManifest': (root / ATTEST['DETAIL_REL'] / 'manifest.json',
                           case['currentDetailManifest']),
        'oldMirrorLatest': (old_mirror / 'latest.json', case['mirrorLatest']),
    }
    for name, digest in proof['addedPageSha256'].items():
        relative = Path(name)
        if (relative.is_absolute() or '..' in relative.parts
                or len(relative.parts) != 4
                or relative.parts[0] != ATTEST['FIRST_REL'].parts[0]
                or relative.parts[2:] != ('pages', '00001.json')):
            raise RuntimeError('V6 attested first-page path invalid')
        paths[f'page:{name}'] = root / relative, digest
    if len(proof['addedPageSha256']) != 10:
        raise RuntimeError('V6 incident must bind ten new list pages')
    pinned = {}
    for name, (path, expected) in paths.items():
        actual = sha(path.read_bytes())
        if actual != expected:
            raise RuntimeError(f'{name}: historical original changed')
        pinned[name] = actual
    return pinned


def _stored_attestation(root: Path, old_mirror: Path, path: Path,
                        observation: dict) -> tuple[dict, str]:
    raw, stored = read(path)
    if raw != canonical(stored):
        raise RuntimeError('V6 attestation is not canonical')
    when = stored.get('attestedAtUtc')
    try:
        parsed = datetime.fromisoformat(when)
    except (TypeError, ValueError) as error:
        raise RuntimeError('V6 attestation timestamp invalid') from error
    if parsed.tzinfo is None:
        raise RuntimeError('V6 attestation timezone missing')
    current = ATTEST['validate_cycle3'](ATTEST['load_cycle3'](
        root, old_mirror, runtime=lambda: observation))
    if (stored != {**current, 'attestedAtUtc': when}
            or stored.get('schemaVersion') != 1
            or stored.get('kind') != 'mca-v6-cycle3-short-id-attestation'
            or stored.get('resumeAuthorized') is not False
            or any(stored.get(flag) is not False for flag in FALSE_FLAGS)):
        raise RuntimeError('V6 attestation differs from incident source')
    return stored, sha(raw)


def _runtime(observation: dict, proof: dict) -> None:
    if (not isinstance(observation, dict)
            or observation.get('processes') != []
            or not isinstance(observation.get('tasks'), dict)
            or observation['tasks'] != proof.get('taskStates')
            or set(observation['tasks']) !=
               set(V5['PROBE']['TASK_NAMES']) | {ATTEST['TASK_NAME']}
            or any(value != 'Disabled'
                   for value in observation['tasks'].values())):
        raise RuntimeError('V5 task or another MCA collector is active')


def preflight(root: Path = ROOT, *, institution_id: str = FIRST_ID,
              runtime=None) -> dict:
    """Pure read-only admission; run_once repeats it under all three locks."""
    root = Path(root).resolve()
    old_mirror, output, proof_path = OLD_MIRROR, OUTPUT, ATTEST_PATH
    if (root != ROOT or old_mirror == output or output == root
            or root in output.parents or output in root.parents
            or old_mirror in MIRROR_TARGET.parents
            or output in MIRROR_TARGET.parents
            or institution_id != FIRST_ID or type(institution_id) is not str):
        raise RuntimeError('V6 grey scope or output isolation differs')
    if (output / STATUS_REL).exists() or (output / STOP_REL).exists():
        raise RuntimeError('V6 controller already attempted or stop present')
    if any((output / name).exists() for name in
           ('sources', 'detail-checkpoints', 'details', 'detail-manifest.json')):
        raise RuntimeError('V6 private detail cache already started')
    if (output / 'batch-runs' / f'{RUN_ID}.status.json').exists():
        raise RuntimeError('V6 child run ID already attempted')
    observed = runtime() if runtime is not None else ATTEST['observe_runtime']()
    proof, proof_sha = _stored_attestation(
        root, old_mirror, proof_path, observed)
    _runtime(observed, proof)
    legacy, legacy_sha = V5['load_proof'](root, old_mirror, initial=False)
    if proof.get('v5RecoveryAttestationSha256') != legacy_sha:
        raise RuntimeError('V4/V5 recovery attestation changed')
    pinned = preserved_files(root, old_mirror, proof, legacy)
    queue = QUEUE['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / ATTEST['FIRST_REL'])
    if (queue.get('completedAreaCount') != 216
            or queue.get('sourceFirstPageManifestSha256') !=
                proof['incidentFileSha256']['currentFirstManifest']
            or any(queue.get(flag) is not False for flag in FALSE_FLAGS)
            or institution_id not in proof.get('shortNumericIds', [])):
        raise RuntimeError('V6 queue differs from attested list observation')
    selected = [item for item in queue['items']
                if item.get('institutionId') == institution_id]
    if (len(selected) != 1
            or selected[0].get('listCoverageVerified') is not False
            or not any(source.get('areaCode') == '370200000000'
                       and source.get('pageNumber') == 1
                       and source.get('storedFileSha256') ==
                       proof['addedPageSha256'].get((
                           ATTEST['FIRST_REL'] /
                           'area-370200000000/pages/00001.json').as_posix())
                       for source in selected[0]['sourcePages'])):
        raise RuntimeError('V6 ID lacks the attested Qingdao source page')
    inventory = source_inventory(root)
    if sha(canonical(inventory)) != proof.get('sourceInventorySha256'):
        raise RuntimeError('V5 incident source inventory changed')
    ledger_raw, slots = V4['ledger'](root)
    if sha(ledger_raw) != proof['incidentFileSha256']['currentLedger']:
        raise RuntimeError('V5 incident shared ledger changed')
    available = 60 - sum(slot > datetime.now(timezone.utc) -
                         timedelta(hours=1) for slot in slots)
    if available < 6:
        raise RuntimeError('fewer than six shared hourly request slots available')
    FETCHER['enforce_site_cooldown'](root)
    return {
        'phase': 'ready', 'schemaVersion': 1, 'kind': 'mca-v6-short-id-grey',
        'runId': RUN_ID, 'institutionId': institution_id,
        'attestationSha256': proof_sha,
        'sourceInventorySha256': proof['sourceInventorySha256'],
        'queueSha256': queue['sourceInventorySha256'],
        'ledgerBeforeSha256': sha(ledger_raw),
        'firstRequestSlots': 0, 'requestCap': 6,
        'availableSlots': available, 'pinnedOriginals': pinned,
        'sourceInventory': inventory, 'nationalComplete': False,
        'snapshotVerified': False, 'publishable': False,
    }


def _assert_sources_unchanged(root: Path, ready: dict, after: dict) -> None:
    before = ready['sourceInventory']
    if (set(after) != set(before)
            or any(after[name] != digest for name, digest in before.items()
                   if name != 'hourly-request-budget.json')):
        raise RuntimeError('V6 source inventory changed beyond the shared ledger')
    proof_raw, proof = read(ATTEST_PATH)
    if sha(proof_raw) != ready['attestationSha256'] or proof_raw != canonical(proof):
        raise RuntimeError('V6 attestation changed during detail run')
    for name, digest in ready['pinnedOriginals'].items():
        if name == 'oldMirrorLatest':
            path = OLD_MIRROR / 'latest.json'
        elif name == 'v4BlockedStatus':
            path = root / V4['STATUS_REL']
        elif name == 'v4Stop':
            path = root / V5['ATTEST']['STOP_REL']
        elif name == 'v5BlockedStatus':
            path = root / V5['STATUS_REL']
        elif name == 'v5Stop':
            path = root / V5['STOP_REL']
        elif name == 'firstManifest':
            path = root / ATTEST['FIRST_REL'] / 'manifest.json'
        elif name == 'detailManifest':
            path = root / ATTEST['DETAIL_REL'] / 'manifest.json'
        else:
            path = root / name.removeprefix('page:')
        if sha(path.read_bytes()) != digest:
            raise RuntimeError(f'{name}: historical original changed')


def _validate_child(root: Path, output: Path, ready: dict, child: dict,
                    before_slots: list[datetime]) -> dict:
    run_id, institution_id = ready['runId'], ready['institutionId']
    child_path = output / 'batch-runs' / f'{run_id}.status.json'
    child_raw, saved = read(child_path)
    if (saved != child or child.get('schemaVersion') != 1
            or child.get('kind') != 'mca-v6-short-id-detail-batch'
            or child.get('runId') != run_id
            or child.get('institutionId') != institution_id
            or child.get('phase') != 'finished'
            or child.get('newlySavedDetails') != 1
            or child.get('completedDetailCount') != 1
            or child.get('sourceInventorySha256') != ready['queueSha256']
            or child.get('error') is not None
            or child.get('rateLimited') is not False
            or type(child.get('requestsThisRun')) is not int
            or not 1 <= child['requestsThisRun'] <= 6
            or any(child.get(flag) is not False for flag in FALSE_FLAGS)):
        raise RuntimeError('V6 dual-endpoint detail child not complete')
    ledger_after, after_slots = V4['ledger'](root)
    new_slots = V4['V4']['ledger_delta'](
        before_slots, after_slots, child, cap=6)
    if len(new_slots) != child['requestsThisRun']:
        raise RuntimeError('V6 child request ledger count differs')
    queue = QUEUE['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / ATTEST['FIRST_REL'])
    if queue.get('sourceInventorySha256') != ready['queueSha256']:
        raise RuntimeError('V6 list queue changed after detail request')
    completed, attested = ADAPTER['INC']['scan_incremental_cache'](output, queue)
    if completed != {institution_id} or attested != {institution_id}:
        raise RuntimeError('V6 dual-endpoint raw cache incomplete or extra')
    _, manifest = read(output / 'detail-manifest.json')
    if (manifest.get('kind') != 'mca-v6-short-id-detail-cache'
            or manifest.get('sourceInventorySha256') != ready['queueSha256']
            or manifest.get('completedIds') != [institution_id]
            or manifest.get('completedDetailCount') != 1
            or any(manifest.get(flag) is not False for flag in FALSE_FLAGS)):
        raise RuntimeError('V6 private detail manifest differs from raw endpoints')
    after = source_inventory(root)
    _assert_sources_unchanged(root, ready, after)
    raw_paths = [
        f'sources/{institution_id}.json',
        f'details/{institution_id}.json',
        'detail-manifest.json',
        f'batch-runs/{run_id}.status.json',
        *(f'detail-checkpoints/{institution_id}/{name}.json'
          for name in FETCHER['DETAIL_PATHS']),
    ]
    return {
        'childStatusSha256': sha(child_raw),
        'ledgerAfterSha256': sha(ledger_after),
        'sourceInventoryAfterSha256': sha(canonical(after)),
        'rawFileSha256': {name: sha((output / name).read_bytes())
                          for name in raw_paths},
        'requestSlots': len(new_slots),
    }


def _mirror(root: Path, output: Path, ready: dict, audit: dict, *,
            mirror_sync=None) -> dict:
    target = MIRROR_TARGET
    if (target == OLD_MIRROR or target == root or target == output
            or root in target.parents or output in target.parents
            or OLD_MIRROR in target.parents):
        raise RuntimeError('V6 mirror target is not independent')
    sync = mirror_sync or SYNC['sync']
    source_target, detail_target = target / 'source', target / 'details'
    source_result = sync(root, source_target)
    detail_result = sync(output, detail_target)
    results = {}
    required_source = {
        name: digest for name, digest in ready['sourceInventory'].items()
        if name != 'hourly-request-budget.json'
    }
    required_source['hourly-request-budget.json'] = audit['ledgerAfterSha256']
    required_detail = {
        'attestation.json': ready['attestationSha256'],
        **audit['rawFileSha256'],
        STATUS_REL.as_posix(): sha((output / STATUS_REL).read_bytes()),
        'batch-runs/ledger-before.json': ready['ledgerBeforeSha256'],
        'batch-runs/ledger-after.json': audit['ledgerAfterSha256'],
    }
    for label, source, destination, result, required in (
            ('source', root, source_target, source_result, required_source),
            ('details', output, detail_target, detail_result, required_detail)):
        digest = result.get('snapshotSha256')
        if not isinstance(digest, str) or len(digest) != 64:
            raise RuntimeError(f'V6 {label} mirror snapshot SHA absent')
        V4['snapshot_source'](source, destination, digest, required,
                              complete=True)
        V4['require_mirror_pointer'](destination, digest)
        results[label] = digest
    if (sha((OLD_MIRROR / 'latest.json').read_bytes()) !=
            ready['pinnedOriginals']['oldMirrorLatest']):
        raise RuntimeError('old V5 mirror latest moved during V6 sync')
    return results


def _failure_evidence(root: Path, output: Path, before_raw: bytes,
                      before_slots: list[datetime], institution_id: str) -> dict:
    """Freeze even an incomplete run's spent slots and raw endpoint paths."""
    evidence = {
        'requestsThisRun': None, 'ledgerAfterSha256': None,
        'ledgerAuditError': None, 'rawAuditError': None,
        'partialRawSha256': {},
        'ledgerBeforeSnapshotPresent':
            (output / 'batch-runs/ledger-before.json').exists(),
    }
    raw_paths = [
        output / 'sources' / f'{institution_id}.json',
        output / 'details' / f'{institution_id}.json',
        output / 'detail-manifest.json',
        output / 'batch-runs' / f'{RUN_ID}.status.json',
        *(output / 'detail-checkpoints' / institution_id / f'{name}.json'
          for name in FETCHER['DETAIL_PATHS']),
    ]
    for folder_name in ('errors', 'clock-events'):
        folder = output / folder_name
        if folder.exists():
            raw_paths.extend(sorted(folder.rglob('*.json')))
    for path in raw_paths:
        try:
            if path.exists():
                if path.is_symlink():
                    raise RuntimeError(f'{path.name}: V6 raw evidence link invalid')
                evidence['partialRawSha256'][
                    path.relative_to(output).as_posix()] = sha(path.read_bytes())
        except Exception as error:
            evidence['rawAuditError'] = f'{type(error).__name__}: {error}'
    try:
        after_raw = (root / 'hourly-request-budget.json').read_bytes()
        evidence['ledgerAfterSha256'] = sha(after_raw)
        after_path = output / 'batch-runs/ledger-after.json'
        if after_path.exists():
            if after_path.read_bytes() != after_raw:
                raise RuntimeError('V6 saved after-ledger differs from live bytes')
        else:
            write_raw_exclusive(after_path, after_raw)
        _verified, after_slots = V4['ledger'](root)
        old_set = set(before_slots)
        old = [slot for slot in after_slots if slot in old_set]
        new = [slot for slot in after_slots if slot not in old_set]
        if (old != before_slots[len(before_slots) - len(old):]
                or after_slots != old + new
                or new != sorted(set(new))
                or (new and before_slots and new[0] <= before_slots[-1])
                or len(new) > 6):
            raise RuntimeError('shared ledger changed beyond V6 bounded slots')
        evidence['requestsThisRun'] = len(new)
    except Exception as error:
        evidence['ledgerAuditError'] = f'{type(error).__name__}: {error}'
    return evidence


def run_once(root: Path = ROOT, *, institution_id: str = FIRST_ID,
             runtime=None, detail_runner=None, mirror_sync=None,
             lockers=None) -> dict:
    """Run one first-page-free ID 7451 grey pass; never auto retry."""
    root = Path(root).resolve()
    if root == REAL_ROOT and any(value is not None for value in
                                 (runtime, detail_runner, mirror_sync, lockers)):
        raise RuntimeError('V6 production entry cannot replace safety dependencies')
    first = preflight(root, institution_id=institution_id, runtime=runtime)
    if lockers is None:
        modules = V4['V3']['modules']()
        site_lock = modules['fetcher']['exclusive_run_lock']
        tree_lock = modules['tree']['controller_lock']
        lockers = site_lock, tree_lock, site_lock
    stage_lock, tree_lock, site_lock = lockers
    with stage_lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with site_lock(root):
                ready = preflight(root, institution_id=institution_id,
                                  runtime=runtime)
                if (ready['attestationSha256'] != first['attestationSha256']
                        or ready['sourceInventorySha256'] !=
                           first['sourceInventorySha256']
                        or ready['ledgerBeforeSha256'] !=
                           first['ledgerBeforeSha256']):
                    raise RuntimeError('V6 source moved before locked admission')
                ledger_before, before_slots = V4['ledger'](root)
                status_path = OUTPUT / STATUS_REL
                status = {
                    'schemaVersion': 1, 'kind': 'mca-v6-short-id-controller',
                    'runId': RUN_ID, 'institutionId': institution_id,
                    'phase': 'running_detail', 'startedAtUtc': now_utc(),
                    'endedAtUtc': None, 'attestationSha256':
                        ready['attestationSha256'],
                    'ledgerBeforeSha256': sha(ledger_before),
                    'firstRequestSlots': 0, 'requestCap': 6,
                    'requestsThisRun': 0, 'error': None,
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False,
                }
                permit = None
                try:
                    write_exclusive(status_path, status)
                    write_raw_exclusive(OUTPUT / 'batch-runs/ledger-before.json',
                                        ledger_before)
                    permit = Permit(root, institution_id)
                    child = (detail_runner or ADAPTER['detail'])(
                        root, RUN_ID, institution_id, permit=permit,
                        max_requests=6)
                    if (not isinstance(child, dict)
                            or child.get('phase') != 'finished'):
                        reason = (child.get('error') if isinstance(child, dict)
                                  else None) or 'V6 detail child did not finish'
                        raise ChildFailure(str(reason))
                    audit = _validate_child(root, OUTPUT, ready, child,
                                            before_slots)
                    status['requestsThisRun'] = audit['requestSlots']
                    ledger_after = (root / 'hourly-request-budget.json').read_bytes()
                    if sha(ledger_after) != audit['ledgerAfterSha256']:
                        raise RuntimeError('V6 shared ledger changed after child audit')
                    write_raw_exclusive(OUTPUT / 'batch-runs/ledger-after.json',
                                        ledger_after)
                    mirrors = _mirror(root, OUTPUT, ready, audit,
                                      mirror_sync=mirror_sync)
                    checkpoint = {
                        'schemaVersion': 1,
                        'kind': 'mca-v6-short-id-controller-checkpoint',
                        'runId': RUN_ID, 'institutionId': institution_id,
                        'attestationSha256': ready['attestationSha256'],
                        'firstRequestSlots': 0,
                        'detailRequestSlots': audit['requestSlots'],
                        'ledgerBeforeSha256': ready['ledgerBeforeSha256'],
                        **audit, 'mirrorSnapshotSha256': mirrors,
                        'ledgerBeforeSnapshotPath':
                            'batch-runs/ledger-before.json',
                        'ledgerAfterSnapshotPath':
                            'batch-runs/ledger-after.json',
                        'oldMirrorLatestSha256':
                            ready['pinnedOriginals']['oldMirrorLatest'],
                        'addedPageSha256': {name.removeprefix('page:'): digest
                                            for name, digest in
                                            ready['pinnedOriginals'].items()
                                            if name.startswith('page:')},
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False,
                    }
                    checkpoint_raw = write_exclusive(
                        OUTPUT / CHECKPOINT_REL, checkpoint)
                    _assert_sources_unchanged(
                        root, ready, source_inventory(root))
                    status.update(phase='finished', endedAtUtc=now_utc(),
                                  checkpointSha256=sha(checkpoint_raw),
                                  mirrorSnapshotSha256=mirrors)
                    status_raw = replace_status(status_path, status)
                    receipt = {
                        'schemaVersion': 1,
                        'kind': 'mca-v6-short-id-controller-receipt',
                        'runId': RUN_ID, 'phase': 'finished',
                        'checkpointSha256': sha(checkpoint_raw),
                        'statusSha256': sha(status_raw),
                        'mirrorSnapshotSha256': mirrors,
                        'oldMirrorLatestSha256':
                            ready['pinnedOriginals']['oldMirrorLatest'],
                        'firstRequestSlots': 0,
                        'detailRequestSlots': audit['requestSlots'],
                        'ledgerBeforeSha256': ready['ledgerBeforeSha256'],
                        'ledgerAfterSha256': audit['ledgerAfterSha256'],
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False,
                    }
                    write_exclusive(OUTPUT / RECEIPT_REL, receipt)
                    return status
                except Exception as error:
                    message = (str(error) if isinstance(error, ChildFailure)
                               else f'{type(error).__name__}: {error}')
                    evidence = _failure_evidence(
                        root, OUTPUT, ledger_before, before_slots,
                        institution_id)
                    status.update(phase='blocked', endedAtUtc=now_utc(),
                                  error=message, **evidence)
                    write_exclusive(OUTPUT / STOP_REL, {
                        'schemaVersion': 1,
                        'kind': 'mca-v6-short-id-controller',
                        'phase': 'blocked', 'runId': RUN_ID,
                        'institutionId': institution_id,
                        'error': message,
                        'ledgerBeforeSha256': status['ledgerBeforeSha256'],
                        **evidence,
                        'recordedAtUtc': now_utc(),
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False,
                    })
                    replace_status(status_path, status)
                    return status
                finally:
                    if permit is not None:
                        permit.active = False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--once', action='store_true')
    parser.add_argument('--institution-id')
    args = parser.parse_args(argv)
    if args.once and args.institution_id is None:
        parser.error('--once requires --institution-id 7451')
    if args.check and args.institution_id is not None:
        parser.error('--check does not accept --institution-id')
    try:
        result = (preflight() if args.check else
                  run_once(institution_id=args.institution_id))
        summary = {key: result[key] for key in
                   ('phase', 'runId', 'institutionId', 'firstRequestSlots',
                    'publishable')}
        if args.once:
            summary['requestsThisRun'] = result['requestsThisRun']
            summary['error'] = result['error']
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 0 if result['phase'] in ('ready', 'finished') else 2
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'requestsSent': (0 if args.check else None),
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False),
              flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
