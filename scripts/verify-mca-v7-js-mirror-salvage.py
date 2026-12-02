"""Independently verify the zero-HTTP V7 salvage; never write source evidence."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
V6 = PROJECT / 'data/private/mca-v6-short-id-recovery-20261120'
MIRROR = PROJECT / 'data/private/mca-v6-short-id-recovery-mirror-20261120'
OUTPUT = PROJECT / 'data/private/mca-v7-v6-js-mirror-salvage-20261120'
OLD_MIRROR = PROJECT.parent / 'newdata/mca-private-raw-20261119'
API_BASE = 'https://yanglao.mca.gov.cn/ylxxptapi/ylfwpt/ylfw/'
ID = '7451'
RUN_ID = 'inc-v6-20261120-0001'
STATUS_REL = 'batch-runs/v6-short-id-controller.status.json'
STOP_REL = 'batch-runs/v6-short-id-controller.stop'
CHILD_REL = f'batch-runs/{RUN_ID}.status.json'
BEFORE_REL, AFTER_REL = 'batch-runs/ledger-before.json', 'batch-runs/ledger-after.json'
ENDPOINTS = ('orgBaseDetail', 'yangLaoOrgDetail')
FALSE_FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')
SOURCE_SNAPSHOT = 'f7965fb1db7e72c614eeb7df6929f38795b349f05de14bfd4e62702c77705fed'
DETAIL_SNAPSHOT = '352eebe68fbe72353bfb8b1d040a0dc24b00ef33963e91252d013bec2389b2c0'
RUNNING_STATUS_SHA = 'a0bcd0b075c58ea9c5a85ae0348295b4b966fd3461630b89054e2391a07cff3f'
PINS = {
    'attestation.json': '3380f9c7ac264cbb2189fa8e837eeb3b179634206e76ae132ae0fe1aceeb6096',
    STATUS_REL: 'ef3fd3703af40f37f7cd7da1fa8918dfee5bc2539e6c99ed823fc954b101bfd4',
    STOP_REL: '3ae5460ac7ac321374bccb565696056066c8276df4dae72b3da14fb319dea089',
    CHILD_REL: '3a41d1fea964754b0b44687fd193c8c2abf7f9eda828aad1fa2467eecdb48ea6',
    BEFORE_REL: '2cc71b5792b85fd18a61f3eea6be1da37c6293b0eb689390c33d3f682f4f3c90',
    AFTER_REL: '7db515afede540ca3b8f3e8c2fe960307cee70c46a1959a1ce36fd132eeb661d',
    'details/7451.json': 'f022fb896efd1570b45a6db65f711687b858325bd0d00ab41ba53a85028f9ef9',
    'detail-checkpoints/7451/orgBaseDetail.json': '5b5a30fff800dbb0202698669d017a809269fb48a149916b7cbe168e09370ede',
    'detail-checkpoints/7451/yangLaoOrgDetail.json': '7d5d9418c9f3a8bd1d4b4ad552007ebf6279476fdf3b57b67654b08ea3e483d6',
}
OLD_BLOCKED = {
    'batch-runs/interleave-v4-continuation.status.json': 'dd723afa764acb5a36ad8c2c4b2d3bc9b663e20912cfb037a3ab83d0c36d9821',
    'batch-runs/interleave-v5-continuation.status.json': 'a8e89b5e727baf6b540ba7cfe025e8b0da3a748e5e48d2d2594471c891bfb354',
    'batch-runs/interleave-v5-continuation.stop': '073af3fa08650072e75235ce6aa7a08cbe67470a32dba241d2d50f1041d3f021',
    'batch-runs/interleave-v4-continuation.stop': '27fd5dda3417c1f1ca734f48ea40b8858d900f82053e1dbf9024d4ce58399a35',
}
OLD_BLOCKED_KEYS = {
    'batch-runs/interleave-v4-continuation.status.json': 'v4Status',
    'batch-runs/interleave-v4-continuation.stop': 'v4Stop',
    'batch-runs/interleave-v5-continuation.status.json': 'v5Status',
    'batch-runs/interleave-v5-continuation.stop': 'v5Stop',
}
OLD_LATEST_SHA = 'b832982173da96e6aca7b89d96551fee644ce234994352773a573611dd5f2aa7'


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise RuntimeError(reason)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def moment(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, 'timestamp timezone absent')
    return result.astimezone(timezone.utc)


def checked_bytes(path: Path) -> bytes:
    require(not path.is_symlink() and not any(p.is_symlink() for p in path.parents),
            'evidence path contains symlink')
    return path.read_bytes()


def read(path: Path, *, canonical_bytes=False) -> tuple[bytes, dict]:
    raw = checked_bytes(path)
    value = json.loads(raw)
    require(isinstance(value, dict), 'JSON object required')
    if canonical_bytes:
        require(raw == canonical(value), 'canonical JSON bytes differ')
    return raw, value


def relative_path(name: str) -> Path:
    require(type(name) is str and name and '\\' not in name and ':' not in name,
            'relative path invalid')
    path = Path(name)
    require(not path.is_absolute() and not path.drive and not path.anchor
            and '..' not in path.parts and path.as_posix() == name,
            'relative path invalid')
    return path


def audit_slots(before_raw: bytes, after_raw: bytes, child: dict) -> int:
    """Reconstruct three slots while proving any discarded prefix was expired."""
    def slots(raw):
        value = json.loads(raw)
        require(isinstance(value, dict) and value.get('schemaVersion') == 1
                and value.get('limit') == 60 and value.get('windowSeconds') == 3600
                and isinstance(value.get('requestStartedAtUtc'), list),
                'ledger contract invalid')
        values = [moment(x) for x in value['requestStartedAtUtc']]
        require(len(values) <= 60 and values == sorted(set(values)), 'ledger slots invalid')
        return values
    before, after = slots(before_raw), slots(after_raw)
    require(child.get('requestsThisRun') == 3 and len(after) >= 3,
            'ledger must have exactly three new slots')
    retained, added = after[:-3], after[-3:]
    require(len(retained) <= len(before)
            and retained == before[len(before) - len(retained):]
            and (not before or added[0] > before[-1]), 'ledger suffix invalid')
    discarded = before[:len(before) - len(retained)]
    require(all((added[0] - x).total_seconds() >= 3600 for x in discarded),
            'discarded ledger prefix was not expired')
    require(all((b - a).total_seconds() >= 60 for a, b in zip(after, after[1:])),
            'ledger request spacing invalid')
    start, end = moment(child.get('startedAtUtc')), moment(child.get('endedAtUtc'))
    require(start <= end and all(start <= x <= end for x in added),
            'ledger new slots outside child window')
    return 3


def audit_http_body(wrapper: dict) -> dict:
    require(isinstance(wrapper, dict) and wrapper.get('httpStatus') == 200,
            'HTTP original status invalid')
    response = wrapper.get('response')
    require(isinstance(response, dict) and type(response.get('code')) is int
            and response['code'] == 0 and isinstance(response.get('data'), dict),
            'HTTP original business response invalid')
    raw = base64.b64decode(wrapper.get('rawBodyBase64'), validate=True)
    require(sha(raw) == wrapper.get('responseSha256') and json.loads(raw) == response,
            'HTTP original body or SHA differs')
    require(moment(wrapper.get('requestedAtUtc')) <= moment(wrapper.get('fetchedAtUtc')),
            'HTTP original timestamp order invalid')
    return response


def audit_endpoint(name: str, wrapper: dict) -> None:
    require(name in ENDPOINTS and wrapper.get('request') ==
            {'method': 'POST', 'url': API_BASE + name, 'params': {'axbe0001': ID}},
            'endpoint request ID or URL differs')
    response = audit_http_body(wrapper)
    data = response['data']
    # The official supplementary response omits the ID. Its request/checkpoint
    # is bound to the base response; a present but invalid ID remains an error.
    if name == 'orgBaseDetail' or 'axbe0001' in data:
        require(type(data.get('axbe0001')) is str and data['axbe0001'] == ID,
                'endpoint response ID differs')


def audit_mirror(source: Path, mirror: Path, digest: str, *,
                 moved: dict[str, str] | None = None,
                 added: dict[str, str] | None = None) -> dict[str, str]:
    """Inspect all objects using the original suffix, not a JSON-only required loop."""
    moved, added = moved or {}, added or {}
    require(type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest),
            'snapshot SHA invalid')
    raw, snapshot = read(mirror / 'snapshots' / f'{digest}.json')
    _pointer_raw, pointer = read(mirror / 'latest.json')
    require(sha(raw) == digest and snapshot.get('schemaVersion') == 1
            and snapshot.get('sourceRoot') == str(source)
            and snapshot.get('sourceInventoryStable') is True
            and all(snapshot.get(k) is False for k in FALSE_FLAGS)
            and pointer == {'schemaVersion': 1, 'snapshotSha256': digest}
            and isinstance(snapshot.get('files'), list)
            and snapshot.get('fileCount') == len(snapshot['files']),
            'snapshot metadata or pointer invalid')
    indexed = {}
    for row in snapshot['files']:
        require(isinstance(row, dict), 'snapshot row invalid')
        name, expected = row.get('sourceRelativePath'), row.get('sha256')
        relative = relative_path(name)
        require(name not in indexed, 'snapshot duplicate source path')
        require(relative.suffix.lower() in ('.json', '.js')
                and type(expected) is str and re.fullmatch('[0-9a-f]{64}', expected)
                and type(row.get('bytes')) is int and row['bytes'] >= 0,
                'snapshot source or digest invalid')
        object_name = row.get('objectRelativePath')
        object_relative = relative_path(object_name)
        require(object_name == f'objects/{expected[:2]}/{expected}{relative.suffix.lower()}',
                'snapshot object suffix or path invalid')
        object_raw = checked_bytes(mirror / object_relative)
        require(sha(object_raw) == expected and len(object_raw) == row['bytes'],
                'snapshot object bytes differ')
        live = checked_bytes(source / relative)
        require(sha(live) == moved.get(name, expected), 'snapshot source bytes differ')
        indexed[name] = expected
    require(set(moved) <= set(indexed), 'snapshot moved source absent')
    all_paths = list(source.rglob('*'))
    require(not any(x.is_symlink() for x in all_paths), 'snapshot source symlink invalid')
    current = {x.relative_to(source).as_posix() for x in all_paths
               if x.is_file() and x.suffix.lower() in ('.json', '.js')}
    indexed_added = {name for name in added if Path(name).suffix.lower() in ('.json', '.js')}
    require(current == set(indexed) | indexed_added, 'snapshot source inventory differs')
    for name, expected in added.items():
        require(name not in indexed and sha(checked_bytes(source / relative_path(name))) == expected,
                'snapshot added evidence differs')
    return indexed


def evidence() -> dict:
    """No HTTP, controller import, source write, or mutable-ledger equality check."""
    values = {}
    for name, expected in PINS.items():
        raw, value = read(V6 / name)
        require(sha(raw) == expected, f'frozen V6 original changed: {name}')
        values[name] = value
    status, stop, child = values[STATUS_REL], values[STOP_REL], values[CHILD_REL]
    require(status.get('phase') == stop.get('phase') == 'blocked'
            and status.get('error') == stop.get('error') ==
            'RuntimeError: private mirror object does not match source bytes'
            and status.get('runId') == stop.get('runId') == RUN_ID
            and status.get('institutionId') == stop.get('institutionId') == ID
            and all(status.get(k) is False and stop.get(k) is False for k in FALSE_FLAGS),
            'V6 blocked boundary differs')
    require(child.get('phase') == 'finished' and child.get('runId') == RUN_ID
            and child.get('institutionId') == ID and child.get('rateLimited') is False
            and child.get('newlySavedDetails') == child.get('completedDetailCount') == 1
            and child.get('error') is None
            and all(child.get(k) is False for k in FALSE_FLAGS), 'V6 child detail incomplete')
    before_raw, after_raw = checked_bytes(V6 / BEFORE_REL), checked_bytes(V6 / AFTER_REL)
    count = audit_slots(before_raw, after_raw, child)
    require(status.get('ledgerBeforeSha256') == stop.get('ledgerBeforeSha256') == sha(before_raw)
            and status.get('ledgerAfterSha256') == stop.get('ledgerAfterSha256') == sha(after_raw)
            and status.get('requestsThisRun') == stop.get('requestsThisRun') == count,
            'V6 blocked ledger binding differs')
    detail = values['details/7451.json']
    require(detail.get('institutionId') == ID and detail.get('schemaVersion') == 1
            and set(detail.get('endpoints', {})) == set(ENDPOINTS), 'detail endpoints incomplete')
    for name in ENDPOINTS:
        wrapper = values[f'detail-checkpoints/7451/{name}.json']
        audit_endpoint(name, wrapper)
        require(wrapper == detail['endpoints'][name], 'detail checkpoint differs')
        require(moment(child.get('startedAtUtc')) <= moment(wrapper.get('requestedAtUtc'))
                <= moment(wrapper.get('fetchedAtUtc')) <= moment(child.get('endedAtUtc')),
                'detail endpoint outside child time window')
    _raw, manifest = read(V6 / 'detail-manifest.json')
    require(manifest.get('schemaVersion') == 1
            and manifest.get('kind') == 'mca-v6-short-id-detail-cache'
            and manifest.get('completedIds') == [ID] and manifest.get('completedDetailCount') == 1
            and manifest.get('sourceInventorySha256') == child.get('sourceInventorySha256')
            and all(manifest.get(k) is False for k in FALSE_FLAGS), 'detail manifest differs')
    source_raw, source = read(V6 / 'sources/7451.json')
    page_path = ROOT / 'national-area-first-pages-20261119/area-370200000000/pages/00001.json'
    page_raw, page = read(page_path)
    response = audit_http_body(page)
    require(source.get('institutionId') == ID and source.get('areaCode') == '370200000000'
            and source.get('pageNumber') == 1 and Path(source.get('pagePath')) == page_path
            and source.get('storedFileSha256') == sha(page_raw)
            and source.get('sourceResponseSha256') == page.get('responseSha256')
            and source.get('fetchedAtUtc') == page.get('fetchedAtUtc')
            and any(row.get('axbe0001') == ID for row in response['data'].get('records', [])),
            'detail official source binding differs')
    source_index = audit_mirror(ROOT, MIRROR / 'source', SOURCE_SNAPSHOT,
                                moved={'hourly-request-budget.json':
                                       sha(checked_bytes(ROOT / 'hourly-request-budget.json'))})
    require(source_index.get('hourly-request-budget.json') == sha(after_raw),
            'source mirror historical ledger differs')
    detail_index = audit_mirror(V6, MIRROR / 'details', DETAIL_SNAPSHOT,
                                moved={STATUS_REL: PINS[STATUS_REL]},
                                added={STOP_REL: PINS[STOP_REL]})
    require(len(source_index) == 1275 and len(detail_index) == 11
            and detail_index.get(STATUS_REL) == RUNNING_STATUS_SHA,
            'mirror frozen object count or running status differs')
    previous_inventory = dict(source_index)
    previous_inventory['hourly-request-budget.json'] = sha(before_raw)
    require(sha(canonical(previous_inventory)) ==
            values['attestation.json'].get('sourceInventorySha256'),
            'V6 attestation source inventory differs')
    for name, expected in PINS.items():
        if name != STOP_REL:
            require(detail_index.get(name) ==
                    (RUNNING_STATUS_SHA if name == STATUS_REL else expected),
                    'detail mirror frozen evidence binding differs')
    running_raw, running = read(MIRROR / 'details/objects' / RUNNING_STATUS_SHA[:2] /
                                f'{RUNNING_STATUS_SHA}.json')
    require(running.get('phase') == 'running_detail' and running.get('runId') == RUN_ID
            and running.get('institutionId') == ID
            and running.get('startedAtUtc') == status.get('startedAtUtc'),
            'mirror running to blocked transition invalid')
    for name, expected in OLD_BLOCKED.items():
        require(sha(checked_bytes(ROOT / name)) == expected, 'old blocked original changed')
    require(sha(checked_bytes(OLD_MIRROR / 'latest.json')) == OLD_LATEST_SHA
            and values['attestation.json'].get('incidentFileSha256', {}).get('mirrorLatest') ==
                OLD_LATEST_SHA, 'old V5 mirror latest changed')
    return {
        'v6AttestationSha256': PINS['attestation.json'],
        'v6BlockedStatusSha256': PINS[STATUS_REL], 'v6StopSha256': PINS[STOP_REL],
        'childStatusSha256': PINS[CHILD_REL], 'ledgerBeforeSha256': sha(before_raw),
        'ledgerAfterSha256': sha(after_raw), 'sourceMirrorSnapshotSha256': SOURCE_SNAPSHOT,
        'detailMirrorSnapshotSha256': DETAIL_SNAPSHOT,
        'sourceMirrorInventorySha256': sha(canonical(source_index)),
        'detailMirrorInventorySha256': sha(canonical(detail_index)),
        'runningStatusMirrorSha256': sha(running_raw), 'rawDetailSha256': PINS['details/7451.json'],
        'endpointSha256': {name: PINS[f'detail-checkpoints/7451/{name}.json'] for name in ENDPOINTS},
        'sourceBindingSha256': sha(source_raw),
        'oldBlockedSha256': {OLD_BLOCKED_KEYS[name]: value
                            for name, value in OLD_BLOCKED.items()},
        'oldMirrorLatestSha256': OLD_LATEST_SHA,
        'institutionId': ID, 'requestSlots': count, 'httpRequestsThisV7': 0,
        'sourceMirrorObjectCount': len(source_index), 'detailMirrorObjectCount': len(detail_index),
        'privateDetailComplete': True,
        'nationalComplete': False, 'snapshotVerified': False, 'publishable': False,
    }


def audit_commit(attestation_raw: bytes, attestation: dict, receipt: dict,
                 expected: dict) -> None:
    """A receipt commits a byte-bound attestation only after all bindings agree."""
    require(attestation.get('privateDetailComplete') is True
            and receipt.get('privateDetailComplete') is True
            and all(attestation.get(key) is False and receipt.get(key) is False
                    for key in FALSE_FLAGS), 'V7 proof boolean claims invalid')
    require(attestation.get('schemaVersion') == receipt.get('schemaVersion') == 1
            and attestation.get('kind') == 'mca-v7-v6-js-mirror-salvage-attestation'
            and receipt.get('kind') == 'mca-v7-v6-js-mirror-salvage-receipt',
            'V7 proof kind or schema invalid')
    for key, value in expected.items():
        require(attestation.get(key) == value, f'V7 attestation binding differs: {key}')
    require(receipt.get('attestationSha256') == sha(attestation_raw)
            and receipt.get('privateDetailComplete') is True, 'V7 receipt commit binding differs')
    for key in ('sourceMirrorSnapshotSha256', 'detailMirrorSnapshotSha256',
                'sourceMirrorObjectCount', 'detailMirrorObjectCount', 'requestSlots',
                'httpRequestsThisV7', *FALSE_FLAGS):
        require(receipt.get(key) == expected[key], f'V7 receipt binding differs: {key}')
    require(moment(attestation.get('attestedAtUtc')) <= moment(receipt.get('recordedAtUtc')),
            'V7 receipt timestamp order differs')


def verify(*, output: Path = OUTPUT) -> dict:
    result = {'phase': 'blocked', 'privateDetailComplete': False,
              'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
    paths = [Path(output) / name for name in ('attestation.json', 'receipt.json')]
    if not any(p.exists() for p in paths):
        return {**result, 'phase': 'not_started'}
    if not all(p.exists() for p in paths):
        return {**result, 'error': 'partial V7 evidence; receipt is the commit marker'}
    require(Path(output).resolve() == OUTPUT.resolve(), 'V7 evidence roots cannot change')
    attestation_raw, attestation = read(paths[0], canonical_bytes=True)
    _receipt_raw, receipt = read(paths[1], canonical_bytes=True)
    expected = evidence()
    audit_commit(attestation_raw, attestation, receipt, expected)
    return {**result, 'phase': 'verified_private_detail', 'privateDetailComplete': True,
            'institutionId': ID, 'requestSlots': 3, 'httpRequestsThisV7': 0,
            'sourceMirrorObjectCount': 1275, 'detailMirrorObjectCount': 11,
            'attestationSha256': sha(attestation_raw)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', required=True)
    parser.parse_args(argv)
    try:
        result = verify()
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        result = {'phase': 'blocked', 'privateDetailComplete': False,
                  'error': f'{type(error).__name__}: {error}',
                  'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    return 0 if result['phase'] == 'verified_private_detail' else (
        1 if result['phase'] == 'not_started' else 2)


if __name__ == '__main__':
    raise SystemExit(main())
