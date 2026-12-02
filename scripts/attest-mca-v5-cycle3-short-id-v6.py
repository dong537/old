"""Offline attestation of the interrupted V5 cycle 3 with short official IDs.

--check reads only. --attest writes one independent private proof, exclusively.
Neither path contacts the MCA site, alters a collector, clears a stop, nor
authorizes another request. A future version must separately review recovery.
"""

from __future__ import annotations

import argparse
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
V5 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v5-continuation.py'),
                    run_name='mca_v6_cycle3_prior_readonly')
V4 = V5['V4']
ROOT, MIRROR = V5['ROOT'], V5['MIRROR']
SCHEDULER = (PROJECT / 'data/private/mca-v5-continuation-scheduler-20261120')
ATTEST_PATH = (PROJECT / 'data/private/'
               'mca-v6-short-id-recovery-20261120/attestation.json')
FIRST_REL, DETAIL_REL = V5['FIRST_REL'], V5['DETAIL_REL']
FIRST_RUN, DETAIL_RUN = 'firstpage-20261119-auto-0024', 'inc-20261119-0018'
TASK_NAME = 'Eldercare-MCA-Interleave-V5-Continuation-20261120'
SHORT_IDS = ('7451', '7417', '7555', '13651', '7177',
             '7269', '7121', '8905', '14294')
NEW_CODES = ('360700000000', '360800000000', '360900000000',
             '361000000000', '361100000000', '361200000000',
             '370100000000', '370200000000', '370300000000',
             '370400000000')
SAFE_ID = re.compile(r'[A-Za-z0-9_-]{1,64}$')
PAGE_SHA256 = {
    '360700000000': 'fca12534e564189f5659d3270f2a875b33a9dc9ed60daa144c4a72e324586b48',
    '360800000000': '6589842d0248baa9138088bcd850cc746ce8dcc4202346a3e8875da84fe1d41f',
    '360900000000': 'f9b45a4c9bfd237c58a5c5638ea4abd3cd1b1bd04d93a9327dc4330301535039',
    '361000000000': '9ff51e5fe8afdbca4cd8338632958b5809e0409c47d6a0e003ac6dfba275c035',
    '361100000000': '5c99e81457666a0506e5fcee7dd9b84f3bd23ddae6203da0617304bf5cab2ef3',
    '361200000000': '6ed30180a96da365dcf5b9f31ac5ffaa5adf6f2ad2535b03f278a6a96d0094da',
    '370100000000': 'f6c86097211f31d9c6094e7036630d1520c1a2d5438892ba49b8712fbff21b98',
    '370200000000': 'ea1375ce1d139ae94de127a49aec88e9cd1fb55636b6f7256f16daa72fa85462',
    '370300000000': 'aa5463c68485fbba4506fbec1811744f28aed65150104d834e5db75681fff8aa',
    '370400000000': 'a528b1b6a57f6eb04278a72fbce22b1005c801c3a853967e474b467ad4253bec',
}
CASE_SHA256 = {
    'cycle1Checkpoint': '463197085c32aa61a01185642cc6e574754d9823289440a708095a43779c888b',
    'cycle2Checkpoint': 'cdc55ccc92140b5df1b6e01c16320d893ed0784f498cda5a5ea078f9830008f8',
    'cycle1Receipt': '9ee6dc7ae193fdd7e7496b9bb3dbdb370c610fb3e2caecc276ce3fcccea09e42',
    'cycle2Receipt': '79c0a170569c15894773e3059635a6c5b6d616fbe3471beb57deb998b03b8c4f',
    'cycle1Waiting': 'cfd451a9312480faafdf8a041b2b64a174adcc25e8d68c0f7fcf327a74006101',
    'cycle2Waiting': 'f99bb254f917fd3269fcc213ba878d045b8c8c977e3702deeb369e86772bbbab',
    'cycle2FirstManifest': '6aab98accab921b14389d9344deaeef4c9bed884edc48f0bbfd7e9c02dc85ce1',
    'cycle2DetailManifest': '91c18a7cd04807e188ce44b76ee1ad1560ca88a2bd8b25f999c76587945da17a',
    'cycle2LedgerFinal': '3f3674cb42bf160d4500dfc3fbb423bc876e1cc693f1f6ba744843b003ffed98',
    'blockedStatus': 'a8e89b5e727baf6b540ba7cfe025e8b0da3a748e5e48d2d2594471c891bfb354',
    'stop': '073af3fa08650072e75235ce6aa7a08cbe67470a32dba241d2d50f1041d3f021',
    'failedFirstStatus': '2e3998b3e8c7130398c8602232f2d92d8e3207b07a4476bca30076a0629ee90a',
    'currentFirstManifest': '577655f0385ad6580fb20906dcfbe2984e91f77628093ec0886d974e40ac26d6',
    'currentDetailManifest': '91c18a7cd04807e188ce44b76ee1ad1560ca88a2bd8b25f999c76587945da17a',
    'currentLedger': '2cc71b5792b85fd18a61f3eea6be1da37c6293b0eb689390c33d3f682f4f3c90',
    'ack1': '4a968e65babc047f4f0b087f46657bb52d95528bc265f4357251d2954391dbe8',
    'ack2': 'e6377b3514becfea40de49b5634207f6f47b62fcc425902558e2dd3af25c4648',
    'schedulerRun': 'f7bd642305918dda508968e138d549d7732eed5778545a0966bd3def8bbb2fb5',
    'mirrorLatest': 'b832982173da96e6aca7b89d96551fee644ce234994352773a573611dd5f2aa7',
}
SCHEDULER_RUN = ('20261120T032605969350Z-'
                 'cd02b7f8dc4c4d659d2259b57a897ead.json')


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise RuntimeError(reason)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8') + bytes([10])


