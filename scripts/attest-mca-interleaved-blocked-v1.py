"""Offline, one-time attestation of one SHA-pinned blocked MCA controller.

This script never requests the MCA website. The old controller, child run and
mirror are read-only; only a separate private attestation directory is written.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
SOURCE = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
TARGET = Path('C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119')
CONTROLLER_ID = 'cycle-20261120-live1'
CONTROLLER = SOURCE.parent / 'mca-interleaved-controller/runs' / CONTROLLER_ID
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
EXPECTED = {
    'controllerRunId': CONTROLLER_ID,
    'controllerStatusSha256':
        '259953cc37fcbc66962ac1bb8a71161210676272e25cdf10e6b2e0be911d17b1',
    'childRunId': 'cycle-20261120-live1-f0001',
    'childReceiptSha256':
        '662fcf65680a6fdea165bfefe87bfc18b5eed1871487dd33d287790046503429',
    'mirrorSnapshotSha256':
        '24fc03292593bbe79affe48d0eb6ec7d1d4b1d49865316c42892ce510d50a762',
    'proofSha256':
        '0006909a2c484f0312e0eb9103335c5409dc37cdbf098e681936d99a850e1aa9',
    'firstCountAfter': 227,
}
SCOPE = 'private-sealed-mca-area-page-observation-bytes-no-publish-claim'
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'),
                      run_name='mca_blocked_attestation_sync')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def with_ledger_pin(expected: dict, ledger_raw: bytes) -> dict:
    """Freeze the current shared ledger only after other collectors have stopped."""
    actual = digest(ledger_raw)
    pinned = expected.get('ledgerSnapshotSha256')
    require(pinned is None or pinned == actual,
            'attested hourly ledger SHA differs')
    return {**expected, 'ledgerSnapshotSha256': actual}


def read_file(path: Path) -> bytes:
    require(path.is_file() and not path.is_symlink(), 'attestation input missing or unsafe')
    return path.read_bytes()


def read_json(path: Path):
    value = json.loads(read_file(path))
    require(isinstance(value, dict), 'attestation JSON object invalid')
    return value


def moment(value):
    require(isinstance(value, str), 'attestation time invalid')
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None, 'attestation time zone missing')
    return parsed


def evidence_folder(controller: Path):
    return controller.parent.parent / 'attestations' / controller.name


def audit_evidence(source: Path, target: Path, controller: Path,
                   expected: dict, ledger_raw: bytes) -> dict:
    """Recompute all pinned bytes and one child-run/ledger reconciliation."""
    source, target, controller = Path(source), Path(target), Path(controller)
    require(not any(path.is_symlink() for path in (source, target, controller)),
            'attestation root symlink rejected')
    source, target, controller = source.resolve(), target.resolve(), controller.resolve()
    require(controller == source.parent / 'mca-interleaved-controller/runs' /
            expected['controllerRunId'], 'attestation controller path differs')
    status_raw = read_file(controller / 'status.json')
    require(digest(status_raw) == expected['controllerStatusSha256'],
            'blocked controller status SHA differs')
    status = json.loads(status_raw)
    require(isinstance(status, dict)
            and status.get('controllerRunId') == expected['controllerRunId']
            and status.get('phase') == 'blocked'
            and status.get('errorType') == 'RuntimeProbeError'
            and status.get('completedBatches') == 1
            and status.get('cursor') == 1
            and isinstance(status.get('counts'), dict)
            and status['counts'].get('first') == expected['firstCountAfter']
            and all(status.get(key) is False for key in FLAGS),
            'blocked controller state differs')
    batches = status.get('batches')
    require(isinstance(batches, list) and len(batches) == 1,
            'blocked controller must have exactly one child batch')
    batch = batches[0]
    require(isinstance(batch, dict) and batch.get('lane') == 'first'
            and batch.get('runId') == expected['childRunId']
            and batch.get('phase') == 'finished'
            and batch.get('newlyCompleted') == 5
            and batch.get('requestSlots') == 6
            and batch.get('snapshotSha256') == expected['mirrorSnapshotSha256'],
            'blocked controller child checkpoint differs')

    area_runs = source / 'national-area-page-observations-v1/runs'
    owned_area_runs = {path.name for path in area_runs.iterdir()
                       if path.name.startswith(expected['controllerRunId'] + '-')}
    require(owned_area_runs == {expected['childRunId']},
            'uncheckpointed child area run exists')
    new_runs = source.parent / 'mca-newpage-detail-collection/runs'
    if new_runs.exists():
        require(not any(path.name.startswith(expected['controllerRunId'] + '-')
                        for path in new_runs.iterdir()),
                'uncheckpointed child new-page run exists')
    date = expected['controllerRunId'].split('-')[1]
    legacy_prefix = (f'detailauto-{date}-' +
                     digest(expected['controllerRunId'].encode('ascii'))[:4])
    for relative in ('mca-detail-collection/schedulers',
                     'mca-detail-collection/runs'):
        folder = source.parent / relative
        if folder.exists():
            require(not any(path.name.startswith(legacy_prefix)
                            for path in folder.iterdir()),
                    'uncheckpointed child legacy-detail run exists')
    child = area_runs / expected['childRunId']
    require(child.is_dir() and not child.is_symlink(), 'attested child run missing')
    plan, child_status = read_json(child / 'plan.json'), read_json(child / 'status.json')
    receipt_raw = read_file(child / 'receipt.json')
    require(digest(receipt_raw) == expected['childReceiptSha256'],
            'attested child receipt SHA differs')
    receipt = json.loads(receipt_raw)
    tasks = plan.get('selectedPages')
    require(plan.get('runId') == child_status.get('runId') ==
            receipt.get('runId') == expected['childRunId']
            and plan.get('lane') == 'first'
            and plan.get('maxPages') == 5
            and plan.get('maxRequests') == 12
            and child_status.get('phase') == 'finished'
            and child_status.get('error') is None
            and child_status.get('requestsThisRun') == 6
            and receipt.get('kind') == 'mca-area-pages-run-receipt'
            and isinstance(tasks, list) and len(tasks) == 5
            and all(document.get(flag) is False
                    for document in (plan, child_status, receipt)
                    for flag in FLAGS), 'attested child run schema differs')
    codes = []
    for task in tasks:
        require(isinstance(task, dict)
                and isinstance(task.get('areaCode'), str)
                and re.fullmatch(r'[0-9]{12}', task['areaCode'])
                and task.get('pageNumber') == 1
                and task.get('firstPageSha256') is None,
                'attested first-page task invalid')
        codes.append(task['areaCode'])
    require(len(set(codes)) == 5
            and child_status.get('completedPages') ==
            [f'{code}:1' for code in codes],
            'attested five-page completion differs')
    expected_files = {'plan.json', 'status.json'} | {
        f'pages/area-{code}/00001.json' for code in codes}
    actual_files = {path.relative_to(child).as_posix(): path
                    for path in child.rglob('*') if path.is_file()}
    require(set(actual_files) == expected_files | {'receipt.json'}
            and not any(path.is_symlink() for path in actual_files.values()),
            'attested child file inventory differs')
    inventory = {name: digest(read_file(actual_files[name]))
                 for name in sorted(expected_files)}
    require(receipt.get('filesSha256') == inventory,
            'attested child receipt inventory SHA differs')

    sidecar = target / 'area-page-observations'
    require(sidecar.is_dir() and not sidecar.is_symlink(),
            'attested mirror sidecar missing')
    snapshot_sha = expected['mirrorSnapshotSha256']
    snapshot_raw = read_file(sidecar / 'snapshots' / f'{snapshot_sha}.json')
    require(digest(snapshot_raw) == snapshot_sha,
            'attested mirror snapshot SHA differs')
    snapshot = json.loads(snapshot_raw)
    rows = snapshot.get('files') if isinstance(snapshot, dict) else None
    require(isinstance(snapshot, dict)
            and snapshot.get('schemaVersion') == 1
            and snapshot.get('scope') == SCOPE
            and snapshot.get('sourceRoot') == str(source)
            and isinstance(rows, list)
            and snapshot.get('fileCount') == len(rows)
            and all(snapshot.get(key) is False for key in FLAGS),
            'attested mirror snapshot schema differs')
    SYNC['verify_area_rows'](source, sidecar, rows)
    child_rows = {row['sourceRelativePath']: row for row in rows
                  if row['sourceRelativePath'].startswith(expected['childRunId'] + '/')}
    expected_rows = {f'{expected["childRunId"]}/{name}'
                     for name in expected_files | {'receipt.json'}}
    require(set(child_rows) == expected_rows,
            'attested child mirror does not contain exactly eight files')

    require(isinstance(ledger_raw, bytes)
            and digest(ledger_raw) == expected['ledgerSnapshotSha256'],
            'attested hourly ledger SHA differs')
    ledger = json.loads(ledger_raw)
    values = ledger.get('requestStartedAtUtc') if isinstance(ledger, dict) else None
    require(isinstance(ledger, dict)
            and ledger.get('schemaVersion') == 1
            and ledger.get('windowSeconds') == 3600
            and ledger.get('limit') == 60
            and isinstance(values, list) and len(values) <= 60,
            'attested hourly ledger schema differs')
    slots = [moment(value) for value in values]
    require(slots == sorted(set(slots)), 'attested hourly ledger order differs')
    start, end = (moment(child_status[key])
                  for key in ('startedAtUtc', 'endedAtUtc'))
    require(moment(status['startedAtUtc']) <= start <= end <=
            moment(status['endedAtUtc']),
            'attested run times differ')
    require(sum(start <= slot <= end for slot in slots) == 6,
            'attested child must occupy exactly six ledger slots')
    return {'schemaVersion': 1,
            'kind': 'mca-interleaved-blocked-attestation',
            **{key: expected[key] for key in (
                'controllerRunId', 'controllerStatusSha256', 'childRunId',
                'childReceiptSha256', 'mirrorSnapshotSha256',
                'ledgerSnapshotSha256')},
            'completedPages': 5, 'requestSlots': 6, **FLAGS}


def production_semantic_check(source: Path, target: Path, snapshot_sha: str):
    """Validate the pinned child itself, independent of later unrelated runs."""
    require(snapshot_sha == EXPECTED['mirrorSnapshotSha256'],
            'attested mirror snapshot differs')
    area = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                          run_name='mca_blocked_attestation_area')
    child = source / 'national-area-page-observations-v1/runs' / EXPECTED['childRunId']
    plan = read_json(child / 'plan.json')
    tasks = plan.get('selectedPages')
    require(isinstance(tasks, list) and len(tasks) == 5,
            'attested area-page task list differs')
    for task in tasks:
        code = task['areaCode']
        wrapper = read_json(child / f'pages/area-{code}/00001.json')
        area['verify_wrapper'](wrapper, 1, code)
    return True


def production_quiet_runtime():
    core = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'),
                          run_name='mca_blocked_attestation_runtime')
    core['quiet_runtime']()


def inputs(source, target, controller, expected, semantic_checker):
    source, target, controller = Path(source), Path(target), Path(controller)
    if source.resolve() == SOURCE:
        require(target.resolve() == TARGET.resolve()
                and controller.resolve() == CONTROLLER
                and expected is None and semantic_checker is None,
                'production attestation cannot replace safety dependencies')
        return SOURCE, TARGET.resolve(), CONTROLLER, EXPECTED, production_semantic_check
    require(Path(tempfile.gettempdir()).resolve() in source.resolve().parents
            and Path(tempfile.gettempdir()).resolve() in target.resolve().parents
            and expected is not None and callable(semantic_checker),
            'test attestation requires temporary roots and checker')
    return source.resolve(), target.resolve(), controller.resolve(), expected, semantic_checker


def verify_attestation(source=SOURCE, target=TARGET, controller=CONTROLLER,
                       *, expected=None, semantic_checker=None):
    source, target, controller, expected, checker = inputs(
        source, target, controller, expected, semantic_checker)
    folder = evidence_folder(controller)
    require(folder.is_dir() and not folder.is_symlink(),
            'blocked controller attestation missing')
    ledger_raw = read_file(folder / 'hourly-ledger.json')
    expected = with_ledger_pin(expected, ledger_raw)
    actual = audit_evidence(source, target, controller, expected, ledger_raw)
    proof_raw = read_file(folder / 'proof.json')
    pinned_proof_sha = expected.get('proofSha256')
    require(pinned_proof_sha is None or digest(proof_raw) == pinned_proof_sha,
            'blocked controller proof SHA differs')
    proof = json.loads(proof_raw)
    require(proof == actual, 'blocked controller attestation proof differs')
    require(checker(source, target, expected['mirrorSnapshotSha256']) is True,
            'blocked controller semantic check failed')
    return {'verified': True, **actual}


def seal_attestation(source=SOURCE, target=TARGET, controller=CONTROLLER,
                     *, expected=None, semantic_checker=None):
    source, target, controller, expected, checker = inputs(
        source, target, controller, expected, semantic_checker)
    folder = evidence_folder(controller)
    require(not folder.exists(), 'blocked controller attestation already exists')
    if source == SOURCE:
        production_quiet_runtime()
    ledger_raw = read_file(source / 'hourly-request-budget.json')
    expected = with_ledger_pin(expected, ledger_raw)
    actual = audit_evidence(source, target, controller, expected, ledger_raw)
    latest = SYNC['load_latest'](target / 'area-page-observations')
    require(latest is not None
            and latest.get('snapshotSha256') == expected['mirrorSnapshotSha256'],
            'attested mirror is not current before sealing')
    require(checker(source, target, expected['mirrorSnapshotSha256']) is True,
            'blocked controller semantic check failed')
    require(read_file(source / 'hourly-request-budget.json') == ledger_raw,
            'attested hourly ledger changed during audit')
    if source == SOURCE:
        production_quiet_runtime()
    proof_raw = (json.dumps(actual, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':')) + '\n').encode('utf-8')
    pinned_proof_sha = expected.get('proofSha256')
    require(pinned_proof_sha is None or digest(proof_raw) == pinned_proof_sha,
            'blocked controller proof SHA differs before write')
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / 'hourly-ledger.json').open('xb') as stream:
        stream.write(ledger_raw)
        stream.flush()
        os.fsync(stream.fileno())
    with (folder / 'proof.json').open('xb') as stream:
        stream.write(proof_raw)
        stream.flush()
        os.fsync(stream.fileno())
    return verify_attestation(source, target, controller,
                              expected=None if source == SOURCE else expected,
                              semantic_checker=None if source == SOURCE else checker)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--seal', action='store_true')
    action.add_argument('--verify', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.verify:
            result = verify_attestation()
        elif args.seal:
            result = seal_attestation()
        else:
            production_quiet_runtime()
            ledger_raw = read_file(SOURCE / 'hourly-request-budget.json')
            expected = with_ledger_pin(EXPECTED, ledger_raw)
            report = audit_evidence(SOURCE, TARGET, CONTROLLER, expected,
                                    ledger_raw)
            latest = SYNC['load_latest'](TARGET / 'area-page-observations')
            require(latest is not None
                    and latest.get('snapshotSha256') == EXPECTED['mirrorSnapshotSha256'],
                    'attested mirror is not current')
            production_semantic_check(SOURCE, TARGET,
                                      EXPECTED['mirrorSnapshotSha256'])
            result = {'readyToSeal': True, **report}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return 0
    except Exception as error:
        print(json.dumps({'verified': False, 'errorType': type(error).__name__,
                          **FLAGS}, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
