"""Read-only verification of the V6 one-ID MCA detail recovery."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
OUTPUT = (PROJECT / 'data/private/mca-v6-short-id-recovery-20261120').resolve()
MIRROR = (PROJECT / 'data/private/mca-v6-short-id-recovery-mirror-20261120').resolve()
STATUS_REL = Path('batch-runs/v6-short-id-controller.status.json')
STOP_REL = Path('batch-runs/v6-short-id-controller.stop')
CHECKPOINT_REL = Path('batch-runs/v6-short-id-controller.checkpoint.json')
RECEIPT_REL = Path('batch-runs/v6-short-id-controller.receipt.json')
BEFORE_REL = Path('batch-runs/ledger-before.json')
AFTER_REL = Path('batch-runs/ledger-after.json')
INSTITUTION_ID = '7451'
RUN_ID = 'inc-v6-20261120-0001'
FALSE_FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def read(path: Path, *, canonical_bytes=False) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as error:
        raise RuntimeError(f'{path.name}: JSON invalid') from error
    require(isinstance(value, dict), f'{path.name}: JSON object required')
    if canonical_bytes:
        require(raw == canonical(value), f'{path.name}: canonical bytes differ')
    return raw, value


def classify(output: Path = OUTPUT) -> str:
    """A partial or stopped run can never be classified as verified."""
    output = Path(output)
    status = output / STATUS_REL
    if (output / STOP_REL).exists():
        return 'blocked'
    if not status.exists():
        return ('blocked' if any((output / name).exists()
                                 for name in (CHECKPOINT_REL, RECEIPT_REL,
                                              BEFORE_REL, AFTER_REL,
                                              'detail-manifest.json'))
                else 'not_started')
    try:
        _raw, value = read(status)
    except (OSError, RuntimeError):
        return 'blocked'
    phase = value.get('phase')
    if phase == 'running_detail':
        return 'in_progress'
    return 'candidate_finished' if phase == 'finished' else 'blocked'


def moment(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise RuntimeError('ledger or status timestamp invalid') from error
    require(result.tzinfo is not None, 'ledger or status timezone missing')
    return result.astimezone(timezone.utc)


def ledger_slots(raw: bytes) -> list[datetime]:
    try:
        value = json.loads(raw)
        starts = value['requestStartedAtUtc']
    except (TypeError, ValueError, KeyError) as error:
        raise RuntimeError('ledger JSON invalid') from error
    require(isinstance(value, dict) and value.get('schemaVersion') == 1
            and value.get('limit') == 60 and value.get('windowSeconds') == 3600
            and isinstance(starts, list), 'ledger contract invalid')
    slots = [moment(item) for item in starts]
    require(len(slots) <= 60 and slots == sorted(set(slots)),
            'ledger slots invalid')
    return slots


def ledger_delta(before_raw: bytes, after_raw: bytes, child: dict) -> int:
    """Only chronological expiry and one bounded detail suffix are allowed."""
    before, after = ledger_slots(before_raw), ledger_slots(after_raw)
    count = child.get('requestsThisRun')
    require(type(count) is int and 1 <= count <= 6 and len(after) >= count,
            'ledger request count invalid')
    retained, new = after[:-count], after[-count:]
    require(retained == before[len(before) - len(retained):]
            and len(retained) <= len(before)
            and (not before or new[0] > before[-1])
            and all((right - left).total_seconds() >= 60
                    for left, right in zip(after, after[1:])),
            'ledger drift outside detail request suffix')
    started, ended = moment(child.get('startedAtUtc')), moment(child.get('endedAtUtc'))
    require(started <= ended and all(started <= item <= ended for item in new),
            'ledger request slots outside detail batch')
    return count


def check_endpoint(name: str, identifier: str, wrapper: dict,
                   api_base: str) -> None:
    """Confirm one HTTP original, its request ID and its decoded response."""
    require(isinstance(wrapper, dict), 'detail raw endpoint missing')
    request, response = wrapper.get('request'), wrapper.get('response')
    require(isinstance(request, dict)
            and request.get('url') == api_base + name
            and request.get('method') == 'POST'
            and request.get('params') == {'axbe0001': identifier},
            'detail request ID or endpoint differs')
    require(wrapper.get('httpStatus') == 200 and isinstance(response, dict)
            and type(response.get('code')) is int and response['code'] == 0
            and isinstance(response.get('data'), dict)
            and (response['data'].get('axbe0001') is None
                 or response['data']['axbe0001'] == identifier),
            'detail response ID or success status differs')
    requested = moment(wrapper.get('requestedAtUtc'))
    fetched = moment(wrapper.get('fetchedAtUtc'))
    require(requested <= fetched, 'detail timestamp order invalid')
    try:
        raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
        decoded = json.loads(raw)
    except (KeyError, TypeError, ValueError, UnicodeError) as error:
        raise RuntimeError('detail raw HTTP body invalid') from error
    require(sha(raw) == wrapper.get('responseSha256')
            and decoded == response, 'detail raw body SHA or decoded JSON differs')


def _safe_relative(name: str) -> Path:
    require(type(name) is str and name and chr(92) not in name, 'mirror relative path invalid')
    path = Path(name)
    require(not path.is_absolute() and not path.drive and not path.anchor
            and '..' not in path.parts
            and path.as_posix() == name and path.suffix.lower() in ('.json', '.js'),
            'mirror relative path invalid')
    return path


def snapshot_inventory(source: Path, mirror: Path, digest: str,
                       required: dict[str, str], *, moved=(), added=()) -> dict[str, str]:
    """Verify every content-addressed object; known post-sync writes are explicit."""
    source, mirror = Path(source).resolve(), Path(mirror).resolve()
    require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest),
            'mirror snapshot SHA invalid')
    snapshot_path = mirror / 'snapshots' / f'{digest}.json'
    require(not snapshot_path.is_symlink(), 'mirror snapshot symlink invalid')
    raw = snapshot_path.read_bytes()
    require(sha(raw) == digest, 'mirror snapshot SHA differs')
    try:
        snapshot = json.loads(raw)
        pointer_path = mirror / 'latest.json'
        require(not pointer_path.is_symlink(), 'mirror pointer symlink invalid')
        pointer = json.loads(pointer_path.read_bytes())
    except (TypeError, ValueError) as error:
        raise RuntimeError('mirror snapshot or pointer JSON invalid') from error
    require(isinstance(snapshot, dict)
            and snapshot.get('schemaVersion') == 1
            and snapshot.get('sourceRoot') == str(source)
            and snapshot.get('sourceInventoryStable') is True
            and all(snapshot.get(flag) is False for flag in
                    ('nationalComplete', 'snapshotVerified', 'publishable'))
            and pointer == {'schemaVersion': 1, 'snapshotSha256': digest}
            and isinstance(snapshot.get('files'), list)
            and snapshot.get('fileCount') == len(snapshot['files']),
            'mirror snapshot metadata or pointer differs')
    indexed: dict[str, str] = {}
    for row in snapshot['files']:
        require(isinstance(row, dict), 'mirror snapshot row invalid')
        name = row.get('sourceRelativePath')
        relative = _safe_relative(name)
        object_name = row.get('objectRelativePath')
        object_relative = _safe_relative(object_name)
        expected = row.get('sha256')
        require(name not in indexed and type(expected) is str
                and re.fullmatch(r'[0-9a-f]{64}', expected)
                and object_name ==
                    f'objects/{expected[:2]}/{expected}{relative.suffix.lower()}'
                and type(row.get('bytes')) is int and row['bytes'] >= 0,
                'mirror duplicate, digest, size or object path invalid')
        object_path = mirror / object_relative
        require(not object_path.is_symlink(), 'mirror object symlink invalid')
        object_raw = object_path.read_bytes()
        require(sha(object_raw) == expected and len(object_raw) == row['bytes'],
                f'mirror object changed: {name}')
        if name not in moved:
            live_path = source / relative
            require(not live_path.is_symlink() and live_path.read_bytes() == object_raw,
                    f'mirror source changed: {name}')
        indexed[name] = expected
    all_paths = list(source.rglob('*'))
    require(all(not path.is_symlink() for path in all_paths),
            'mirror source contains a symlink')
    current = {path.relative_to(source).as_posix()
               for path in all_paths
               if path.is_file() and path.suffix.lower() in ('.json', '.js')}
    require(current == set(indexed) | set(added)
            and set(moved) <= set(indexed)
            and all(indexed.get(name) == expected
                    for name, expected in required.items()),
            'mirror source inventory or required bytes differ')
    return indexed


def _modules():
    attest = runpy.run_path(
        str(PROJECT / 'scripts/attest-mca-v5-cycle3-short-id-v6.py'),
        run_name='mca_v6_readonly_verify_attestation')
    queue = runpy.run_path(
        str(PROJECT / 'scripts/build-mca-partial-queue-v6.py'),
        run_name='mca_v6_readonly_verify_queue')
    sync = runpy.run_path(
        str(PROJECT / 'scripts/sync-mca-newdata.py'),
        run_name='mca_v6_readonly_verify_mirror')
    fetcher = runpy.run_path(
        str(PROJECT / 'scripts/fetch-mca-institutions.py'),
        run_name='mca_v6_readonly_verify_fetcher_constants')
    return attest, queue, sync, fetcher


def _historical(root: Path, output: Path, attest: dict, queue_module: dict,
                sync: dict, before_raw: bytes) -> tuple[dict, str, dict, dict]:
    proof_raw, proof = read(output / 'attestation.json', canonical_bytes=True)
    old_mirror = Path(attest['MIRROR']).resolve()
    prior = attest['frozen_boundary'](root, old_mirror)
    require(proof.get('schemaVersion') == 1
            and proof.get('kind') == 'mca-v6-cycle3-short-id-attestation'
            and proof.get('cycle2CheckpointSha256') ==
                prior['cycles'][-1]['checkpointSha256']
            and proof.get('cycle2MirrorSnapshotSha256') ==
                prior['cycles'][-1]['mirrorSnapshotSha256']
            and proof.get('v5RecoveryAttestationSha256') ==
                prior['proofSha256']
            and proof.get('v5ImplementationSha256') ==
                prior['implementationSha256']
            and proof.get('savedPageCount') == 216
            and proof.get('priorSavedPageCount') == 206
            and proof.get('completedDetailCount') == 60
            and proof.get('firstRequestSlots') == 11
            and proof.get('cumulativeRequestSlots') == 118
            and proof.get('resumeAuthorized') is False
            and proof.get('detailEndpointVerified') is False
            and proof.get('shortNumericIds') == list(attest['SHORT_IDS'])
            and proof.get('shortNumericIdLengthCounts') == {'4': 7, '5': 2}
            and all(proof.get(flag) is False for flag in FALSE_FLAGS),
            'V6 attestation or frozen V5 boundary differs')
    moment(proof.get('attestedAtUtc'))
    case = proof.get('incidentFileSha256')
    require(case == attest['CASE_SHA256']
            and case.get('currentLedger') == sha(before_raw)
            and case.get('mirrorLatest') ==
                sha((old_mirror / 'latest.json').read_bytes()),
            'V6 attestation prior ledger or old mirror changed')
    historical = {
        'blockedStatus': root / attest['V5']['STATUS_REL'],
        'stop': root / attest['V5']['STOP_REL'],
        'currentFirstManifest': root / attest['FIRST_REL'] / 'manifest.json',
        'currentDetailManifest': root / attest['DETAIL_REL'] / 'manifest.json',
    }
    for key, path in historical.items():
        require(case.get(key) == sha(path.read_bytes()),
                f'V5 incident original changed: {key}')
    pages = proof.get('addedPageSha256')
    expected_pages = {
        (attest['FIRST_REL'] / f'area-{code}' / 'pages/00001.json').as_posix():
            attest['PAGE_SHA256'][code] for code in attest['NEW_CODES']}
    require(pages == expected_pages,
            'V5 incident ten-page proof differs')
    for name, expected in pages.items():
        relative = _safe_relative(name)
        require(relative.parts[:1] == attest['FIRST_REL'].parts[:1]
                and sha((root / relative).read_bytes()) == expected,
                f'V5 incident page changed: {name}')
    scheduler = Path(attest['SCHEDULER'])
    for name, path in {
            'schedulerRun': scheduler / 'runs' / attest['SCHEDULER_RUN'],
            'ack1': scheduler / 'acks/cycle-0001.json',
            'ack2': scheduler / 'acks/cycle-0002.json',
            'failedFirstStatus': root / attest['FIRST_REL'] / 'batch-runs' /
                (attest['FIRST_RUN'] + '.status.json'),
            }.items():
        require(sha(path.read_bytes()) == case[name],
                f'V5 scheduler or first-page original changed: {name}')
    inventory = {path.as_posix(): sha((root / path).read_bytes())
                 for path in sync['inventory'](root)}
    inventory['hourly-request-budget.json'] = sha(before_raw)
    require(sha(canonical(dict(sorted(inventory.items())))) ==
            proof.get('sourceInventorySha256'),
            'V5 incident source inventory changed beyond the shared ledger')
    queue = queue_module['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / attest['FIRST_REL'])
    selected = [item for item in queue['items']
                if item['institutionId'] == INSTITUTION_ID]
    require(queue.get('completedAreaCount') == 216
            and queue.get('sourceFirstPageManifestSha256') ==
                case.get('currentFirstManifest')
            and len(selected) == 1
            and selected[0].get('listCoverageVerified') is False
            and any(source.get('areaCode') == '370200000000'
                    and source.get('pageNumber') == 1
                    for source in selected[0]['sourcePages'])
            and INSTITUTION_ID in proof.get('shortNumericIds', []),
            'V6 detail ID lacks the attested official list page')
    return proof, sha(proof_raw), queue, inventory


def _detail(output: Path, queue: dict, fetcher: dict,
            proof: dict) -> tuple[dict, bytes, dict[str, str]]:
    child_rel = f'batch-runs/{RUN_ID}.status.json'
    source_rel = f'sources/{INSTITUTION_ID}.json'
    detail_rel = f'details/{INSTITUTION_ID}.json'
    manifest_rel = 'detail-manifest.json'
    raw_files = [source_rel, detail_rel, manifest_rel, child_rel]
    raw_files.extend(f'detail-checkpoints/{INSTITUTION_ID}/{name}.json'
                     for name in fetcher['DETAIL_PATHS'])
    child_raw, child = read(output / child_rel)
    require(child.get('schemaVersion') == 1
            and child.get('kind') == 'mca-v6-short-id-detail-batch'
            and child.get('runId') == RUN_ID
            and child.get('institutionId') == INSTITUTION_ID
            and child.get('phase') == 'finished'
            and child.get('newlySavedDetails') == 1
            and child.get('completedDetailCount') == 1
            and child.get('sourceInventorySha256') ==
                queue['sourceInventorySha256']
            and child.get('error') is None
            and child.get('rateLimited') is False
            and all(child.get(flag) is False for flag in FALSE_FLAGS),
            'V6 child status does not describe one complete detail')
    source_raw, source = read(output / source_rel)
    item = next(item for item in queue['items']
                if item['institutionId'] == INSTITUTION_ID)
    require(source.get('schemaVersion') == 1
            and source.get('institutionId') == INSTITUTION_ID
            and source.get('sourceSeedSha256') == queue['sourceSeedSha256']
            and source.get('firstPageManifestSha256') ==
                queue['sourceFirstPageManifestSha256']
            and any(all(source.get(key) == observation.get(key)
                        for key in ('areaCode', 'pageNumber', 'pagePath',
                                    'storedFileSha256',
                                    'sourceResponseSha256', 'fetchedAtUtc'))
                    for observation in item['sourcePages']),
            'V6 source binding differs from official list page')
    moment(source.get('attestedAtUtc'))
    detail_raw, detail = read(output / detail_rel)
    endpoints = detail.get('endpoints')
    require(detail.get('schemaVersion') == 1
            and detail.get('institutionId') == INSTITUTION_ID
            and isinstance(endpoints, dict)
            and set(endpoints) == set(fetcher['DETAIL_PATHS']),
            'V6 complete detail pair invalid')
    moment(detail.get('fetchedAtUtc'))
    for name in fetcher['DETAIL_PATHS']:
        wrapper = endpoints[name]
        check_endpoint(name, INSTITUTION_ID, wrapper, fetcher['API_BASE'])
        _checkpoint_raw, saved = read(
            output / f'detail-checkpoints/{INSTITUTION_ID}/{name}.json')
        require(saved == wrapper, f'{name}: endpoint checkpoint differs')
    _manifest_raw, manifest = read(output / manifest_rel)
    require(manifest.get('schemaVersion') == 1
            and manifest.get('kind') == 'mca-v6-short-id-detail-cache'
            and manifest.get('sourceInventorySha256') ==
                queue['sourceInventorySha256']
            and manifest.get('completedDetailCount') == 1
            and manifest.get('completedIds') == [INSTITUTION_ID]
            and all(manifest.get(flag) is False for flag in FALSE_FLAGS),
            'V6 private detail manifest differs')
    for folder, expected in (('sources', {f'{INSTITUTION_ID}.json'}),
                             ('details', {f'{INSTITUTION_ID}.json'}),
                             ('detail-checkpoints', {INSTITUTION_ID})):
        require({path.name for path in (output / folder).iterdir()} == expected,
                f'V6 {folder} contains another institution')
    return child, child_raw, {name: sha((output / name).read_bytes())
                              for name in raw_files}


def verify(*, root: Path = ROOT, output: Path = OUTPUT,
           mirror: Path = MIRROR) -> dict:
    """Recompute the one-ID private evidence chain without any network call."""
    phase = classify(output)
    if phase == 'not_started':
        return {'phase': 'not_started', 'nationalComplete': False,
                'snapshotVerified': False, 'publishable': False}
    if phase == 'in_progress':
        return {'phase': 'in_progress', 'nationalComplete': False,
                'snapshotVerified': False, 'publishable': False}
    if phase == 'blocked':
        return _blocked(Path(output))
    root, output, mirror = (Path(path).resolve()
                            for path in (root, output, mirror))
    require(root == ROOT and output == OUTPUT and mirror == MIRROR,
            'V6 verifier cannot change the fixed private evidence roots')
    attest, queue_module, sync, fetcher = _modules()
    before_raw = (output / BEFORE_REL).read_bytes()
    after_raw = (output / AFTER_REL).read_bytes()
    proof, proof_sha, queue, before_inventory = _historical(
        root, output, attest, queue_module, sync, before_raw)
    status_raw, status = read(output / STATUS_REL, canonical_bytes=True)
    checkpoint_raw, checkpoint = read(output / CHECKPOINT_REL,
                                      canonical_bytes=True)
    receipt_raw, receipt = read(output / RECEIPT_REL, canonical_bytes=True)
    child, child_raw, raw_hashes = _detail(output, queue, fetcher, proof)
    count = ledger_delta(before_raw, after_raw, child)
    require(status.get('schemaVersion') == 1
            and status.get('kind') == 'mca-v6-short-id-controller'
            and status.get('runId') == RUN_ID
            and status.get('institutionId') == INSTITUTION_ID
            and status.get('phase') == 'finished'
            and status.get('attestationSha256') == proof_sha
            and status.get('ledgerBeforeSha256') == sha(before_raw)
            and status.get('firstRequestSlots') == 0
            and status.get('requestCap') == 6
            and status.get('requestsThisRun') == count
            and status.get('error') is None
            and status.get('checkpointSha256') == sha(checkpoint_raw)
            and all(status.get(flag) is False for flag in FALSE_FLAGS),
            'V6 finished controller status differs from evidence')
    require(moment(status.get('startedAtUtc')) <=
            moment(child.get('startedAtUtc')) <=
            moment(child.get('endedAtUtc')) <=
            moment(status.get('endedAtUtc')),
            'V6 controller and child windows differ')
    after_inventory = {path.as_posix(): sha((root / path).read_bytes())
                       for path in sync['inventory'](root)}
    after_inventory['hourly-request-budget.json'] = sha(after_raw)
    expected_mirrors = checkpoint.get('mirrorSnapshotSha256')
    require(checkpoint.get('schemaVersion') == 1
            and checkpoint.get('kind') ==
                'mca-v6-short-id-controller-checkpoint'
            and checkpoint.get('runId') == RUN_ID
            and checkpoint.get('institutionId') == INSTITUTION_ID
            and checkpoint.get('attestationSha256') == proof_sha
            and checkpoint.get('firstRequestSlots') == 0
            and checkpoint.get('detailRequestSlots') == count
            and checkpoint.get('requestSlots') == count
            and checkpoint.get('ledgerBeforeSha256') == sha(before_raw)
            and checkpoint.get('ledgerAfterSha256') == sha(after_raw)
            and checkpoint.get('ledgerBeforeSnapshotPath') == BEFORE_REL.as_posix()
            and checkpoint.get('ledgerAfterSnapshotPath') == AFTER_REL.as_posix()
            and checkpoint.get('childStatusSha256') == sha(child_raw)
            and checkpoint.get('rawFileSha256') == raw_hashes
            and checkpoint.get('sourceInventoryAfterSha256') ==
                sha(canonical(after_inventory))
            and checkpoint.get('oldMirrorLatestSha256') ==
                proof['incidentFileSha256']['mirrorLatest']
            and checkpoint.get('addedPageSha256') == proof['addedPageSha256']
            and isinstance(expected_mirrors, dict)
            and set(expected_mirrors) == {'source', 'details'}
            and status.get('mirrorSnapshotSha256') == expected_mirrors
            and all(checkpoint.get(flag) is False for flag in FALSE_FLAGS),
            'V6 checkpoint bindings differ from raw evidence')
    require(receipt.get('schemaVersion') == 1
            and receipt.get('kind') == 'mca-v6-short-id-controller-receipt'
            and receipt.get('runId') == RUN_ID
            and receipt.get('phase') == 'finished'
            and receipt.get('checkpointSha256') == sha(checkpoint_raw)
            and receipt.get('statusSha256') == sha(status_raw)
            and receipt.get('mirrorSnapshotSha256') == expected_mirrors
            and receipt.get('oldMirrorLatestSha256') ==
                proof['incidentFileSha256']['mirrorLatest']
            and receipt.get('firstRequestSlots') == 0
            and receipt.get('detailRequestSlots') == count
            and receipt.get('ledgerBeforeSha256') == sha(before_raw)
            and receipt.get('ledgerAfterSha256') == sha(after_raw)
            and all(receipt.get(flag) is False for flag in FALSE_FLAGS),
            'V6 receipt does not bind final status and original ledger bytes')
    required_source = dict(before_inventory)
    required_source['hourly-request-budget.json'] = sha(after_raw)
    source_index = snapshot_inventory(
        root, mirror / 'source', expected_mirrors['source'], required_source,
        moved={'hourly-request-budget.json'})
    require(source_index == required_source,
            'V6 source mirror differs from original plus new ledger')
    required_detail = {'attestation.json': proof_sha, **raw_hashes,
                       BEFORE_REL.as_posix(): sha(before_raw),
                       AFTER_REL.as_posix(): sha(after_raw)}
    detail_index = snapshot_inventory(
        output, mirror / 'details', expected_mirrors['details'],
        required_detail, moved={STATUS_REL.as_posix()},
        added={CHECKPOINT_REL.as_posix(), RECEIPT_REL.as_posix()})
    extra = (set(detail_index) - set(required_detail)
             - {STATUS_REL.as_posix()})
    require(set(required_detail) | {STATUS_REL.as_posix()} <= set(detail_index)
            and all(name.startswith(('clock-events/', 'errors/'))
                    for name in extra),
            'V6 detail mirror missing evidence or contains an unexpected object')
    mirror_status_sha = detail_index[STATUS_REL.as_posix()]
    mirror_status_raw = (mirror / 'details' / 'objects' /
                         mirror_status_sha[:2] /
                         f'{mirror_status_sha}.json').read_bytes()
    mirror_status = json.loads(mirror_status_raw)
    require(mirror_status.get('phase') == 'running_detail'
            and mirror_status.get('runId') == RUN_ID
            and mirror_status.get('institutionId') == INSTITUTION_ID
            and mirror_status.get('startedAtUtc') == status['startedAtUtc']
            and mirror_status.get('ledgerBeforeSha256') == sha(before_raw)
            and all(mirror_status.get(flag) is False for flag in FALSE_FLAGS),
            'V6 mirror controller state before final receipt differs')
    require(sha((Path(attest['MIRROR']) / 'latest.json').read_bytes()) ==
            proof['incidentFileSha256']['mirrorLatest'],
            'old V5 mirror latest moved')
    return {'phase': 'verified_finished', 'institutionId': INSTITUTION_ID,
            'completeDetails': 1, 'firstRequestSlots': 0,
            'detailRequestSlots': count,
            'checkpointSha256': sha(checkpoint_raw),
            'receiptSha256': sha(receipt_raw),
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}


def _blocked(output: Path) -> dict:
    """Expose failed state without inferring zero requests from absent files."""
    result = {'phase': 'blocked', 'requestSlots': None,
              'nationalComplete': False, 'snapshotVerified': False,
              'publishable': False}
    status_path = output / STATUS_REL
    if not status_path.exists():
        result['error'] = 'partial V6 evidence without controller status'
        return result
    try:
        _raw, status = read(status_path, canonical_bytes=True)
        result['error'] = status.get('error')
        if type(status.get('requestsThisRun')) is int:
            result['reportedRequestSlots'] = status['requestsThisRun']
        stop_path = output / STOP_REL
        require(stop_path.exists(), 'V6 blocked status lacks stop original')
        _stop_raw, stop = read(stop_path, canonical_bytes=True)
        keys = ('phase', 'runId', 'institutionId', 'error',
                'ledgerBeforeSha256', 'ledgerAfterSha256',
                'requestsThisRun', 'partialRawSha256',
                'ledgerAuditError', 'rawAuditError')
        require(status.get('phase') == stop.get('phase') == 'blocked'
                and all(status.get(key) == stop.get(key) for key in keys)
                and status.get('runId') == RUN_ID
                and status.get('institutionId') == INSTITUTION_ID,
                'V6 blocked status and stop differ')
        if status.get('rawAuditError') is not None:
            raise RuntimeError('V6 partial raw audit failed')
        partial = status.get('partialRawSha256', {})
        require(isinstance(partial, dict), 'V6 partial raw inventory invalid')
        for name, expected in partial.items():
            path = output / _safe_relative(name)
            require(not path.is_symlink() and sha(path.read_bytes()) == expected,
                    f'V6 partial raw original changed: {name}')
            if name.startswith(f'detail-checkpoints/{INSTITUTION_ID}/'):
                endpoint = Path(name).stem
                require(endpoint in ('orgBaseDetail', 'yangLaoOrgDetail'),
                        'V6 partial endpoint name invalid')
                _raw, wrapper = read(path)
                check_endpoint(endpoint, INSTITUTION_ID, wrapper,
                               _modules()[3]['API_BASE'])
        before_path, after_path = output / BEFORE_REL, output / AFTER_REL
        if not before_path.exists() or not after_path.exists():
            raise RuntimeError('V6 blocked run lacks both saved ledger originals')
        before_raw, after_raw = before_path.read_bytes(), after_path.read_bytes()
        require(status.get('ledgerBeforeSha256') == sha(before_raw)
                and status.get('ledgerAfterSha256') == sha(after_raw)
                and status.get('ledgerAuditError') is None,
                'V6 blocked ledger originals or audit differ')
        proof_path = output / 'attestation.json'
        if proof_path.exists():
            _proof_raw, proof = read(proof_path, canonical_bytes=True)
            require(proof.get('kind') == 'mca-v6-cycle3-short-id-attestation'
                    and proof.get('incidentFileSha256', {}).get('currentLedger') ==
                        sha(before_raw)
                    and proof.get('resumeAuthorized') is False
                    and all(proof.get(flag) is False for flag in FALSE_FLAGS),
                    'V6 blocked prior ledger differs from incident attestation')
        before, after = ledger_slots(before_raw), ledger_slots(after_raw)
        count = status.get('requestsThisRun')
        require(type(count) is int and 0 <= count <= 6
                and len(after) >= count, 'V6 blocked ledger count invalid')
        retained = after[:-count] if count else after
        added = after[-count:] if count else []
        require(retained == before[len(before) - len(retained):]
                and len(retained) <= len(before)
                and (not added or not before or added[0] > before[-1])
                and all((right - left).total_seconds() >= 60
                        for left, right in zip(after, after[1:]))
                and all(moment(status.get('startedAtUtc')) <= slot <=
                        moment(status.get('endedAtUtc')) for slot in added),
                'V6 blocked ledger delta differs from reported slots')
        result['requestSlots'] = count
        result['failureEvidenceVerified'] = True
    except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
        result['evidenceError'] = f'{type(error).__name__}: {error}'
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', required=True)
    parser.parse_args(argv)
    try:
        result = verify()
    except Exception as error:
        result = {'phase': 'blocked', 'error': f'{type(error).__name__}: {error}',
                  'requestSlots': None, 'nationalComplete': False,
                  'snapshotVerified': False, 'publishable': False}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    return 0 if result['phase'] == 'verified_finished' else (
        1 if result['phase'] in ('not_started', 'in_progress') else 2)


if __name__ == '__main__':
    raise SystemExit(main())