def read(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    require(isinstance(value, dict), f'{path.name}: JSON object required')
    return raw, value


def checked_raw(path: Path, expected: str) -> tuple[bytes, dict]:
    raw, value = read(path)
    require(sha(raw) == expected, f'{path.name}: incident SHA changed')
    return raw, value


def moment(value: str) -> datetime:
    require(isinstance(value, str), 'incident event timestamp absent')
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None, 'incident event timezone absent')
    return parsed.astimezone(timezone.utc)


def validate_short_ids(rows_by_area: dict[str, list[dict]]) -> dict[str, list[str]]:
    """Pin the nine list-only numeric IDs without claiming detail validity."""
    require(isinstance(rows_by_area, dict), 'new-page rows invalid')
    seen: set[str] = set()
    short: dict[str, list[str]] = {}
    for code, rows in rows_by_area.items():
        require(isinstance(rows, list), 'new-page records invalid')
        for row in rows:
            identifier = row.get('axbe0001') if isinstance(row, dict) else None
            require(type(identifier) is str and SAFE_ID.fullmatch(identifier)
                    is not None and identifier not in seen,
                    'official incident ID unsafe, duplicate, or missing')
            seen.add(identifier)
            if len(identifier) < 7:
                require(code == '370200000000'
                        and identifier in SHORT_IDS
                        and identifier.isascii() and identifier.isdecimal()
                        and 4 <= len(identifier) <= 5,
                        'unexpected short official institution ID')
                short.setdefault(code, []).append(identifier)
    require(short == {'370200000000': list(SHORT_IDS)},
            'nine short numeric official IDs differ')
    return short


def verify_snapshot_objects(snapshot: dict, mirror: Path) -> dict[str, str]:
    """Verify every indexed historical object without requiring a live-tree match."""
    files = snapshot.get('files')
    require(isinstance(files, list)
            and type(snapshot.get('fileCount')) is int
            and snapshot['fileCount'] == len(files),
            'private mirror snapshot inventory count differs')
    indexed = {}
    for item in files:
        require(isinstance(item, dict), 'private mirror inventory row invalid')
        name, digest, object_name = (item.get(key) for key in
                                     ('sourceRelativePath', 'sha256',
                                      'objectRelativePath'))
        require(type(name) is str and type(digest) is str
                and re.fullmatch(r'[0-9a-f]{64}', digest) is not None
                and type(object_name) is str,
                'private mirror inventory row invalid')
        relative = Path(name)
        require(name == relative.as_posix() and relative.parts
                and not relative.is_absolute() and not relative.drive
                and '..' not in relative.parts and name not in indexed,
                'private mirror source path invalid or repeated')
        require(object_name ==
                f'objects/{digest[:2]}/{digest}{relative.suffix.lower()}',
                'private mirror object path invalid')
        object_path = mirror / object_name
        require(not (mirror / 'objects').is_symlink()
                and not object_path.parent.is_symlink()
                and not object_path.is_symlink()
                and object_path.is_file(),
                f'private mirror object missing: {name}')
        body = object_path.read_bytes()
        require(type(item.get('bytes')) is int
                and len(body) == item['bytes'] and sha(body) == digest,
                f'private mirror object changed: {name}')
        indexed[name] = digest
    return indexed


