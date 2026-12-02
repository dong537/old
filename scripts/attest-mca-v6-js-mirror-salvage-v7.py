"""Seal existing V6 private detail evidence offline after a JS mirror gate bug.

This module imports no collector or transport, sends no HTTP request and never
changes V4/V5/V6 files. --check reads only; --attest exclusively writes two V7
files. Only a complete receipt and an independent verifier establish salvage.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
V6 = PROJECT / 'data/private/mca-v6-short-id-recovery-20261120'
MIRROR = PROJECT / 'data/private/mca-v6-short-id-recovery-mirror-20261120'
OUTPUT = PROJECT / 'data/private/mca-v7-v6-js-mirror-salvage-20261120'
OLD_MIRROR = PROJECT.parent / 'newdata/mca-private-raw-20261119'
V5_PROOF = PROJECT / 'data/private/mca-v5-cycle8-recovery-20261120/attestation.json'
FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')
API_BASE = 'https://yanglao.mca.gov.cn/ylxxptapi/ylfwpt/ylfw/'
ENDPOINTS = ('orgBaseDetail', 'yangLaoOrgDetail')
FIRST_REL = Path('national-area-first-pages-20261119')
STATUS_REL = Path('batch-runs/v6-short-id-controller.status.json')
STOP_REL = Path('batch-runs/v6-short-id-controller.stop')
CHILD_REL = Path('batch-runs/inc-v6-20261120-0001.status.json')
PINS = {
    'v6Attestation': '3380f9c7ac264cbb2189fa8e837eeb3b179634206e76ae132ae0fe1aceeb6096',
    'v6BlockedStatus': 'ef3fd3703af40f37f7cd7da1fa8918dfee5bc2539e6c99ed823fc954b101bfd4',
    'v6Stop': '3ae5460ac7ac321374bccb565696056066c8276df4dae72b3da14fb319dea089',
    'childStatus': '3a41d1fea964754b0b44687fd193c8c2abf7f9eda828aad1fa2467eecdb48ea6',
    'ledgerBefore': '2cc71b5792b85fd18a61f3eea6be1da37c6293b0eb689390c33d3f682f4f3c90',
    'ledgerAfter': '7db515afede540ca3b8f3e8c2fe960307cee70c46a1959a1ce36fd132eeb661d',
    'detailManifest': '1f673f251801675e5a4123ffe84cfca8d3c6bceb4ef104b8788d679510efd94b',
    'sourceBinding': '57c4d8ba398be61cc7e5d3387792412c810d9b6f410401d06c10f5e01723380d',
    'rawDetail': 'f022fb896efd1570b45a6db65f711687b858325bd0d00ab41ba53a85028f9ef9',
    'orgBaseDetail': '5b5a30fff800dbb0202698669d017a809269fb48a149916b7cbe168e09370ede',
    'yangLaoOrgDetail': '7d5d9418c9f3a8bd1d4b4ad552007ebf6279476fdf3b57b67654b08ea3e483d6',
    'sourceMirrorSnapshot': 'f7965fb1db7e72c614eeb7df6929f38795b349f05de14bfd4e62702c77705fed',
    'detailMirrorSnapshot': '352eebe68fbe72353bfb8b1d040a0dc24b00ef33963e91252d013bec2389b2c0',
    'runningStatusMirror': 'a0bcd0b075c58ea9c5a85ae0348295b4b966fd3461630b89054e2391a07cff3f',
    'v4Status': 'dd723afa764acb5a36ad8c2c4b2d3bc9b663e20912cfb037a3ab83d0c36d9821',
    'v4Stop': '27fd5dda3417c1f1ca734f48ea40b8858d900f82053e1dbf9024d4ce58399a35',
    'v5Status': 'a8e89b5e727baf6b540ba7cfe025e8b0da3a748e5e48d2d2594471c891bfb354',
    'v5Stop': '073af3fa08650072e75235ce6aa7a08cbe67470a32dba241d2d50f1041d3f021',
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def reject_symlink(path: Path) -> None:
    require(not any(part.is_symlink() for part in (path, *path.parents)),
            'evidence symlink rejected')


def read(path: Path, expected: str | None = None) -> tuple[bytes, dict]:
    reject_symlink(path)
    raw = path.read_bytes()
    value = json.loads(raw)
    require(isinstance(value, dict), f'{path.name}: JSON object required')
    require(expected is None or sha(raw) == expected,
            f'{path.name}: frozen original SHA changed')
    return raw, value


def safe_relative(value: object) -> Path:
    require(type(value) is str and '\\' not in value,
            'mirror source path syntax invalid')
    relative = Path(value)
    require(not relative.is_absolute() and relative.parts
            and '..' not in relative.parts and ':' not in value
            and relative.as_posix() == value,
            'mirror source path escapes root')
    return relative


def file_inventory(root: Path) -> dict[str, str]:
    reject_symlink(root)
    require(root.is_dir() and not root.is_symlink(), 'evidence root unsafe')
    files = {}
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'evidence root contains symlink')
        if path.is_file() and path.suffix.lower() in ('.json', '.js'):
            files[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return dict(sorted(files.items()))


def verify_snapshot(source: Path, mirror: Path, snapshot_sha: str, *,
                    expected_count: int, changed: dict | None = None,
                    added: set[str] | None = None) -> dict:
    """Verify every immutable object with its actual source suffix."""
    reject_symlink(source)
    reject_symlink(mirror)
    source, mirror = source.resolve(), mirror.resolve()
    _raw, pointer = read(mirror / 'latest.json')
    require(pointer == {'schemaVersion': 1, 'snapshotSha256': snapshot_sha},
            'frozen mirror latest changed')
    raw, snapshot = read(mirror / 'snapshots' / f'{snapshot_sha}.json', snapshot_sha)
    require(snapshot.get('schemaVersion') == 1
            and snapshot.get('sourceRoot') == str(source)
            and snapshot.get('fileCount') == expected_count
            and snapshot.get('sourceInventoryStable') is True
            and all(snapshot.get(flag) is False for flag in FLAGS)
            and snapshot.get('rawBodyCounts', {}).get('rawBodiesInvalid') == 0
            and isinstance(snapshot.get('files'), list)
            and len(snapshot['files']) == expected_count,
            'frozen mirror snapshot envelope invalid')
    inventory, object_values = {}, {}
    for row in snapshot['files']:
        require(isinstance(row, dict), 'mirror row invalid')
        relative = safe_relative(row.get('sourceRelativePath'))
        name = relative.as_posix()
        digest = row.get('sha256')
        require(name not in inventory and relative.suffix.lower() in ('.json', '.js')
                and type(digest) is str
                and re.fullmatch('[0-9a-f]{64}', digest) is not None
                and type(row.get('bytes')) is int and row['bytes'] >= 0,
                'duplicate mirror source path or invalid digest')
        expected_object = f'objects/{digest[:2]}/{digest}{relative.suffix.lower()}'
        require(row.get('objectRelativePath') == expected_object,
                'mirror object path suffix differs from source')
        object_path = mirror / safe_relative(expected_object)
        reject_symlink(object_path)
        object_raw = object_path.read_bytes()
        require(sha(object_raw) == digest and len(object_raw) == row['bytes'],
                'mirror object SHA or length differs')
        source_path = source / relative
        reject_symlink(source_path)
        actual = sha(source_path.read_bytes())
        wanted_current = (changed or {}).get(name, digest)
        require(actual == wanted_current, 'mirror original changed unexpectedly')
        inventory[name] = digest
        object_values[name] = object_raw
    current = file_inventory(source)
    require(set(current) == set(inventory) | (added or set()),
            'mirror source inventory differs beyond allowed transition')
    return {'fileCount': expected_count,
            'inventory': dict(sorted(inventory.items())),
            'inventorySha256': sha(canonical(dict(sorted(inventory.items())))),
            'objects': object_values, 'snapshot': snapshot}


def moment(value: str) -> datetime:
    require(type(value) is str, 'event timestamp missing')
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, 'event timestamp timezone missing')
    return result.astimezone(timezone.utc)


def _slots(value: dict) -> list[datetime]:
    require(value.get('schemaVersion') == 1 and value.get('windowSeconds') == 3600
            and value.get('limit') == 60
            and isinstance(value.get('requestStartedAtUtc'), list),
            'shared ledger contract differs')
    result = [moment(item) for item in value['requestStartedAtUtc']]
    require(result == sorted(set(result)) and len(result) <= 60,
            'shared ledger slots not unique and chronological')
    return result


def audit_slots(before: dict, after: dict, child: dict) -> int:
    previous, current = _slots(before), _slots(after)
    require(child.get('requestsThisRun') == 3 and len(current) >= 3,
            'exactly three V6 request slots required')
    old, new = current[:-3], current[-3:]
    start, end = moment(child['startedAtUtc']), moment(child['endedAtUtc'])
    chronological = previous[-1:] + new
    require(old == previous[len(previous) - len(old):]
            and len(old) <= len(previous)
            and start <= end
            and all(start <= slot <= end for slot in new)
            and (not previous or new[0] > previous[-1])
            and all((later - earlier).total_seconds() >= 60
                    for earlier, later in zip(chronological, chronological[1:]))
            and all(slot <= new[0] - timedelta(hours=1)
                    for slot in previous[:len(previous) - len(old)]),
            'V6 shared ledger differs beyond pruning and three slots')
    return 3


def checked_endpoint(name: str, identifier: str, wrapper: dict) -> None:
    require(name in ENDPOINTS and type(identifier) is str
            and isinstance(wrapper, dict)
            and wrapper.get('httpStatus') == 200
            and wrapper.get('request', {}).get('method') == 'POST'
            and wrapper['request'].get('params') == {'axbe0001': identifier}
            and wrapper['request'].get('url') == API_BASE + name,
            f'{name}: detail request provenance differs')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    response = json.loads(raw)
    require(sha(raw) == wrapper.get('responseSha256')
            and response == wrapper.get('response')
            and type(response.get('code')) is int and response['code'] == 0
            and isinstance(response.get('data'), dict)
            and (('axbe0001' not in response['data']
                  and name == 'yangLaoOrgDetail')
                 or (type(response['data'].get('axbe0001')) is str
                     and response['data']['axbe0001'] == identifier)),
            f'{name}: raw detail response or opaque ID differs')
    require(moment(wrapper['requestedAtUtc']) <= moment(wrapper['fetchedAtUtc']),
            f'{name}: detail event order differs')


def audit() -> dict:
    """Read the exact frozen incident and return an inert V7 proof."""
    initial_root, initial_v6 = file_inventory(ROOT), file_inventory(V6)
    proof_raw, proof = read(V6 / 'attestation.json', PINS['v6Attestation'])
    status_raw, status = read(V6 / STATUS_REL, PINS['v6BlockedStatus'])
    stop_raw, stop = read(V6 / STOP_REL, PINS['v6Stop'])
    child_raw, child = read(V6 / CHILD_REL, PINS['childStatus'])
    require(proof_raw == canonical(proof) and status_raw == canonical(status)
            and stop_raw == canonical(stop)
            and status.get('phase') == stop.get('phase') == 'blocked'
            and status.get('error') == stop.get('error') ==
                'RuntimeError: private mirror object does not match source bytes'
            and status.get('firstRequestSlots') == 0
            and status.get('requestsThisRun') == stop.get('requestsThisRun') == 3
            and status.get('attestationSha256') == PINS['v6Attestation']
            and child.get('phase') == 'finished'
            and child.get('institutionId') == '7451'
            and child.get('newlySavedDetails') == child.get('completedDetailCount') == 1
            and child.get('requestsThisRun') == 3
            and child.get('error') is None and child.get('rateLimited') is False
            and all(item.get(flag) is False for item in (proof, status, stop, child)
                    for flag in FLAGS), 'frozen V6 failure/child contract differs')
    before_raw, before = read(V6 / 'batch-runs/ledger-before.json', PINS['ledgerBefore'])
    after_raw, after = read(V6 / 'batch-runs/ledger-after.json', PINS['ledgerAfter'])
    live_ledger_raw, live_ledger = read(ROOT / 'hourly-request-budget.json')
    _slots(live_ledger)
    audit_slots(before, after, child)
    old_paths = {
        'v4Status': ROOT / 'batch-runs/interleave-v4-continuation.status.json',
        'v4Stop': ROOT / 'batch-runs/interleave-v4-continuation.stop',
        'v5Status': ROOT / 'batch-runs/interleave-v5-continuation.status.json',
        'v5Stop': ROOT / 'batch-runs/interleave-v5-continuation.stop',
    }
    old_sha = {}
    for key, path in old_paths.items():
        raw, _value = read(path, PINS[key])
        old_sha[key] = sha(raw)
    old_latest_raw, _old_latest = read(
        OLD_MIRROR / 'latest.json', proof['incidentFileSha256']['mirrorLatest'])
    source = verify_snapshot(ROOT, MIRROR / 'source',
                             PINS['sourceMirrorSnapshot'], expected_count=1275,
                             changed={'hourly-request-budget.json': sha(live_ledger_raw)})
    details = verify_snapshot(
        V6, MIRROR / 'details', PINS['detailMirrorSnapshot'], expected_count=11,
        changed={STATUS_REL.as_posix(): PINS['v6BlockedStatus']})
    # The stop extension is deliberately outside the historical JSON inventory.
    mirrored_status_raw = details['objects'][STATUS_REL.as_posix()]
    mirrored_status = json.loads(mirrored_status_raw)
    require(sha(mirrored_status_raw) == PINS['runningStatusMirror']
            and mirrored_status.get('phase') == 'running_detail'
            and mirrored_status.get('runId') == status.get('runId')
            and mirrored_status.get('institutionId') == '7451'
            and mirrored_status.get('error') is None,
            'V6 running-to-blocked transition differs')
    prior_inventory = dict(source['inventory'])
    prior_inventory['hourly-request-budget.json'] = PINS['ledgerBefore']
    require(sha(canonical(prior_inventory)) == proof['sourceInventorySha256'],
            'V6 original inventory changed beyond its shared request ledger')
    require(len(proof.get('addedPageSha256', {})) == 10,
            'V6 attestation ten-page inventory absent')
    for name, digest in proof['addedPageSha256'].items():
        require(source['inventory'].get(name) == digest,
                'new V5 cycle3 page absent from verified V6 mirror')
    combined_raw, combined = read(V6 / 'details/7451.json', PINS['rawDetail'])
    require(combined.get('schemaVersion') == 1
            and combined.get('institutionId') == '7451'
            and isinstance(combined.get('endpoints'), dict)
            and set(combined['endpoints']) == set(ENDPOINTS),
            'V6 combined private detail incomplete')
    endpoint_sha = {}
    for name in ENDPOINTS:
        endpoint_raw, endpoint = read(
            V6 / f'detail-checkpoints/7451/{name}.json', PINS[name])
        checked_endpoint(name, '7451', endpoint)
        require(moment(child['startedAtUtc']) <= moment(endpoint['requestedAtUtc'])
                <= moment(endpoint['fetchedAtUtc']) <= moment(child['endedAtUtc']),
                f'{name}: detail event outside child run')
        require(endpoint == combined['endpoints'][name],
                'combined detail differs from raw endpoint')
        endpoint_sha[name] = sha(endpoint_raw)
    _manifest_raw, manifest = read(V6 / 'detail-manifest.json', PINS['detailManifest'])
    binding_raw, binding = read(V6 / 'sources/7451.json', PINS['sourceBinding'])
    page_name = (FIRST_REL / 'area-370200000000/pages/00001.json').as_posix()
    page_raw, page = read(ROOT / page_name, proof['addedPageSha256'][page_name])
    page_body = base64.b64decode(page['rawBodyBase64'], validate=True)
    require(json.loads(page_body) == page['response']
            and sha(page_body) == page['responseSha256']
            and any(row.get('axbe0001') == '7451'
                    for row in page['response']['data']['records'])
            and binding.get('institutionId') == '7451'
            and binding.get('pagePath') == str((ROOT / page_name).resolve())
            and binding.get('storedFileSha256') == sha(page_raw)
            and binding.get('sourceResponseSha256') == page['responseSha256']
            and binding.get('firstPageManifestSha256') ==
                proof['incidentFileSha256']['currentFirstManifest']
            and manifest.get('completedIds') == ['7451']
            and manifest.get('completedDetailCount') == 1
            and manifest.get('sourceInventorySha256') ==
                child.get('sourceInventorySha256')
            and all(manifest.get(flag) is False for flag in FLAGS),
            'V6 private detail source binding or manifest differs')
    require(not (V6 / 'batch-runs/v6-short-id-controller.checkpoint.json').exists()
            and not (V6 / 'batch-runs/v6-short-id-controller.receipt.json').exists(),
            'V6 failed round unexpectedly has a completed receipt')
    require(file_inventory(ROOT) == initial_root
            and file_inventory(V6) == initial_v6
            and (V6 / STOP_REL).read_bytes() == stop_raw,
            'frozen evidence moved during V7 offline audit')
    return {
        'schemaVersion': 1,
        'kind': 'mca-v7-v6-js-mirror-salvage-attestation',
        'v6AttestationSha256': sha(proof_raw),
        'v6BlockedStatusSha256': sha(status_raw), 'v6StopSha256': sha(stop_raw),
        'childStatusSha256': sha(child_raw),
        'ledgerBeforeSha256': sha(before_raw), 'ledgerAfterSha256': sha(after_raw),
        'observedLiveLedgerSha256': sha(live_ledger_raw),
        'sourceMirrorSnapshotSha256': PINS['sourceMirrorSnapshot'],
        'detailMirrorSnapshotSha256': PINS['detailMirrorSnapshot'],
        'sourceMirrorInventorySha256': source['inventorySha256'],
        'detailMirrorInventorySha256': details['inventorySha256'],
        'sourceMirrorObjectCount': 1275, 'detailMirrorObjectCount': 11,
        'runningStatusMirrorSha256': sha(mirrored_status_raw),
        'rawDetailSha256': sha(combined_raw), 'endpointSha256': endpoint_sha,
        'sourceBindingSha256': sha(binding_raw),
        'oldBlockedSha256': old_sha, 'oldMirrorLatestSha256': sha(old_latest_raw),
        'institutionId': '7451', 'requestSlots': 3, 'httpRequestsThisV7': 0,
        'privateDetailComplete': True, 'nationalComplete': False,
        'snapshotVerified': False, 'publishable': False,
    }


def write_exclusive(path: Path, value: dict) -> bytes:
    raw = canonical(value)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())
    require(path.read_bytes() == raw, 'V7 exclusive write read-back differs')
    return raw


def seal(proof: dict, destination: Path = OUTPUT, *, refresh=audit) -> dict:
    destination = Path(destination)
    reject_symlink(destination)
    require(not (destination / 'attestation.json').exists()
            and not (destination / 'receipt.json').exists(),
            'V7 proof already exists or partial seal present')
    require(refresh() == proof and proof.get('httpRequestsThisV7') == 0
            and proof.get('privateDetailComplete') is True
            and all(proof.get(flag) is False for flag in FLAGS),
            'V7 evidence moved before offline seal')
    destination.mkdir(parents=True, exist_ok=True)
    signed = {**proof, 'attestedAtUtc': datetime.now(timezone.utc).isoformat()}
    proof_raw = write_exclusive(destination / 'attestation.json', signed)
    require(refresh() == proof, 'V7 evidence moved before receipt; seal incomplete')
    receipt = {
        'schemaVersion': 1, 'kind': 'mca-v7-v6-js-mirror-salvage-receipt',
        'attestationSha256': sha(proof_raw),
        **{key: proof[key] for key in (
            'sourceMirrorSnapshotSha256', 'detailMirrorSnapshotSha256',
            'sourceMirrorObjectCount', 'detailMirrorObjectCount')},
        'requestSlots': 3, 'httpRequestsThisV7': 0,
        'privateDetailComplete': True, 'nationalComplete': False,
        'snapshotVerified': False, 'publishable': False,
        'recordedAtUtc': datetime.now(timezone.utc).isoformat(),
    }
    write_exclusive(destination / 'receipt.json', receipt)
    require(refresh() == proof, 'V7 evidence moved after seal; independent verify required')
    return receipt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--attest', action='store_true')
    args = parser.parse_args(argv)
    try:
        proof = audit()
        if args.attest:
            receipt = seal(proof)
        else:
            receipt = None
        summary = {key: proof[key] for key in (
            'institutionId', 'requestSlots', 'httpRequestsThisV7',
            'privateDetailComplete', 'sourceMirrorObjectCount',
            'detailMirrorObjectCount', 'publishable')}
        summary.update(phase='audited' if receipt is None else 'sealed',
                       independentVerifyRequired=True)
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked', 'httpRequestsThisV7': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
