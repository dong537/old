"""One-time, offline attestation for the interrupted MCA V4 cycle 8.

--check only reads local evidence. --attest writes one new immutable proof after
the nine-task Windows runtime probe and three collection locks. Neither action
contacts the official site, changes V4 files, clears a stop, or starts a job.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
V4 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v4-continuation.py'),
                    run_name='mca_v5_recovery_v4_readonly')
HISTORY = runpy.run_path(
    str(PROJECT / 'scripts/verify-mca-v4-continuation-history.py'),
    run_name='mca_v5_recovery_history_readonly')
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'),
                      run_name='mca_v5_recovery_inventory_readonly')
ROOT, MIRROR = V4['ROOT'], V4['MIRROR']
FIRST_REL, DETAIL_REL = HISTORY['FIRST_REL'], HISTORY['DETAIL_REL']
STATUS_REL = HISTORY['STATUS_REL']
ATTEST_PATH = (PROJECT / 'data/private/'
               'mca-v5-cycle8-recovery-20261120/attestation.json')
STOP_REL = Path('batch-runs/interleave-v4-continuation.stop')
SCHEDULER_RUNS = (PROJECT / 'data/private/'
                  'mca-v4-continuation-scheduler-20261120/runs')
TASK_NAMES = (
    'Eldercare-MCA-FirstPages-Handoff',
    'Eldercare-MCA-Interleave-V2-20261119',
    'Eldercare-MCA-Interleave-V3-20261119',
    'Eldercare-MCA-Interleave-V4-Continuation-20261120',
    'Eldercare-MCA-Observed-Stage-Handoff-20261119',
    'Eldercare-MCA-Roots-20261119',
    'Eldercare-MCA-Stage-Handoff-20261119',
    'Eldercare-MCA-Tree-20261119',
    'Eldercare-MCA-Tree-Auto-20261119',
)
FIRST_RUN = 'firstpage-20261119-auto-0022'
DETAIL_RUN = 'inc-20261119-0016'


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise RuntimeError(reason)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def read(path: Path) -> tuple[bytes, dict]:
    data = path.read_bytes()
    value = json.loads(data)
    require(isinstance(value, dict), f'{path.name}: JSON object required')
    return data, value


def frozen_cycle7(root: Path, mirror: Path) -> tuple[dict, dict, dict]:
    """Replay all seven V4 cycles using their frozen ending, not blocked live state."""
    handoff = HISTORY['HANDOFF']['check'](root, mirror=mirror)
    seed_path = root / 'national-area-tree-seeds-20261119.json'
    seeds, seed_sha = HISTORY['FIRST']['load_verified_seeds'](
        seed_path, root / 'area-tree-20261119')
    codes = [item['sbcode'] for item in seeds['seeds']]
    require(len(codes) == 3289 and len(codes) == len(set(codes)),
            'official seed count or uniqueness changed')
    grey_raw, grey_first = read(
        root / 'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json')
    require(sha(grey_raw) == handoff['proof']['firstManifestSha256'],
            'grey frozen first manifest changed')
    object_cache: dict[str, int] = {}
    grey_inventory = HISTORY['snapshot_inventory'](
        mirror, root, handoff['proof']['mirrorSnapshotSha256'], object_cache)
    items = {}
    id_pattern = HISTORY['INC']['DETAIL']['IDENTIFIER']
    for code in codes[:159]:
        HISTORY['_append_page'](
            root, code, grey_first['observations'][code], items, id_pattern)
    cycles = []
    prior_pages = 159
    for number in range(1, 8):
        paths = HISTORY['paths'](number)
        cp_raw, cp = read(root / paths['checkpoint'])
        first_id, detail_id = HISTORY['run_ids'](number)
        first_raw, first = read(
            root / FIRST_REL / 'batch-runs' / f'{first_id}.status.json')
        detail_raw, detail = read(
            root / DETAIL_REL / 'batch-runs' / f'{detail_id}.status.json')
        frozen = {'firstStatus': first_raw, 'detailStatus': detail_raw,
                  **{key: (root / paths[key]).read_bytes()
                     for key in HISTORY['SUFFIXES']}}
        first_manifest = json.loads(frozen['firstManifest'])
        detail_manifest = json.loads(frozen['detailManifest'])
        require(isinstance(first_manifest, dict) and
                isinstance(detail_manifest, dict),
                f'cycle {number} frozen manifest invalid')
        require(type(cp.get('savedPageCount')) is int and
                prior_pages < cp['savedPageCount'] <= len(codes),
                f'cycle {number} saved page count invalid')
        new_observations = {}
        for code in codes[prior_pages:cp['savedPageCount']]:
            observation = first_manifest['observations'][code]
            HISTORY['_append_page'](
                root, code, observation, items, id_pattern)
            new_observations[code] = observation
        waiting_raw, waiting = read(root / paths['waiting'])
        receipt_raw, receipt = read(root / paths['receipt'])
        snapshot_sha = receipt['mirrorSnapshotSha256']
        inventory = HISTORY['snapshot_inventory'](
            mirror, root, snapshot_sha, object_cache)
        cycles.append({
            'checkpoint': cp, 'checkpointRaw': cp_raw,
            'first': first, 'detail': detail, 'frozen': frozen,
            'firstManifest': first_manifest,
            'detailManifest': detail_manifest,
            'newPageObservations': new_observations,
            'queueSummary': HISTORY['_queue_summary'](items),
            'state': waiting, 'stateRaw': waiting_raw,
            'waitingRaw': waiting_raw,
            'receipt': receipt, 'receiptRaw': receipt_raw,
            'snapshotSha': snapshot_sha, 'snapshotInventory': inventory,
        })
        prior_pages = cp['savedPageCount']
    last = cycles[-1]
    final_inventory = last['snapshotInventory']
    final_detail_ids = {
        Path(name).stem for name in final_inventory
        if name.startswith((DETAIL_REL / 'details').as_posix() + '/')
        and name.endswith('.json')
    }
    final_source_inventory = {
        **final_inventory,
        HISTORY['paths'](7)['receipt'].as_posix():
            sha(last['receiptRaw']),
    }
    prior = HISTORY['verify_history_bundle']({
        'handoff': handoff, 'greyFirstManifest': grey_first,
        'greyInventory': grey_inventory, 'seedCodes': codes,
        'cycles': cycles, 'cycleCount': 7,
        'finalStateRaw': last['stateRaw'],
        'finalFirstManifestRaw': last['frozen']['firstManifest'],
        'finalDetailManifestRaw': last['frozen']['detailManifest'],
        'finalLedgerRaw': last['frozen']['ledgerFinal'],
        'finalSourceInventory': final_source_inventory,
        'finalRawSourceInventory': HISTORY['_raw_inventory'](final_inventory),
        'finalObservedCodes': codes[:prior_pages],
        'finalCompletedDetailIds': final_detail_ids,
        'finalQueueSummary': last['queueSummary'],
        'latestSnapshotSha': last['snapshotSha'],
    })
    require(last['checkpoint']['implementationSha256'] == V4['implementation'](),
            'frozen V4 implementation bytes changed')
    return prior, final_inventory, {
        'codes': codes, 'seedSha256': seed_sha,
        'detailManifestRaw': last['frozen']['detailManifest'],
        'ledgerRaw': last['frozen']['ledgerFinal'],
        'receiptRaw': last['receiptRaw'],
    }


def validate_cycle8(value: dict) -> dict:
    """Verify the only allowed post-cycle-7 delta and return an inert proof."""
    prior = value['prior']
    require(prior.get('phase') == 'verified_waiting'
            and prior.get('completedCycles') == 7
            and prior.get('savedPageCount') == 195
            and prior.get('completedDetailCount') == 58
            and prior.get('requestSlots') == 88
            and prior.get('publishable') is False,
            'cycle 7 frozen chain not verified')
    codes, observed = value['seedCodes'], value['observedCodes']
    require(len(codes) == 3289 and len(codes) == len(set(codes))
            and observed == codes[:205]
            and value['latestSnapshotSha256'] ==
            prior['mirrorSnapshotSha256'],
            'official seed prefix or cycle 7 mirror pointer changed')
    first, blocked, stop = (value[key] for key in
                            ('first', 'blocked', 'stop'))
    first_raw, blocked_raw, stop_raw = (value[key] for key in
                                        ('firstRaw', 'blockedRaw', 'stopRaw'))
    scheduler_raw = value['schedulerRunRaw']
    require(json.loads(first_raw) == first
            and blocked_raw == canonical(blocked)
            and stop_raw == canonical(stop)
            and scheduler_raw == canonical(value['schedulerRun']),
            'cycle 8 status or stop original bytes invalid')
    V4['validate_first_progress'](
        first, codes[:195], observed, codes,
        run_id=FIRST_RUN, seed_sha=value['seedSha256'],
        max_areas=10, max_requests=11)
    require(first.get('newlySaved') == 10
            and first.get('attemptedAreas') == 10
            and first.get('requestsThisRun') == 11
            and first.get('publishable') is False
            and blocked.get('schemaVersion') == 1
            and blocked.get('kind') == 'mca-v4-continuation'
            and blocked.get('phase') == 'blocked'
            and blocked.get('stage') == 'first-page-controller'
            and blocked.get('completedCycles') == 7
            and blocked.get('checkpointName') == 'cycle-0007.json'
            and blocked.get('checkpointSha256') == prior['checkpointSha256']
            and blocked.get('activeFirstPageRunId') == FIRST_RUN
            and blocked.get('activeDetailRunId') is None
            and isinstance(blocked.get('error'), str)
            and blocked['error'].startswith('TimeoutExpired:')
            and 'powershell.exe' in blocked['error']
            and all(blocked.get(flag) is False for flag in
                    ('nationalComplete', 'snapshotVerified', 'publishable'))
            and stop.get('schemaVersion') == 1
            and stop.get('kind') == 'mca-v4-scheduler-emergency-stop'
            and stop.get('reasonCode') == 'controller_once_failed'
            and stop.get('publishable') is False
            and value['schedulerRun'].get('cycle') == 8
            and value['schedulerRun'].get('phase') == 'blocked'
            and value['schedulerRun'].get('reasonCode') ==
                'controller_once_failed'
            and value['schedulerRun'].get('publishable') is False
            and value['cycle8CheckpointExists'] is False
            and value['detailRunExists'] is False
            and value['completedDetailCount'] == 58,
            'cycle 8 did not stop cleanly after the 10 first pages')
    moment = HISTORY['moment']
    require(moment(blocked['startedAtUtc']) <= moment(first['startedAtUtc'])
            <= moment(first['endedAtUtc'])
            <= moment(blocked['endedAtUtc'])
            <= moment(stop['stoppedAtUtc']),
            'cycle 8 event ordering invalid')
    old_ledger = value['priorLedgerRaw']
    new_ledger = value['currentLedgerRaw']
    require(sha(old_ledger) == blocked.get('ledgerBeforeSha256'),
            'blocked controller ledger baseline changed')
    slots = HISTORY['ledger_delta'](old_ledger, new_ledger, first, 11)
    require(slots == 11
            and value['priorDetailManifestRaw'] ==
                value['currentDetailManifestRaw'],
            'cycle 8 request slots or untouched detail manifest changed')
    old, current = value['priorInventory'], value['currentInventory']
    require(isinstance(old, dict) and isinstance(current, dict)
            and all(current.get(name) == digest for name, digest in old.items()
                    if name not in (STATUS_REL.as_posix(),
                                    (FIRST_REL / 'manifest.json').as_posix(),
                                    'hourly-request-budget.json'))
            and not set(old) - set(current),
            'cycle 7 source bytes drifted or disappeared')
    pages = {
        (FIRST_REL / f'area-{code}' / 'pages/00001.json').as_posix()
        for code in codes[195:205]
    }
    first_name = (FIRST_REL / 'batch-runs' /
                  f'{FIRST_RUN}.status.json').as_posix()
    receipt_name = HISTORY['paths'](7)['receipt'].as_posix()
    require(set(current) - set(old) == pages | {first_name, receipt_name}
            and {name for name in old if old[name] != current[name]} ==
                {STATUS_REL.as_posix(),
                 (FIRST_REL / 'manifest.json').as_posix(),
                 'hourly-request-budget.json'}
            and current.get(first_name) == sha(first_raw)
            and current.get(receipt_name) == sha(value['priorReceiptRaw'])
            and current.get(STATUS_REL.as_posix()) == sha(blocked_raw)
            and current.get((FIRST_REL / 'manifest.json').as_posix()) ==
                sha(value['currentFirstManifestRaw'])
            and current.get('hourly-request-budget.json') == sha(new_ledger)
            and current.get((DETAIL_REL / 'manifest.json').as_posix()) ==
                sha(value['currentDetailManifestRaw']),
            'cycle 8 inventory delta differs from the allowed first-page-only set')
    added = {name: current[name] for name in sorted(pages)}
    return {
        'schemaVersion': 1,
        'kind': 'mca-v5-cycle8-recovery-attestation',
        'cycle7CheckpointSha256': prior['checkpointSha256'],
        'cycle7MirrorSnapshotSha256': prior['mirrorSnapshotSha256'],
        'cycle7RequestSlots': prior['requestSlots'],
        'seedSha256': value['seedSha256'],
        'firstPageRunId': FIRST_RUN,
        'firstPageStatusSha256': sha(first_raw),
        'firstPageStatusRawBase64': base64.b64encode(first_raw).decode('ascii'),
        'v4BlockedStatusSha256': sha(blocked_raw),
        'v4BlockedStatusRawBase64': base64.b64encode(blocked_raw).decode('ascii'),
        'schedulerStopSha256': sha(stop_raw),
        'schedulerStopRawBase64': base64.b64encode(stop_raw).decode('ascii'),
        'schedulerRunSha256': sha(scheduler_raw),
        'schedulerRunRawBase64':
            base64.b64encode(scheduler_raw).decode('ascii'),
        'cycle7ReceiptSha256': sha(value['priorReceiptRaw']),
        'priorLedgerSha256': sha(old_ledger),
        'recoveryLedgerSha256': sha(new_ledger),
        'recoveryLedgerRawBase64': base64.b64encode(new_ledger).decode('ascii'),
        'priorRequestSlots': prior['requestSlots'],
        'firstRequestSlots': slots,
        'savedPageCount': 205,
        'completedDetailCount': 58,
        'addedPageSha256': added,
        'firstManifestSha256': current[(FIRST_REL / 'manifest.json').as_posix()],
        'firstManifestRawBase64':
            base64.b64encode(value['currentFirstManifestRaw']).decode('ascii'),
        'detailManifestSha256':
            current[(DETAIL_REL / 'manifest.json').as_posix()],
        'detailManifestRawBase64':
            base64.b64encode(value['currentDetailManifestRaw']).decode('ascii'),
        'sourceInventorySha256': sha(canonical(dict(sorted(current.items())))),
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }


def _scheduler_failure() -> tuple[bytes, dict]:
    candidates = []
    for path in SCHEDULER_RUNS.glob('*.json'):
        raw, value = read(path)
        if value.get('cycle') == 8 and value.get('phase') == 'blocked':
            candidates.append((raw, value))
    require(len(candidates) == 1, 'cycle 8 scheduler failure receipt ambiguous')
    return candidates[0]


def load_cycle8(root: Path = ROOT, mirror: Path = MIRROR) -> dict:
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    require(root == ROOT and mirror == MIRROR,
            'recovery source or private mirror root differs')
    prior, old_inventory, frozen = frozen_cycle7(root, mirror)
    first_path = root / FIRST_REL / 'batch-runs' / f'{FIRST_RUN}.status.json'
    first_raw, first = read(first_path)
    blocked_raw, blocked = read(root / STATUS_REL)
    stop_raw, stop = read(root / STOP_REL)
    _seeds, observations, seed_sha, codes = V4['source_audit'](root)
    _queue, complete_ids, _status = V4['detail_audit'](
        root, V4['V3']['modules']())
    latest_raw, latest = read(mirror / 'latest.json')
    require(latest_raw == (mirror / 'latest.json').read_bytes(),
            'private mirror pointer changed during attestation')
    prior_receipt_raw = frozen['receiptRaw']
    current_inventory = {
        path.as_posix(): sha((root / path).read_bytes())
        for path in SYNC['inventory'](root)
    }
    scheduler_raw, scheduler_run = _scheduler_failure()
    bundle = {
        'prior': prior, 'seedCodes': codes,
        'observedCodes': codes[:len(observations)],
        'seedSha256': seed_sha,
        'first': first, 'firstRaw': first_raw,
        'blocked': blocked, 'blockedRaw': blocked_raw,
        'stop': stop, 'stopRaw': stop_raw,
        'schedulerRun': scheduler_run,
        'schedulerRunRaw': scheduler_raw,
        'priorInventory': old_inventory,
        'currentInventory': current_inventory,
        'priorLedgerRaw': frozen['ledgerRaw'],
        'currentLedgerRaw': (root / 'hourly-request-budget.json').read_bytes(),
        'currentFirstManifestRaw':
            (root / FIRST_REL / 'manifest.json').read_bytes(),
        'priorDetailManifestRaw': frozen['detailManifestRaw'],
        'currentDetailManifestRaw':
            (root / DETAIL_REL / 'manifest.json').read_bytes(),
        'latestSnapshotSha256': latest.get('snapshotSha256'),
        'cycle8CheckpointExists': any(path.exists() for path in
                                      V4['cycle_paths'](root, 8).values()),
        'detailRunExists': (root / DETAIL_REL / 'batch-runs' /
                            f'{DETAIL_RUN}.status.json').exists(),
        'completedDetailCount': len(complete_ids),
        'priorReceiptRaw': prior_receipt_raw,
    }
    candidate = validate_cycle8(bundle)
    require({path.as_posix(): sha((root / path).read_bytes())
             for path in SYNC['inventory'](root)} == current_inventory,
            'source inventory changed during recovery attestation')
    if ATTEST_PATH.exists():
        attested_raw, attested = read(ATTEST_PATH)
        expected = {**candidate, 'attestedAtUtc': attested.get('attestedAtUtc')}
        require(attested_raw == canonical(attested) and attested == expected,
                'existing V5 attestation differs from verified source')
    return bundle


def _default_runtime() -> dict:
    probe = runpy.run_path(str(PROJECT / 'scripts/mca-windows-probe-v5.py'),
                           run_name='mca_cycle8_recovery_runtime')
    return probe['observe_quiet_runtime']()


def attest_bundle(value: dict, destination: Path, *, runtime=_default_runtime) -> dict:
    observation = runtime()
    require(isinstance(observation, dict)
            and isinstance(observation.get('tasks'), dict)
            and set(observation['tasks']) == set(TASK_NAMES)
            and all(state == 'Disabled'
                    for state in observation['tasks'].values())
            and observation.get('processes') == [],
            'nine MCA tasks must be Disabled and no MCA process may run')
    proof = {**validate_cycle8(value),
             'attestedAtUtc': datetime.now(timezone.utc).isoformat()}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                           0o600), 'wb') as output:
        output.write(canonical(proof))
        output.flush()
        os.fsync(output.fileno())
    return proof


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--attest', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.check:
            bundle = load_cycle8()
            proof = validate_cycle8(bundle)
            proof['attestationPresent'] = ATTEST_PATH.exists()
        else:
            modules = V4['V3']['modules']()
            with modules['fetcher']['exclusive_run_lock'](
                    ROOT / 'batch-runs/stage-handoff-lock'):
                with modules['tree']['controller_lock'](ROOT / 'batch-runs'):
                    with modules['fetcher']['exclusive_run_lock'](ROOT):
                        observation = _default_runtime()
                        bundle = load_cycle8()
                        proof = attest_bundle(
                            bundle, ATTEST_PATH,
                            runtime=lambda: observation)
        summary = {key: proof[key] for key in
                   ('kind', 'cycle7CheckpointSha256',
                    'cycle7MirrorSnapshotSha256', 'firstPageRunId',
                    'firstPageStatusSha256', 'savedPageCount',
                    'completedDetailCount', 'priorRequestSlots',
                    'firstRequestSlots', 'sourceInventorySha256',
                    'publishable')}
        summary['addedPageCount'] = len(proof['addedPageSha256'])
        summary['attestationPresent'] = ATTEST_PATH.exists()
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError,
            json.JSONDecodeError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