def frozen_boundary(root: Path, mirror: Path) -> dict:
    """Replay two immutable V5 cycles without consulting the blocked live pointer."""
    proof, proof_sha = V5['load_proof'](root, mirror, initial=False)
    implementation = V5['implementation']()
    prior_checkpoint = proof['cycle7CheckpointSha256']
    prior_ledger = proof['recoveryLedgerSha256']
    prior_slots = proof['priorRequestSlots'] + proof['firstRequestSlots']
    cycles = []
    for number in (1, 2):
        paths = V5['cycle_paths'](root, number)
        cp_raw, cp = checked_raw(paths['checkpoint'],
                                 CASE_SHA256[f'cycle{number}Checkpoint'])
        waiting_raw, waiting = checked_raw(
            paths['waitingStatus'], CASE_SHA256[f'cycle{number}Waiting'])
        receipt_raw, receipt = checked_raw(
            paths['mirrorReceipt'], CASE_SHA256[f'cycle{number}Receipt'])
        first_id, detail_id = V5['run_ids'](number)
        first_path = (root / FIRST_REL / 'batch-runs' /
                      ((first_id or proof['firstPageRunId']) + '.status.json'))
        detail_path = root / DETAIL_REL / 'batch-runs' / (detail_id + '.status.json')
        first_raw, first = read(first_path)
        detail_raw, detail = read(detail_path)
        files = {'firstStatus': first_raw, 'detailStatus': detail_raw}
        files.update({key: paths[key].read_bytes() for key in
                      ('firstManifest', 'detailManifest', 'ledgerBefore',
                       'ledgerFirst', 'ledgerFinal')})
        hashes = cp.get('fileSha256')
        require(cp_raw == canonical(cp) and waiting_raw == canonical(waiting)
                and receipt_raw == canonical(receipt)
                and isinstance(hashes, dict)
                and set(hashes) == set(files)
                and all(sha(raw) == hashes[key] for key, raw in files.items())
                and cp.get('schemaVersion') == 1
                and cp.get('kind') == 'mca-v5-continuation-cycle'
                and cp.get('cycleNumber') == number
                and cp.get('attestationSha256') == proof_sha
                and cp.get('implementationSha256') == implementation
                and cp.get('priorCheckpointSha256') == prior_checkpoint
                and cp.get('firstRunId') == first_id
                and cp.get('detailRunId') == detail_id
                and hashes['ledgerBefore'] == prior_ledger,
                f'V5 frozen cycle {number} chain changed')
        first_slots = 0 if number == 1 else first.get('requestsThisRun')
        require(type(first_slots) is int and type(detail.get('requestsThisRun')) is int
                and cp.get('requestSlots') == first_slots + detail['requestsThisRun']
                and detail.get('runId') == detail_id
                and detail.get('phase') == 'finished'
                and detail.get('error') is None
                and detail.get('rateLimited') is False,
                f'V5 frozen cycle {number} child changed')
        if number == 1:
            require(first_raw == base64.b64decode(
                        proof['firstPageStatusRawBase64'], validate=True)
                    and cp.get('newListPages') == 0
                    and cp.get('firstOutcome') == 'detail_recovery'
                    and files['ledgerBefore'] == files['ledgerFirst'],
                    'V5 cycle 1 replayed recovered first pages')
        else:
            require(first.get('runId') == first_id
                    and first.get('phase') == 'finished'
                    and first.get('error') is None
                    and first.get('rateLimited') is False
                    and first.get('newlySaved') == cp.get('newListPages'),
                    'V5 cycle 2 first-page evidence changed')
            V4['V4']['ledger_delta'](
                V5['_ledger_slots'](files['ledgerBefore']),
                V5['_ledger_slots'](files['ledgerFirst']), first,
                cap=cp['firstRequestCap'])
        V4['V4']['ledger_delta'](
            V5['_ledger_slots'](files['ledgerFirst']),
            V5['_ledger_slots'](files['ledgerFinal']), detail,
            cap=cp['detailRequestCap'])
        prior_slots += cp['requestSlots']
        require(waiting.get('phase') == 'waiting'
                and waiting.get('completedCycles') == number
                and waiting.get('checkpointName') == paths['checkpoint'].name
                and waiting.get('checkpointSha256') == sha(cp_raw)
                and waiting.get('mirrorReceiptName') == paths['mirrorReceipt'].name
                and waiting.get('savedPageCount') == cp.get('savedPageCount')
                and waiting.get('completedDetailCount') ==
                    cp.get('completedDetailCount')
                and waiting.get('cumulativeRequestSlots') == prior_slots
                and receipt.get('kind') == 'mca-v5-continuation-mirror-receipt'
                and receipt.get('cycleNumber') == number
                and receipt.get('checkpointSha256') == sha(cp_raw)
                and receipt.get('waitingStatusSha256') == sha(waiting_raw)
                and receipt.get('cumulativeRequestSlots') == prior_slots
                and all(value.get('publishable') is False
                        for value in (cp, waiting, receipt)),
                f'V5 frozen cycle {number} receipt changed')
        required = V5['mirror_required'](
            root, {'cycle': number, 'firstRunId': first_id,
                   'detailRunId': detail_id}, cp, sha(cp_raw),
            sha(waiting_raw), proof)
        snapshot_sha = receipt.get('mirrorSnapshotSha256')
        require(isinstance(snapshot_sha, str) and len(snapshot_sha) == 64,
                'V5 mirror snapshot SHA absent')
        snapshot = V4['snapshot_source'](root, mirror, snapshot_sha, required)
        indexed = verify_snapshot_objects(snapshot, mirror)
        require(sha(canonical(dict(sorted(indexed.items())))) ==
                    receipt.get('sourceInventorySha256'),
                f'V5 frozen cycle {number} mirror inventory changed')
        for name, digest in cp.get('addedSourceSha256', {}).items():
            require(sha((root / name).read_bytes()) == digest,
                    f'V5 frozen cycle {number} raw source changed')
        cycles.append({'checkpointSha256': sha(cp_raw),
                       'mirrorSnapshotSha256': snapshot_sha,
                       'savedPageCount': cp['savedPageCount'],
                       'completedDetailCount': cp['completedDetailCount'],
                       'cumulativeRequestSlots': prior_slots})
        prior_checkpoint, prior_ledger = sha(cp_raw), hashes['ledgerFinal']
        latest_files = files
        latest_index = indexed
    require(cycles[0]['savedPageCount'] == 205
            and cycles[0]['completedDetailCount'] == 59
            and cycles[0]['cumulativeRequestSlots'] == 102
            and cycles[1]['savedPageCount'] == 206
            and cycles[1]['completedDetailCount'] == 60
            and cycles[1]['cumulativeRequestSlots'] == 107
            and sha(latest_files['firstManifest']) ==
                CASE_SHA256['cycle2FirstManifest']
            and sha(latest_files['detailManifest']) ==
                CASE_SHA256['cycle2DetailManifest']
            and sha(latest_files['ledgerFinal']) ==
                CASE_SHA256['cycle2LedgerFinal'],
            'V5 two-cycle clean boundary changed')
    V4['require_mirror_pointer'](mirror, cycles[-1]['mirrorSnapshotSha256'])
    return {'proofSha256': proof_sha, 'cycles': cycles,
            'inventory': latest_index,
            'firstManifestRaw': latest_files['firstManifest'],
            'detailManifestRaw': latest_files['detailManifest'],
            'ledgerRaw': latest_files['ledgerFinal'],
            'implementationSha256': implementation}


