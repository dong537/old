"""Offline one-use evidence for MCA V2 detail business-expiry recovery.

No official request, status reset, or cache mutation occurs here. A later V3
controller may only append new work while these failed-boundary bytes remain.
"""

from __future__ import annotations

import argparse
import base64
import binascii
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
V2 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v2.py'), run_name='v3_v2_audit')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'), run_name='v3_first_audit')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'), run_name='v3_detail_audit')
TREE = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'), run_name='v3_tree_lock')
BASELINE = runpy.run_path(str(PROJECT / 'scripts/audit-mca-pipeline-progress.py'), run_name='v3_baseline_audit')
FETCHER = INC['FETCHER']
FIRST_ID = 'firstpage-20261119-auto-0011'
DETAIL_ID = 'inc-20261119-0005'
SHA = re.compile(r'[0-9a-f]{64}\Z')
CASE = {
    'v2': 'a95ced7264843aed78f4d46e61da9d92c5c07b5c46d44f2e3573b6e504c006f9',
    'cycle1': 'a74fa04fff3ef3222586f678a8598e2fffdd931490c538eff52de28aeb07deef',
    'firstStatus': 'd673a01d2883665b6eac64330294f4db31441245f99e0c5aac7b2785d33c2d81',
    'detailStatus': 'e08695922944b81f2315aeed8d01b754aa27c96222bb4436943e25016f178459',
    'diagnostic': '5111992c25bfc6acf3cfad9f141e44160bac8ba0440b84fb5ae1610c5c4a761d',
    'seed': 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
    'firstManifest': 'ee5ffaa94973ce34c01c4caf3fa262eb8abbf6606547fae98540d227e9c33714',
    'detailManifest': 'dc5bdc5afead371c3f7f475c113f556d5908f967a0de097d71d9e016e63f5485',
    'ledger': '1dadda9435f90a6ee23ea65e7253fa196e69ce6baa2b4a4277e5ce1528daad56',
    'seedCount': 3289, 'priorPageCount': 120, 'savedPageCount': 139,
    'incrementalDetailCount': 27, 'historicalDetailCount': 36, 'sourceCount': 28,
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def obj(raw, label):
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{label}: JSON object required')
    return value


def instant(value):
    value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        raise RuntimeError('timezone missing')
    return value.astimezone(timezone.utc)


def attestation_path(root):
    return Path(root) / 'batch-runs/inc-20261119-0005.expiry-recovery-v3.json'


def paths(root):
    root = Path(root)
    first = root / 'national-area-first-pages-20261119'
    detail = root / 'national-incremental-details-20261119'
    return {
        'v2': root / 'batch-runs/interleave-v2.status.json',
        'cycle1': root / 'batch-runs/interleave-v2-checkpoints/cycle-0001.json',
        'cycle1First': root / 'batch-runs/interleave-v2-checkpoints/cycle-0001.first-manifest.json',
        'cycle1Detail': root / 'batch-runs/interleave-v2-checkpoints/cycle-0001.detail-manifest.json',
        'firstStatus': first / 'batch-runs' / f'{FIRST_ID}.status.json',
        'detailStatus': detail / 'batch-runs' / f'{DETAIL_ID}.status.json',
        'diagnostic': root / 'errors/20261119T140654845183Z-63498999.json',
        'seed': root / 'national-area-tree-seeds-20261119.json',
        'firstManifest': first / 'manifest.json',
        'detailManifest': detail / 'manifest.json',
        'ledger': root / 'hourly-request-budget.json',
        'firstDir': first, 'detailDir': detail,
        'finalDir': root / 'national-observed-details-20261119',
    }


def file_inventory(root, files):
    root = Path(root).resolve()
    result = {}
    for file in files:
        file = Path(file).resolve()
        name = file.relative_to(root).as_posix()
        if not file.is_file() or name in result:
            raise RuntimeError('frozen file missing or duplicated')
        result[name] = digest(file.read_bytes())
    return dict(sorted(result.items()))


def verify_file_inventory(root, inventory):
    if not isinstance(inventory, dict) or not inventory:
        raise RuntimeError('frozen file inventory missing')
    root = Path(root).resolve()
    for name, expected in inventory.items():
        if not isinstance(name, str) or not SHA.fullmatch(str(expected)):
            raise RuntimeError('frozen file inventory invalid')
        file = (root / name).resolve()
        file.relative_to(root)
        if not file.is_file():
            raise RuntimeError(f'frozen file missing: {name}')
        if digest(file.read_bytes()) != expected:
            raise RuntimeError(f'frozen file changed: {name}')


def validate_failure(stage, first, detail, diagnostic, expected):
    if (stage.get('kind') != 'mca-reviewed-interleave-v2'
            or stage.get('phase') != 'blocked'
            or stage.get('stage') != 'incremental-detail-controller'
            or stage.get('completedCycles') != 1
            or stage.get('activeFirstPageRunId') != FIRST_ID
            or stage.get('activeDetailRunId') != DETAIL_ID
            or stage.get('error') != 'RuntimeError: V2 detail child failed'
            or stage.get('publishable') is not False):
        raise RuntimeError('V2 failure state differs from reviewed boundary')
    if first.get('rateLimited') is not False or detail.get('rateLimited') is not False:
        raise RuntimeError('reviewed failure was not rate-limited')
    if (first.get('runId') != FIRST_ID or first.get('phase') != 'finished'
            or first.get('exitCode') != 1 or first.get('error') is not None
            or first.get('seedCount') != expected['seedCount']
            or first.get('reusedCache') != expected['priorPageCount']
            or first.get('newlySaved') != expected['savedPageCount'] - expected['priorPageCount']
            or first.get('pendingAreas') != expected['seedCount'] - expected['savedPageCount']
            or first.get('requestsThisRun') != 20
            or detail.get('runId') != DETAIL_ID or detail.get('phase') != 'finished'
            or detail.get('exitCode') != 2
            or detail.get('error') != 'FetchError: orgBaseDetail: business code 1'
            or detail.get('newlySavedDetails') != 1
            or detail.get('completedDetailCount') != expected['incrementalDetailCount']
            or detail.get('requestsThisRun') != 4
            or detail.get('publishable') is not False):
        raise RuntimeError('failed batch statuses differ')
    params = diagnostic.get('params')
    if (diagnostic.get('endpoint') != 'orgBaseDetail'
            or diagnostic.get('httpStatus') != 200
            or diagnostic.get('businessCode') != 1
            or diagnostic.get('message') != '请求已过期'
            or not isinstance(params, dict)
            or not re.fullmatch(r'[A-Za-z0-9_-]{7,64}', str(params.get('axbe0001', '')))
            or not SHA.fullmatch(str(diagnostic.get('responseSha256', '')))):
        raise RuntimeError('diagnostic is not the reviewed expired request')


def frozen_bytes(path, key, prior):
    if prior is None:
        raw = path.read_bytes()
    else:
        try:
            raw = base64.b64decode(prior[key], validate=True)
        except (KeyError, TypeError, ValueError, binascii.Error) as error:
            raise RuntimeError(f'{key}: frozen bytes missing') from error
    if digest(raw) != CASE[{'frozenFirstPageManifestBase64': 'firstManifest',
                            'frozenDetailManifestBase64': 'detailManifest',
                            'frozenLedgerBase64': 'ledger'}[key]]:
        raise RuntimeError(f'{key}: reviewed bytes changed')
    return raw


def evidence(root, now=None, *, prior=None):
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    p = paths(root)
    old = {}
    for name in ('v2', 'cycle1', 'firstStatus', 'detailStatus', 'diagnostic', 'seed'):
        raw = p[name].read_bytes()
        if digest(raw) != CASE[name]:
            raise RuntimeError(f'{name}: reviewed bytes changed')
        old[name] = obj(raw, name)
    stage, cycle, first = old['v2'], old['cycle1'], old['firstStatus']
    detail, diagnostic = old['detailStatus'], old['diagnostic']
    validate_failure(stage, first, detail, diagnostic, CASE)
    if (stage.get('checkpointSha256') != CASE['cycle1']
            or stage.get('checkpointName') != 'cycle-0001.json'
            or stage.get('implementationSha256') != V2['implementation']()
            or cycle.get('kind') != 'mca-interleave-v2-cycle'
            or cycle.get('cycleNumber') != 1
            or cycle.get('firstPageRunId') != 'firstpage-20261119-auto-0010'
            or cycle.get('detailRunId') != 'inc-20261119-0004'
            or cycle.get('pendingAreas') != CASE['seedCount'] - CASE['priorPageCount']
            or cycle.get('completedDetailCount') != CASE['incrementalDetailCount'] - 1
            or cycle.get('fileSha256', {}).get('firstManifest') != digest(p['cycle1First'].read_bytes())
            or cycle.get('fileSha256', {}).get('detailManifest') != digest(p['cycle1Detail'].read_bytes())):
        raise RuntimeError('V2 frozen checkpoint or implementation differs')
    V2['verify_original'](root, V2['modules']())
    first_raw = frozen_bytes(p['firstManifest'], 'frozenFirstPageManifestBase64', prior)
    detail_raw = frozen_bytes(p['detailManifest'], 'frozenDetailManifestBase64', prior)
    ledger_raw = frozen_bytes(p['ledger'], 'frozenLedgerBase64', prior)
    if detail_raw != p['cycle1Detail'].read_bytes():
        raise RuntimeError('old detail manifest differs from cycle 1')
    seed, seed_sha = FIRST['load_verified_seeds'](p['seed'], root / 'area-tree-20261119')
    if seed_sha != CASE['seed'] or seed['seedCount'] != CASE['seedCount']:
        raise RuntimeError('area tree or seed changed')
    observations = FIRST['scan_cache'](p['firstDir'], seed['seeds'], seed_sha)
    codes = [item['sbcode'] for item in seed['seeds'][:CASE['savedPageCount']]]
    first_manifest = obj(first_raw, 'frozen first manifest')
    selected = {code: observations[code] for code in codes}
    rebuilt = FIRST['progress_document'](p['seed'], seed_sha, seed['seeds'], selected)
    first_manifest.pop('auditedAtUtc', None)
    rebuilt.pop('auditedAtUtc', None)
    if (first_manifest != rebuilt or first_manifest['completedAreaCodes'] != codes
            or prior is None and len(observations) != len(codes)):
        raise RuntimeError('frozen first manifest or cached pages differ')
    queue = INC['build_partial_queue'](p['seed'], root / 'area-tree-20261119', p['firstDir'])
    completed, attested = INC['scan_incremental_cache'](p['detailDir'], queue)
    if (len(completed) < CASE['incrementalDetailCount']
            or len(attested) < CASE['sourceCount']
            or prior is None and (len(completed) != CASE['incrementalDetailCount']
                                  or len(attested) != CASE['sourceCount'])):
        raise RuntimeError('incremental detail or source count differs')
    identifier = diagnostic['params']['axbe0001']
    if (identifier not in {item['institutionId'] for item in queue['items']}
            or identifier not in attested
            or prior is None and identifier in completed):
        raise RuntimeError('expired ID lacks an observed source')
    ledger = obj(ledger_raw, 'frozen hourly ledger')
    if (ledger.get('schemaVersion') != 1 or ledger.get('windowSeconds') != 3600
            or ledger.get('limit') != 60 or not isinstance(ledger.get('requestStartedAtUtc'), list)
            or len(ledger['requestStartedAtUtc']) > 60):
        raise RuntimeError('frozen hourly ledger invalid')
    slots = [instant(x) for x in ledger['requestStartedAtUtc']]
    if slots != sorted(set(slots)) or any(x > now for x in slots):
        raise RuntimeError('frozen hourly ledger order invalid')
    f_start, f_end = instant(first['startedAtUtc']), instant(first['endedAtUtc'])
    d_start, d_end = instant(detail['startedAtUtc']), instant(detail['endedAtUtc'])
    requested = instant(diagnostic['requestedAtUtc'])
    first_slots = [x for x in slots if f_start <= x <= f_end]
    detail_slots = [x for x in slots if d_start <= x <= d_end]
    if (not f_start < f_end < d_start < requested < d_end <= now
            or len(first_slots) != first['requestsThisRun']
            or len(detail_slots) != detail['requestsThisRun']
            or abs((requested - detail_slots[-1]).total_seconds()) > 5):
        raise RuntimeError('failed request slots differ from hourly ledger')
    file_list = [p[k] for k in ('v2', 'cycle1', 'cycle1First', 'cycle1Detail',
                 'firstStatus', 'detailStatus', 'diagnostic', 'seed')]
    file_list += [p['firstDir'] / f'area-{code}/pages/00001.json' for code in codes]
    file_list += [p['detailDir'] / 'sources' / f'{key}.json' for key in sorted(attested)]
    file_list += [p['detailDir'] / 'details' / f'{key}.json' for key in sorted(completed)]
    file_list += sorted((p['detailDir'] / 'detail-checkpoints').glob('*/*.json'))
    final_files = sorted((p['finalDir'] / 'details').glob('*.json'))
    for folder in root.glob('area-*'):
        if folder.is_dir() and BASELINE['AREA'].match(folder.name):
            final_files += sorted((folder / 'details').glob('*.json'))
    for dirname in BASELINE['DETAIL_DIRS'].values():
        directory = root / dirname
        if directory != p['finalDir']:
            final_files += sorted((directory / 'details').glob('*.json'))
            file_list += sorted((directory / 'detail-checkpoints').glob('*/*.json'))
    baseline = BASELINE['audit'](root)
    if (baseline['observed']['idsWithValidDetailPairs'] < CASE['historicalDetailCount']
            or prior is None and baseline['observed']['idsWithValidDetailPairs']
            != CASE['historicalDetailCount']):
        raise RuntimeError('historical detail count differs')
    file_list += final_files + sorted((p['finalDir'] / 'detail-checkpoints').glob('*/*.json'))
    if prior is None:
        newly_saved = [obj((p['detailDir'] / 'details' / f'{key}.json').read_bytes(), 'detail')
                       for key in completed if d_start <= instant(obj((p['detailDir'] / 'details' / f'{key}.json').read_bytes(), 'detail')['fetchedAtUtc']) <= d_end]
        if len(newly_saved) != 1:
            raise RuntimeError('failed batch did not save exactly one full detail')
        endpoints = newly_saved[0]['endpoints']
        for slot, name in zip(detail_slots[1:3], FETCHER['DETAIL_PATHS']):
            if abs((instant(endpoints[name]['requestedAtUtc']) - slot).total_seconds()) > 5:
                raise RuntimeError('new detail request does not match ledger')
        inventory = file_inventory(root, file_list)
    else:
        inventory = prior['frozenFileSha256']
        verify_file_inventory(root, inventory)
    return {
        'schemaVersion': 1, 'kind': 'mca-reviewed-inc-0005-expiry-v3-migration',
        'frozenV2StatusSha256': CASE['v2'], 'v2Cycle1CheckpointSha256': CASE['cycle1'],
        'failedFirstPageStatusSha256': CASE['firstStatus'],
        'failedDetailStatusSha256': CASE['detailStatus'],
        'failureDiagnosticSha256': CASE['diagnostic'], 'seedSha256': CASE['seed'],
        'firstPageManifestSha256': CASE['firstManifest'],
        'detailManifestSha256': CASE['detailManifest'], 'frozenLedgerSha256': CASE['ledger'],
        'frozenFirstPageManifestBase64': base64.b64encode(first_raw).decode('ascii'),
        'frozenDetailManifestBase64': base64.b64encode(detail_raw).decode('ascii'),
        'frozenLedgerBase64': base64.b64encode(ledger_raw).decode('ascii'),
        'savedPageCount': CASE['savedPageCount'],
        'incrementalCompletedDetailCount': CASE['incrementalDetailCount'],
        'historicalCompletedDetailCount': CASE['historicalDetailCount'],
        'failedDetailId': identifier,
        'allowedDetailSuccessorRunId': 'inc-20261119-0006',
        'allowedFirstPageSuccessorRunId': 'firstpage-20261119-auto-0012',
        'frozenFileSha256': inventory, 'nationalComplete': False, 'publishable': False,
    }


@contextmanager
def recovery_locks(root):
    with FETCHER['exclusive_run_lock'](Path(root) / 'batch-runs/stage-handoff-lock'):
        with TREE['controller_lock'](Path(root) / 'batch-runs'):
            with FETCHER['exclusive_run_lock'](Path(root)):
                yield


def create_attestation(root, *, authorization, now=None):
    if not isinstance(authorization, str) or not authorization.strip():
        raise RuntimeError('reviewed recovery authorization required')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    with recovery_locks(root):
        path = attestation_path(root)
        if path.exists():
            raise RuntimeError('recovery attestation already exists')
        if any((root / name).exists() for name in (
                'national-incremental-details-20261119/batch-runs/inc-20261119-0006.status.json',
                'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0012.status.json',
                'batch-runs/interleave-v3.status.json')):
            raise RuntimeError('V3 successor already exists before attestation')
        if any((root / name).exists() for name in (
                'batch-runs/stage-handoff.stop', 'batch-runs/interleave-v2.stop',
                'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop')):
            raise RuntimeError('MCA stop file present')
        proof = evidence(root, now)
        proof['authorization'] = authorization.strip()
        proof['attestedAtUtc'] = now.isoformat()
        path.parent.mkdir(parents=True, exist_ok=True)
        body = (json.dumps(proof, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        return proof


def verify_attestation(root, *, now=None):
    now = now or datetime.now(timezone.utc)
    raw = attestation_path(root).read_bytes()
    saved = obj(raw, 'V3 attestation')
    if (not isinstance(saved.get('authorization'), str) or not saved['authorization'].strip()
            or saved.get('kind') != 'mca-reviewed-inc-0005-expiry-v3-migration'
            or saved.get('publishable') is not False
            or instant(saved.get('attestedAtUtc')) > now):
        raise RuntimeError('V3 attestation metadata invalid')
    expected = evidence(root, now, prior=saved)
    if saved != {**expected, 'authorization': saved['authorization'],
                 'attestedAtUtc': saved['attestedAtUtc']}:
        raise RuntimeError('V3 attestation proof changed')
    return digest(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--authorize-reviewed-recovery')
    args = parser.parse_args(argv)
    try:
        if args.check:
            if attestation_path(ROOT).exists():
                value = {'phase': 'attested', 'attestationSha256': verify_attestation(ROOT)}
            else:
                proof = evidence(ROOT)
                value = {'phase': 'evidence-valid', 'savedPageCount': proof['savedPageCount'],
                         'incrementalCompletedDetailCount': proof['incrementalCompletedDetailCount']}
        else:
            proof = create_attestation(ROOT, authorization=args.authorize_reviewed_recovery)
            value = {'phase': 'attested', 'savedPageCount': proof['savedPageCount']}
        print(json.dumps({**value, 'requestsSent': 0}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        print(json.dumps({'phase': 'blocked', 'error': str(error), 'requestsSent': 0}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
