"""Independently verify the first post-grey MCA V4 continuation cycle.

Only reads private local evidence. It never contacts MCA, changes a source file,
starts a collector, or treats a verified partial cycle as publishable coverage.
Exit 0 means verified_waiting; 1 means not_started/running; 2 means blocked.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy

PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
MIRROR = (PROJECT.parent / 'newdata/mca-private-raw-20261119').resolve()
HANDOFF = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v4-grey-handoff.py'),
                         run_name='mca_v4_continuation_readonly_handoff')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v4_continuation_readonly_first')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                     run_name='mca_v4_continuation_readonly_detail')
V3 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                    run_name='mca_v4_continuation_readonly_prior')
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'),
                      run_name='mca_v4_continuation_readonly_mirror')
FIRST_REL = Path('national-area-first-pages-20261119')
DETAIL_REL = Path('national-incremental-details-20261119')
STATUS_REL = Path('batch-runs/interleave-v4-continuation.status.json')
CYCLE_BASE = Path('batch-runs/interleave-v4-continuation-checkpoints/cycle-0001')
CHECKPOINT_REL = Path(str(CYCLE_BASE) + '.json')
RECEIPT_REL = Path(str(CYCLE_BASE) + '.mirror-receipt.json')
SUFFIXES = {'firstManifest': 'first-manifest.json',
            'detailManifest': 'detail-manifest.json',
            'ledgerBefore': 'ledger-before.json',
            'ledgerFirst': 'ledger-first.json',
            'ledgerFinal': 'ledger-final.json'}
MUTABLE_GREY = {'hourly-request-budget.json',
                (FIRST_REL / 'manifest.json').as_posix(),
                (DETAIL_REL / 'manifest.json').as_posix()}
SHA = re.compile(r'[0-9a-f]{64}\Z')
RAW_KINDS = {'institutionListPage', 'institutionDetailPair',
             'detailEndpointCheckpoint', 'detailSourceBinding'}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def read(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: expected JSON object')
    return raw, value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def moment(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise RuntimeError('request or child time invalid') from error
    require(parsed.tzinfo is not None, 'request or child time lacks timezone')
    return parsed.astimezone(timezone.utc)


def ledger_slots(raw: bytes) -> list[datetime]:
    value = json.loads(raw)
    require(isinstance(value, dict) and value.get('schemaVersion') == 1
            and value.get('windowSeconds') == 3600
            and value.get('limit') == 60
            and isinstance(value.get('requestStartedAtUtc'), list),
            'shared ledger structure invalid')
    slots = [moment(item) for item in value['requestStartedAtUtc']]
    require(slots == sorted(set(slots)) and len(slots) <= 60,
            'shared ledger slots invalid')
    return slots


def ledger_delta(before: bytes, after: bytes, child: dict, cap: int) -> int:
    old, current = ledger_slots(before), ledger_slots(after)
    count = child.get('requestsThisRun')
    require(type(count) is int and 0 <= count <= cap and len(current) >= count,
            'child request slot count invalid')
    retained = current[:-count] if count else current
    new = current[-count:] if count else []
    require(retained == old[len(old) - len(retained):] and len(retained) <= len(old),
            'shared ledger changed outside chronological pruning')
    require(not new or not old or new[0] > old[-1],
            'new request slots overlap prior ledger')
    start, end = moment(child.get('startedAtUtc')), moment(child.get('endedAtUtc'))
    require(start <= end and all(start <= item <= end for item in new),
            'new request slot outside child time window')
    require(all((right - left).total_seconds() >= 60
                for left, right in zip(current, current[1:])),
            'shared request slots violate 60-second minimum')
    return count


def classify_state(state: dict | None, checkpoint_exists: bool) -> str:
    if state is None:
        return 'blocked' if checkpoint_exists else 'not_started'
    if not isinstance(state, dict):
        return 'blocked'
    if state.get('phase') in ('running_first', 'running_detail', 'verifying'):
        return 'running'
    if state.get('phase') == 'waiting' and checkpoint_exists:
        return 'candidate_waiting'
    return 'blocked'


def _raw_source(name: str) -> bool:
    return SYNC['category'](Path(name)) in RAW_KINDS


def verify_bundle(e: dict) -> dict:
    """Check a fully read evidence bundle, including synthetic fixtures."""
    handoff, proof = e['handoff'], e['handoff']['proof']
    state, cp = e['state'], e['checkpoint']
    frozen = e['frozen']
    first, detail = e['first'], e['detail']
    first_id, detail_id = proof['nextFirstRunId'], proof['nextDetailRunId']
    cp_raw, state_raw = e['checkpointRaw'], e['stateRaw']
    require(proof.get('savedPageCount') == 159
            and proof.get('completedDetailCount') == 41
            and proof.get('publishable') is False
            and SHA.fullmatch(str(handoff.get('proofSha256', ''))) is not None,
            'grey handoff boundary invalid')
    require(cp_raw == canonical(cp) and e['receiptRaw'] == canonical(e['receipt']),
            'continuation checkpoint or mirror receipt is not canonical')
    require(cp.get('schemaVersion') == 1
            and cp.get('kind') == 'mca-v4-continuation-cycle'
            and cp.get('cycleNumber') == 1
            and cp.get('priorCheckpointSha256') == proof['greyCheckpointSha256']
            and cp.get('handoffProofSha256') == handoff['proofSha256']
            and cp.get('firstRunId') == first_id
            and cp.get('detailRunId') == detail_id
            and cp.get('firstOutcome') == 'partial'
            and cp.get('savedPageCount') == 160
            and cp.get('completedDetailCount') == 42
            and cp.get('newListPages') == 1
            and cp.get('newCompleteDetails') == 1
            and isinstance(cp.get('implementationSha256'), dict)
            and bool(cp['implementationSha256'])
            and all(SHA.fullmatch(str(value)) for value in
                    cp['implementationSha256'].values())
            and cp.get('nationalComplete') is False
            and cp.get('snapshotVerified') is False
            and cp.get('publishable') is False,
            'first continuation checkpoint counts or chain invalid')
    hashes = cp.get('fileSha256')
    require(isinstance(hashes, dict) and set(hashes) == set(frozen)
            and set(frozen) == {'firstStatus', 'detailStatus',
                                'firstManifest', 'detailManifest',
                                'ledgerBefore', 'ledgerFirst', 'ledgerFinal'}
            and all(hashes[key] == sha(value) for key, value in frozen.items()),
            'frozen child, manifest or ledger hash differs from checkpoint')
    require(json.loads(frozen['firstStatus']) == first
            and json.loads(frozen['detailStatus']) == detail,
            'child status differs from frozen bytes')
    require(state_raw == e['waitingRaw'] == canonical(state)
            and state.get('schemaVersion') == 1
            and state.get('kind') == 'mca-v4-continuation'
            and state.get('phase') == 'waiting'
            and state.get('completedCycles') == 1
            and state.get('checkpointName') == CHECKPOINT_REL.name
            and state.get('checkpointSha256') == sha(cp_raw)
            and state.get('mirrorReceiptName') == RECEIPT_REL.name
            and state.get('handoffProofSha256') == handoff['proofSha256']
            and state.get('implementationSha256') == cp.get('implementationSha256')
            and state.get('activeFirstPageRunId') == first_id
            and state.get('activeDetailRunId') == detail_id
            and state.get('savedPageCount') == 160
            and state.get('completedDetailCount') == 42
            and state.get('newListPages') == 1
            and state.get('newCompleteDetails') == 1
            and state.get('firstStatusSha256') == hashes['firstStatus']
            and state.get('firstManifestSha256') == hashes['firstManifest']
            and state.get('ledgerBeforeSha256') == hashes['ledgerBefore']
            and state.get('ledgerAfterFirstSha256') == hashes['ledgerFirst']
            and state.get('ledgerFinalSha256') == hashes['ledgerFinal']
            and state.get('nationalComplete') is False
            and state.get('snapshotVerified') is False
            and state.get('publishable') is False,
            'continuation waiting state differs from frozen cycle')
    require(e['receipt'].get('schemaVersion') == 1
            and e['receipt'].get('kind') == 'mca-v4-continuation-mirror-receipt'
            and e['receipt'].get('cycleNumber') == 1
            and e['receipt'].get('checkpointSha256') == sha(cp_raw)
            and e['receipt'].get('waitingStatusSha256') == sha(state_raw)
            and e['receipt'].get('mirrorSnapshotSha256') == e['mirrorSnapshotSha']
            and e['receipt'].get('publishable') is False
            and e['latestSnapshotSha'] == e['mirrorSnapshotSha'],
            'continuation mirror receipt or latest pointer invalid')
    require(first.get('runId') == first_id and first.get('phase') == 'finished'
            and first.get('exitCode') == 1 and first.get('error') is None
            and first.get('rateLimited') is False
            and first.get('reusedCache') == 159
            and first.get('attemptedAreas') == 1
            and first.get('newlySaved') == 1
            and first.get('pendingAreas') == 3129
            and first.get('lastAreaCode') == e['seedCodes'][159]
            and first.get('sourceSeedSha256') ==
            e['firstManifest']['sourceSeedSha256']
            and first.get('seedCount') == 3289
            and type(cp.get('firstRequestCap')) is int
            and 1 <= cp['firstRequestCap'] <= 20
            and detail.get('runId') == detail_id
            and detail.get('phase') == 'finished'
            and detail.get('exitCode') in (0, 1)
            and detail.get('error') is None
            and detail.get('rateLimited') is False
            and detail.get('newlySavedDetails') == 1
            and detail.get('completedDetailCount') == 42
            and detail.get('sourceInventorySha256') ==
            e['detailManifest'].get('sourceInventorySha256')
            and detail.get('uniqueIdCount') ==
            e['detailManifest'].get('uniqueIdCount')
            and type(cp.get('detailRequestCap')) is int
            and 1 <= cp['detailRequestCap'] <= 30,
            'first continuation child statuses differ from raw progress')
    first_count = ledger_delta(frozen['ledgerBefore'], frozen['ledgerFirst'],
                               first, cp['firstRequestCap'])
    detail_count = ledger_delta(frozen['ledgerFirst'], frozen['ledgerFinal'],
                                detail, cp['detailRequestCap'])
    require(sha(frozen['ledgerBefore']) == proof['ledgerSha256']
            and moment(state['startedAtUtc']) <= moment(first['startedAtUtc'])
            and moment(first['endedAtUtc']) <= moment(detail['startedAtUtc'])
            and moment(detail['endedAtUtc']) <= moment(state['endedAtUtc']),
            'cross-cycle ledger or controller time sequence invalid')
    first_manifest = e['firstManifest']
    detail_manifest = e['detailManifest']
    old_first = e['greyFirstManifest']
    codes = e['seedCodes']
    require(len(codes) == 3289 and len(set(codes)) == 3289
            and old_first.get('completedAreaCount') == 159
            and old_first.get('completedAreaCodes') == codes[:159]
            and old_first.get('sourceSeedSha256') ==
            first_manifest.get('sourceSeedSha256')
            and first_manifest.get('seedCount') == 3289
            and first_manifest.get('completedAreaCount') == 160
            and first_manifest.get('completedAreaCodes') == codes[:160]
            and set(first_manifest.get('observations', {})) == set(codes[:160])
            and first_manifest.get('pendingAreaCount') == 3129
            and e['firstObservedCodes'] == codes[:160]
            and all(first_manifest['observations'][code]
                    == old_first['observations'][code] for code in codes[:159])
            and first_manifest.get('nationalComplete') is False
            and first_manifest.get('snapshotVerified') is False
            and first_manifest.get('publishable') is False,
            'first-page manifest or historical observations differ from raw cache')
    require(detail_manifest.get('sourceFirstPageManifestSha256') ==
            hashes['firstManifest']
            and detail_manifest.get('sourceSeedSha256') ==
            first_manifest.get('sourceSeedSha256')
            and detail_manifest.get('completedAreaCount') == 160
            and detail_manifest.get('pendingAreaCount') == 3129
            and detail_manifest.get('completedDetailCount') == 42
            and len(e['completedDetailIds']) == 42
            and detail_manifest.get('uniqueIdCount', 0) >= 42
            and detail_manifest.get('nationalComplete') is False
            and detail_manifest.get('snapshotVerified') is False
            and detail_manifest.get('publishable') is False,
            'detail manifest or raw dual-endpoint completion differs')
    grey, current, raw_sources = (e['greyInventory'], e['currentInventory'],
                                  e['rawSourceInventory'])
    require(grey.get((FIRST_REL / 'manifest.json').as_posix()) ==
            proof['firstManifestSha256']
            and grey.get((DETAIL_REL / 'manifest.json').as_posix()) ==
            proof['detailManifestSha256']
            and grey.get('hourly-request-budget.json') == proof['ledgerSha256'],
            'grey mirror baseline disagrees with handoff proof')
    require(all(current.get(name) == digest for name, digest in grey.items()
                if name not in MUTABLE_GREY),
            'grey historical source changed in continuation mirror')
    added = cp.get('addedSourceSha256')
    prior_raw = {name: digest for name, digest in grey.items() if _raw_source(name)}
    require(isinstance(added, dict) and bool(added)
            and not set(added) & set(prior_raw)
            and all(_raw_source(name) and SHA.fullmatch(str(digest))
                    for name, digest in added.items())
            and raw_sources == {**prior_raw, **added}
            and all(current.get(name) == digest for name, digest in added.items()),
            'new or historical raw source, partial checkpoint, or binding changed')
    expected_page = (FIRST_REL / f'area-{codes[159]}' / 'pages/00001.json').as_posix()
    new_pages = {name for name in added if name.startswith(str(FIRST_REL) + '/')}
    new_pairs = [name for name in added if
                 name.startswith((DETAIL_REL / 'details').as_posix() + '/')
                 and name.endswith('.json')]
    require(new_pages == {expected_page} and len(new_pairs) == 1
            and Path(new_pairs[0]).stem in e['completedDetailIds'],
            'new first page or complete dual-endpoint detail source missing')
    required = {
        STATUS_REL.as_posix(): sha(state_raw),
        CHECKPOINT_REL.as_posix(): sha(cp_raw),
        (Path(str(CYCLE_BASE) + '.waiting-status.json')).as_posix():
            sha(e['waitingRaw']),
        (FIRST_REL / 'manifest.json').as_posix(): hashes['firstManifest'],
        (DETAIL_REL / 'manifest.json').as_posix(): hashes['detailManifest'],
        'hourly-request-budget.json': hashes['ledgerFinal'],
        (FIRST_REL / 'batch-runs' / (first_id + '.status.json')).as_posix():
            hashes['firstStatus'],
        (DETAIL_REL / 'batch-runs' / (detail_id + '.status.json')).as_posix():
            hashes['detailStatus'],
        **{(Path(str(CYCLE_BASE) + '.' + SUFFIXES[key])).as_posix(): hashes[key]
           for key in SUFFIXES},
        **added,
    }
    require(all(current.get(name) == digest for name, digest in required.items()),
            'mirror snapshot missing checkpoint, live index, ledger, or new source')
    return {'phase': 'verified_waiting', 'cycle': 1,
            'savedPageCount': 160, 'completedDetailCount': 42,
            'newListPages': 1, 'newCompleteDetails': 1,
            'requestSlots': first_count + detail_count,
            'checkpointSha256': sha(cp_raw),
            'mirrorSnapshotSha256': e['mirrorSnapshotSha'],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}


def verify(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    """Re-audit local original bytes and the content-addressed private mirror."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    require(root == ROOT and mirror == MIRROR,
            'continuation verifier source or mirror root differs')
    handoff = HANDOFF['check'](root, mirror=mirror)
    status_path, cp_path = root / STATUS_REL, root / CHECKPOINT_REL
    if not status_path.exists():
        phase = classify_state(None, cp_path.exists())
        return {'phase': phase, 'requestsSent': 0, 'publishable': False}
    state_raw, state = read(status_path)
    phase = classify_state(state, cp_path.exists())
    if phase != 'candidate_waiting':
        return {'phase': phase, 'requestsSent': 0, 'publishable': False}
    cp_raw, cp = read(cp_path)
    first_id, detail_id = (handoff['proof']['nextFirstRunId'],
                           handoff['proof']['nextDetailRunId'])
    first_raw, first = read(root / FIRST_REL / 'batch-runs' /
                            (first_id + '.status.json'))
    detail_raw, detail = read(root / DETAIL_REL / 'batch-runs' /
                              (detail_id + '.status.json'))
    frozen = {'firstStatus': first_raw, 'detailStatus': detail_raw}
    for key, suffix in SUFFIXES.items():
        frozen[key] = (root / (str(CYCLE_BASE) + '.' + suffix)).read_bytes()
    waiting_raw = (root / (str(CYCLE_BASE) + '.waiting-status.json')).read_bytes()
    receipt_raw, receipt = read(root / RECEIPT_REL)
    require(frozen['firstManifest'] == (root / FIRST_REL / 'manifest.json').read_bytes()
            and frozen['detailManifest'] == (root / DETAIL_REL / 'manifest.json').read_bytes()
            and frozen['ledgerFinal'] == (root / 'hourly-request-budget.json').read_bytes(),
            'live manifest or ledger differs from frozen continuation cycle')
    grey_raw, grey_first = read(root /
        'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json')
    require(sha(grey_raw) == handoff['proof']['firstManifestSha256'],
            'grey first-page manifest snapshot changed')
    first_manifest = json.loads(frozen['firstManifest'])
    detail_manifest = json.loads(frozen['detailManifest'])
    require(isinstance(first_manifest, dict) and isinstance(detail_manifest, dict),
            'frozen first-page or detail manifest is not an object')
    seeds, seed_sha = FIRST['load_verified_seeds'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119')
    observations = FIRST['scan_cache'](root / FIRST_REL, seeds['seeds'], seed_sha)
    ordered = [item['sbcode'] for item in seeds['seeds']]
    expected_first = FIRST['progress_document'](
        root / 'national-area-tree-seeds-20261119.json',
        seed_sha, seeds['seeds'], observations)
    expected_first.pop('auditedAtUtc')
    actual_first = dict(first_manifest)
    actual_first.pop('auditedAtUtc', None)
    require(actual_first == expected_first,
            'first-page manifest differs from verified original HTTP pages')
    queue = INC['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / FIRST_REL)
    completed, _attested = INC['scan_incremental_cache'](root / DETAIL_REL, queue)
    expected_detail = {
        'schemaVersion': 1, 'scope': queue['scope'],
        'sourceSeedSha256': queue['sourceSeedSha256'],
        'sourceInventorySha256': queue['sourceInventorySha256'],
        'sourceFirstPageManifestSha256': queue['sourceFirstPageManifestSha256'],
        'completedAreaCount': queue['completedAreaCount'],
        'pendingAreaCount': queue['pendingAreaCount'],
        'uniqueIdCount': queue['uniqueIdCount'],
        'completedDetailCount': len(completed),
        'detailsCompleteForCurrentPartialObservation':
            len(completed) == queue['uniqueIdCount'],
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }
    actual_detail = dict(detail_manifest)
    actual_detail.pop('auditedAtUtc', None)
    require(actual_detail == expected_detail,
            'detail manifest differs from verified dual-endpoint cache')
    modules = V3['modules']()
    audited_detail = V3['audit_detail_batch'](
        root, modules, detail_id, previous_completed=41, max_ids=1,
        max_requests=cp.get('detailRequestCap', 0))
    require(audited_detail == detail,
            'detail child status differs from original endpoint evidence')
    _, grey_inventory = HANDOFF['snapshot_inventory'](
        mirror, handoff['proof']['mirrorSnapshotSha256'], expected_count=1035)
    latest_raw, latest = read(mirror / 'latest.json')
    mirror_sha = receipt.get('mirrorSnapshotSha256')
    require(isinstance(mirror_sha, str) and SHA.fullmatch(mirror_sha)
            and latest == {'schemaVersion': 1, 'snapshotSha256': mirror_sha},
            'private mirror latest pointer disagrees with continuation receipt')
    snapshot_raw, snapshot = read(mirror / 'snapshots' / (mirror_sha + '.json'))
    require(sha(snapshot_raw) == mirror_sha
            and snapshot.get('sourceRoot') == str(root)
            and type(snapshot.get('fileCount')) is int,
            'private mirror snapshot hash, root or count invalid')
    _, current_inventory = HANDOFF['snapshot_inventory'](
        mirror, mirror_sha, root=root, expected_count=snapshot['fileCount'])
    inventory = {path.as_posix() for path in SYNC['inventory'](root)}
    require(inventory == set(current_inventory) | {RECEIPT_REL.as_posix()},
            'private mirror snapshot omits or adds a source file')
    raw_sources = {path.as_posix(): sha((root / path).read_bytes())
                   for path in SYNC['inventory'](root)
                   if _raw_source(path.as_posix())}
    result = verify_bundle({
        'handoff': handoff, 'state': state, 'stateRaw': state_raw,
        'checkpoint': cp, 'checkpointRaw': cp_raw,
        'first': first, 'detail': detail, 'frozen': frozen,
        'waitingRaw': waiting_raw, 'receipt': receipt,
        'receiptRaw': receipt_raw, 'greyInventory': grey_inventory,
        'currentInventory': current_inventory,
        'rawSourceInventory': raw_sources,
        'firstManifest': first_manifest, 'detailManifest': detail_manifest,
        'greyFirstManifest': grey_first, 'firstObservedCodes':
            [code for code in ordered if code in observations],
        'completedDetailIds': completed, 'seedCodes': ordered,
        'mirrorSnapshotSha': mirror_sha,
        'latestSnapshotSha': latest['snapshotSha256'],
    })
    require(status_path.read_bytes() == state_raw
            and cp_path.read_bytes() == cp_raw
            and (root / RECEIPT_REL).read_bytes() == receipt_raw
            and (mirror / 'latest.json').read_bytes() == latest_raw
            and {path.as_posix() for path in SYNC['inventory'](root)} == inventory
            and all(sha((root / name).read_bytes()) == digest
                    for name, digest in raw_sources.items()),
            'continuation evidence changed during read-only verification')
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', required=True, action='store_true')
    parser.parse_args(argv)
    try:
        result = verify()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if result['phase'] == 'verified_waiting' else 1 if result['phase'] in (
            'not_started', 'running') else 2
    except (OSError, ValueError, TypeError, KeyError, RuntimeError,
            json.JSONDecodeError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'nationalComplete': False, 'publishable': False},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