def validate_cycle3(value: dict, *, case: dict = CASE_SHA256,
                    page_sha: dict = PAGE_SHA256) -> dict:
    """Validate the exact first-page-only incident; return an inert proof."""
    prior = value['prior']
    cycles = prior['cycles']
    require(len(cycles) == 2 and cycles[-1]['savedPageCount'] == 206
            and cycles[-1]['completedDetailCount'] == 60
            and cycles[-1]['cumulativeRequestSlots'] == 107
            and cycles[-1]['checkpointSha256'] == case['cycle2Checkpoint'],
            'V5 cycle 2 boundary differs')
    codes, observed = value['seedCodes'], value['observedCodes']
    require(len(codes) == 3289 and len(set(codes)) == 3289
            and observed == codes[:216]
            and tuple(codes[206:216]) == NEW_CODES,
            'official first-page prefix or new area codes differ')
    first, blocked, stop, run = (value[key] for key in
                                 ('first', 'blocked', 'stop', 'schedulerRun'))
    first_raw, blocked_raw, stop_raw, run_raw = (value[key] for key in
        ('firstRaw', 'blockedRaw', 'stopRaw', 'schedulerRunRaw'))
    require(sha(first_raw) == case['failedFirstStatus']
            and sha(blocked_raw) == case['blockedStatus']
            and sha(stop_raw) == case['stop']
            and sha(run_raw) == case['schedulerRun']
            and blocked_raw == canonical(blocked)
            and stop_raw == canonical(stop)
            and run_raw == canonical(run),
            'V5 incident status or stop bytes differ')
    V4['validate_first_progress'](
        first, codes[:206], observed, codes,
        run_id=FIRST_RUN, seed_sha=value['seedSha256'],
        max_areas=10, max_requests=11)
    require(first.get('exitCode') == 1
            and first.get('newlySaved') == 10
            and first.get('attemptedAreas') == 10
            and first.get('requestsThisRun') == 11
            and first.get('rateLimited') is False
            and first.get('error') is None
            and first.get('publishable') is False
            and blocked.get('schemaVersion') == 1
            and blocked.get('kind') == 'mca-v5-continuation'
            and blocked.get('phase') == 'blocked'
            and blocked.get('stage') == 'first-page-controller'
            and blocked.get('completedCycles') == 2
            and blocked.get('checkpointSha256') == case['cycle2Checkpoint']
            and blocked.get('activeFirstPageRunId') == FIRST_RUN
            and blocked.get('activeDetailRunId') == DETAIL_RUN
            and blocked.get('savedPageCount') == 206
            and blocked.get('completedDetailCount') == 60
            and blocked.get('cumulativeRequestSlots') == 107
            and blocked.get('firstStatusSha256') is None
            and blocked.get('ledgerAfterFirstSha256') is None
            and blocked.get('error') ==
                'ValueError: 370200000000: unsafe or unsupported institution ID'
            and stop.get('kind') == 'mca-v5-continuation'
            and stop.get('phase') == 'blocked'
            and stop.get('reasonCode') == 'controller_once_failed'
            and stop.get('error') == blocked.get('error')
            and run.get('kind') == 'mca-v5-scheduler-run'
            and run.get('phase') == 'blocked'
            and run.get('cycle') == 3
            and run.get('reasonCode') == 'controller_once_failed'
            and run.get('stopErrorType') == 'GateError'
            and all(item.get('publishable') is False
                    for item in (first, blocked, stop, run))
            and all(blocked.get(flag) is False for flag in
                    ('nationalComplete', 'snapshotVerified')),
            'V5 first-page-only failure differs')
    require(moment(run['startedAtUtc']) <= moment(blocked['startedAtUtc'])
            <= moment(first['startedAtUtc'])
            <= moment(first['endedAtUtc'])
            <= moment(blocked['endedAtUtc'])
            <= moment(stop['recordedAtUtc'])
            <= moment(run['endedAtUtc']),
            'V5 cycle 3 event order differs')
    require(value['cycle3CheckpointExists'] is False
            and value['detailRunExists'] is False
            and value['ack3Exists'] is False,
            'V5 cycle 3 downstream evidence unexpectedly exists')
    current_first = value['currentFirstManifestRaw']
    current_detail = value['currentDetailManifestRaw']
    current_ledger = value['currentLedgerRaw']
    require(sha(current_first) == case['currentFirstManifest']
            and sha(current_detail) == case['currentDetailManifest']
            and sha(current_ledger) == case['currentLedger']
            and current_detail == prior['detailManifestRaw'],
            'V5 first/detail manifest or ledger changed')
    first_manifest = json.loads(current_first)
    detail_manifest = json.loads(current_detail)
    require(first_manifest.get('completedAreaCount') == 216
            and first_manifest.get('pendingAreaCount') == 3073
            and detail_manifest.get('completedAreaCount') == 206
            and detail_manifest.get('completedDetailCount') == 60
            and detail_manifest.get('sourceFirstPageManifestSha256') ==
                case['cycle2FirstManifest']
            and first_manifest.get('publishable') is False
            and detail_manifest.get('publishable') is False,
            'first-page-only manifest boundary differs')
    prior_slots = V5['_ledger_slots'](prior['ledgerRaw'])
    current_slots = V5['_ledger_slots'](current_ledger)
    delta = V4['V4']['ledger_delta'](prior_slots, current_slots, first, cap=11)
    require(len(delta) == 11, 'first-page request ledger delta differs')
    page_rows = {}
    page_hashes = {}
    require(set(value['newPages']) == set(NEW_CODES)
            and set(page_sha) == set(NEW_CODES),
            'ten saved first-page files absent or extra')
    for code in NEW_CODES:
        page_raw, wrapper = value['newPages'][code]
        page_hashes[(FIRST_REL / f'area-{code}' /
                     'pages/00001.json').as_posix()] = sha(page_raw)
        require(sha(page_raw) == page_sha[code]
                and json.loads(page_raw) == wrapper
                and wrapper.get('httpStatus') == 200
                and wrapper.get('request', {}).get('method') == 'POST'
                and wrapper['request'].get('params') ==
                    {'current': 1, 'size': 10, 'areaCode': code, 'checkSort': 1}
                and wrapper.get('response', {}).get('code') == 0,
                f'{code}: new first-page original changed')
        try:
            body = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
            matching_body = (sha(body) == wrapper['responseSha256']
                             and json.loads(body) == wrapper['response'])
        except (KeyError, TypeError, ValueError, binascii.Error) as error:
            raise RuntimeError(f'{code}: original HTTP body invalid') from error
        data = wrapper['response']['data']
        rows = data['records']
        require(matching_body and isinstance(rows, list)
                and data.get('current') == 1 and data.get('size') == 10
                and type(data.get('total')) is int
                and len(rows) == min(data['total'], 10),
                f'{code}: raw first-page response differs')
        page_rows[code] = rows
    short = validate_short_ids(page_rows)
    require(sum(map(len, page_rows.values())) == 91,
            'new first-page record count differs')
    old, current = prior['inventory'], value['currentInventory']
    status_name = V5['STATUS_REL'].as_posix()
    first_manifest_name = (FIRST_REL / 'manifest.json').as_posix()
    detail_manifest_name = (DETAIL_REL / 'manifest.json').as_posix()
    ledger_name = 'hourly-request-budget.json'
    first_name = (FIRST_REL / 'batch-runs' / (FIRST_RUN + '.status.json')).as_posix()
    receipt_name = V5['cycle_paths'](ROOT, 2)['mirrorReceipt'].relative_to(ROOT).as_posix()
    changed = {status_name, first_manifest_name, ledger_name}
    added = set(page_hashes) | {first_name, receipt_name}
    require(set(current) - set(old) == added
            and set(old) - set(current) == set()
            and {name for name in old if old[name] != current[name]} == changed
            and all(current[name] == digest for name, digest in old.items()
                    if name not in changed)
            and all(current[name] == digest for name, digest in page_hashes.items())
            and current[first_name] == sha(first_raw)
            and current[receipt_name] == case['cycle2Receipt']
            and current[status_name] == sha(blocked_raw)
            and current[first_manifest_name] == sha(current_first)
            and current[detail_manifest_name] == sha(current_detail)
            and current[ledger_name] == sha(current_ledger),
            'V5 cycle 3 source inventory changed beyond first-page-only delta')
    latest_raw, latest = value['mirrorLatestRaw'], value['mirrorLatest']
    require(sha(latest_raw) == case['mirrorLatest']
            and latest.get('snapshotSha256') ==
                cycles[-1]['mirrorSnapshotSha256'],
            'private mirror pointer changed after V5 cycle 2')
    for number, ack in enumerate(value['acks'], 1):
        ack_raw = value['ackRaws'][number - 1]
        cycle = cycles[number - 1]
        require(sha(ack_raw) == case[f'ack{number}']
                and ack_raw == canonical(ack)
                and ack.get('kind') == 'mca-v5-scheduler-reviewed-cycle'
                and ack.get('phase') == 'ok'
                and ack.get('source') == 'manual-adoption'
                and ack.get('cycleNumber') == number
                and ack.get('checkpointSha256') == cycle['checkpointSha256']
                and ack.get('mirrorSnapshotSha256') ==
                    cycle['mirrorSnapshotSha256']
                and ack.get('savedPageCount') == cycle['savedPageCount']
                and ack.get('completedDetailCount') ==
                    cycle['completedDetailCount']
                and ack.get('cumulativeRequestSlots') ==
                    cycle['cumulativeRequestSlots']
                and ack.get('publishable') is False,
                f'V5 manual ACK {number} changed')
    tasks = value['taskStates']
    require(isinstance(tasks, dict)
            and set(tasks) == set(V5['PROBE']['TASK_NAMES']) | {TASK_NAME}
            and all(state == 'Disabled' for state in tasks.values()),
            'all ten MCA tasks must be Disabled')
    return {
        'schemaVersion': 1,
        'kind': 'mca-v6-cycle3-short-id-attestation',
        'v5RecoveryAttestationSha256': prior['proofSha256'],
        'v5ImplementationSha256': prior['implementationSha256'],
        'cycle2CheckpointSha256': cycles[-1]['checkpointSha256'],
        'cycle2MirrorSnapshotSha256': cycles[-1]['mirrorSnapshotSha256'],
        'priorSavedPageCount': 206, 'savedPageCount': 216,
        'completedDetailCount': 60,
        'priorCumulativeRequestSlots': 107,
        'firstRequestSlots': 11, 'cumulativeRequestSlots': 118,
        'firstPageRunId': FIRST_RUN, 'unstartedDetailRunId': DETAIL_RUN,
        'incidentFileSha256': dict(sorted(case.items())),
        'addedPageSha256': dict(sorted(page_hashes.items())),
        'sourceInventorySha256': sha(canonical(dict(sorted(current.items())))),
        'shortNumericIds': list(SHORT_IDS),
        'shortNumericIdLengthCounts': {'4': 7, '5': 2},
        'taskStates': dict(sorted(value['taskStates'].items())),
        'detailEndpointVerified': False, 'resumeAuthorized': False,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }


def observe_runtime() -> dict:
    """Read the nine legacy tasks/processes and the disabled V5 scheduler."""
    observed = V5['PROBE']['observe_quiet_runtime']()
    script = (
        "$ErrorActionPreference='Stop';"
        f"$task=Get-ScheduledTask -TaskPath '\\' -TaskName '{TASK_NAME}' "
        "-ErrorAction Stop;[string]$task.State")
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        timeout=15, check=False)
    require(result.returncode == 0 and result.stdout.strip() == 'Disabled',
            'V5 scheduler task is absent or not Disabled')
    require(observed.get('processes') == []
            and set(observed.get('tasks', {})) ==
                set(V5['PROBE']['TASK_NAMES'])
            and all(state == 'Disabled'
                    for state in observed['tasks'].values()),
            'legacy MCA task or collector process is active')
    return {'tasks': {**observed['tasks'], TASK_NAME: 'Disabled'},
            'processes': []}


def load_cycle3(root: Path = ROOT, mirror: Path = MIRROR, *,
                runtime=observe_runtime) -> dict:
    """Read and verify the incident from local files; never contact MCA."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    require(root == ROOT and mirror == MIRROR,
            'V6 incident source or mirror root differs')
    observed_runtime = runtime()
    require(isinstance(observed_runtime, dict)
            and observed_runtime.get('processes') == [],
            'MCA runtime observation unavailable')
    prior = frozen_boundary(root, mirror)
    _seeds, observations, seed_sha, ordered = V4['source_audit'](root)
    first_path = (root / FIRST_REL / 'batch-runs' /
                  (FIRST_RUN + '.status.json'))
    first_raw, first = checked_raw(first_path, CASE_SHA256['failedFirstStatus'])
    blocked_raw, blocked = checked_raw(
        root / V5['STATUS_REL'], CASE_SHA256['blockedStatus'])
    stop_raw, stop = checked_raw(root / V5['STOP_REL'], CASE_SHA256['stop'])
    first_manifest_raw, _first_manifest = checked_raw(
        root / FIRST_REL / 'manifest.json',
        CASE_SHA256['currentFirstManifest'])
    detail_manifest_raw, _detail_manifest = checked_raw(
        root / DETAIL_REL / 'manifest.json',
        CASE_SHA256['currentDetailManifest'])
    ledger_raw, _ledger = checked_raw(
        root / 'hourly-request-budget.json', CASE_SHA256['currentLedger'])
    pages = {}
    for code in NEW_CODES:
        pages[code] = checked_raw(
            root / FIRST_REL / f'area-{code}' / 'pages/00001.json',
            PAGE_SHA256[code])
    run_raw, scheduler_run = checked_raw(
        SCHEDULER / 'runs' / SCHEDULER_RUN,
        CASE_SHA256['schedulerRun'])
    ack_pairs = [checked_raw(SCHEDULER / 'acks' /
                             f'cycle-{number:04d}.json',
                             CASE_SHA256[f'ack{number}'])
                 for number in (1, 2)]
    latest_raw, latest = checked_raw(
        mirror / 'latest.json', CASE_SHA256['mirrorLatest'])
    current_inventory = {
        relative.as_posix(): sha((root / relative).read_bytes())
        for relative in V4['SYNC']['inventory'](root)
    }
    paths3 = V5['cycle_paths'](root, 3)
    bundle = {
        'prior': prior,
        'seedCodes': ordered,
        'observedCodes': ordered[:len(observations)],
        'seedSha256': seed_sha,
        'firstRaw': first_raw, 'first': first,
        'blockedRaw': blocked_raw, 'blocked': blocked,
        'stopRaw': stop_raw, 'stop': stop,
        'schedulerRunRaw': run_raw, 'schedulerRun': scheduler_run,
        'ackRaws': [pair[0] for pair in ack_pairs],
        'acks': [pair[1] for pair in ack_pairs],
        'currentFirstManifestRaw': first_manifest_raw,
        'currentDetailManifestRaw': detail_manifest_raw,
        'currentLedgerRaw': ledger_raw,
        'newPages': pages,
        'currentInventory': current_inventory,
        'mirrorLatestRaw': latest_raw, 'mirrorLatest': latest,
        'cycle3CheckpointExists': any(path.exists()
                                      for path in paths3.values()),
        'detailRunExists': (root / DETAIL_REL / 'batch-runs' /
                            (DETAIL_RUN + '.status.json')).exists(),
        'ack3Exists': (SCHEDULER / 'acks/cycle-0003.json').exists(),
        'taskStates': observed_runtime['tasks'],
    }
    validate_cycle3(bundle)
    require({relative.as_posix(): sha((root / relative).read_bytes())
             for relative in V4['SYNC']['inventory'](root)} == current_inventory,
            'source inventory moved during offline incident audit')
    return bundle


def attest_bundle(proof: dict, destination: Path, *, refresh) -> dict:
    """Recheck source before and after one exclusive independent proof write."""
    require(callable(refresh)
            and proof.get('kind') == 'mca-v6-cycle3-short-id-attestation'
            and proof.get('publishable') is False
            and proof.get('resumeAuthorized') is False
            and refresh() == proof,
            'incident moved before V6 attestation write')
    signed = {**proof, 'attestedAtUtc': datetime.now(timezone.utc).isoformat()}
    raw = canonical(signed)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staging_name = tempfile.mkstemp(
        prefix=f'.{destination.parent.name}-{destination.name}-',
        suffix='.stage', dir=destination.parent.parent)
    staging = Path(staging_name)
    try:
        with os.fdopen(descriptor, 'wb') as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        require(staging.read_bytes() == raw,
                'V6 attestation staging read-back differs')
        os.link(staging, destination)
    finally:
        staging.unlink(missing_ok=True)
    require(destination.read_bytes() == raw
            and read(destination)[1] == signed,
            'V6 attestation read-back differs')
    require(refresh() == proof,
            'incident moved after V6 attestation write; proof is not accepted')
    return signed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--attest', action='store_true')
    args = parser.parse_args(argv)
    try:
        bundle = load_cycle3()
        proof = validate_cycle3(bundle)
        if args.attest:
            result = attest_bundle(
                proof, ATTEST_PATH,
                refresh=lambda: validate_cycle3(load_cycle3()))
        else:
            result = proof
            if ATTEST_PATH.exists():
                raw, stored = read(ATTEST_PATH)
                require(raw == canonical(stored)
                        and isinstance(stored.get('attestedAtUtc'), str)
                        and stored == {**proof,
                                       'attestedAtUtc': stored['attestedAtUtc']},
                        'existing V6 attestation differs from source')
        summary = {key: result[key] for key in
                   ('kind', 'cycle2CheckpointSha256',
                    'cycle2MirrorSnapshotSha256', 'savedPageCount',
                    'completedDetailCount', 'firstRequestSlots',
                    'cumulativeRequestSlots', 'shortNumericIds',
                    'sourceInventorySha256', 'resumeAuthorized',
                    'publishable')}
        summary['addedPageCount'] = len(result['addedPageSha256'])
        summary['attestationPresent'] = ATTEST_PATH.exists()
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError,
            json.JSONDecodeError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False),
              flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
