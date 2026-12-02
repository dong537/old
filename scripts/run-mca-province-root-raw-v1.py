"""Collect only official level-1 province-root followup pages as private raw evidence.

--check is offline. --run is the sole website entry and must not overlap an MCA
collector. No action cleans institutions or promotes data into the website.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import tempfile
import time


PROJECT = Path(__file__).resolve().parents[1]
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                      run_name='mca_province_raw_sources')
PROBE = runpy.run_path(str(PROJECT / 'scripts/probe-mca-root-deep-page-v1.py'),
                       run_name='mca_province_raw_probe')
TREE = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'),
                      run_name='mca_province_raw_controller_lock')
ROOT = AREA['ROOT']
FIRST = AREA['FIRST']
FETCHER = AREA['FETCHER']
CORE = AREA['CORE']
RUNS_REL = Path('national-root-page-raw-v1/runs')
AUTO_REL = Path('national-root-page-raw-v1/auto')
RECOVERY_ID = 'rootraw-20261120-0001'
RECOVERY_NEXT_ID = 'rootraw-20261120-0002'
RECOVERY_REL = Path('national-root-page-raw-v1/recoveries') / RECOVERY_ID
RECOVERY_ID_0010 = 'rootraw-20261120-0010'
HENAN = '410000000000'
RUN_ID = re.compile(r'rootraw-[0-9]{8}-[0-9]{4}\Z')
PREFIX = re.compile(r'rootraw-[0-9]{8}\Z')
PROBE_ID = re.compile(r'deepprobe-[0-9]{8}-[0-9]{4}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
CODE = re.compile(r'[0-9]{12}\Z')
MAX_ROOT_PAGES = 5000
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
RECOVERY_PINS = {
    'plan.json': '29c9957465340219c41a7ac0bbe53883e0d2f2ee4b3b2c738ace51c0829af35a',
    'status.json': 'a4655b32c49679b11ec296de68b2fe04ce3c98a23d5a746f066191bc02c4a633',
    'pages/area-110000000000/00002.json': '7e547739fef6855b2a208c483d48ce5ae8389070e496a98065f97af84d623f22',
    'pages/area-120000000000/00002.json': 'c58779bd2e4bafe1164ef5d8556a8a38170c3f9e8c8ea46f895f1f51ab65d256',
    'pages/area-130000000000/00002.json': '8f3af7e8816bf7ebf27bdc4fb83a51b2b67284535383643fc72faa80d5790168',
    'pages/area-140000000000/00002.json': '1cae1e4c243b13ae28f27a87b0df951f9fe0474824054aab258b279297aa752d',
    'ledgerSnapshotSha256': 'f97b5567c93f7d52977198fdbb9dffc9ef50f22d1b09e3073706266ccaff9bad',
}
RECOVERY_PINS_0010 = {
    'plan.json': '11855ec571539392a4d98a816fc375e51a2103fa69e73c2956d7bdc761e556c3',
    'status.json': 'a13689a5142275c2791001151b43a685acf16a1168e116e77102178d609c1120',
    'pages/area-440000000000/00004.json': '288cd77e1243f4a80757e55f799c3c65d3acc8806a3ff21afc580edd0342c876',
    'pages/area-450000000000/00004.json': '1493a21470e132734545ff7823bbc15bcdbdff91d5cb3a8f67abd7927f04db99',
    'pages/area-460000000000/00004.json': 'a842c4686eac047cbbb6fb222000cec7192dc8417a09e418aa32f3db37db8f43',
    'pages/area-500000000000/00004.json': '46ccd01f0f33fdb825121250c1ee0b9ba33a8d2308d3f9c23cc5df7908ed5f77',
    'pages/area-510000000000/00004.json': '1cf4c778ee3778bfb01c75e1b53afca1aacf140a73f14f272b77f38bec092d80',
    'ledgerSnapshotSha256': 'ed55848ad02cb880fc22f19a9b2020ba81a41fecaa31fdb75a337148298fba94',
}
RECOVERY_SPECS = {
    RECOVERY_ID: (4, 5, RECOVERY_PINS),
    RECOVERY_ID_0010: (5, 6, RECOVERY_PINS_0010),
}
PROBE_STAGES = {'tasks', 'processes'}
PROBE_REASONS = {'timeout', 'command_failed', 'invalid_json', 'spawn_failed',
                 'incomplete', 'invalid_shape', 'task_not_disabled',
                 'scheduler_parent_invalid', 'command_line_unavailable',
                 'collector_process_present', 'scheduler_parent_missing'}
TRANSIENT_PROBE_REASONS = {'timeout', 'command_failed', 'invalid_json'}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def probe_diagnostic(error):
    probe_error = CORE['ATTEST']['V5']['PROBE']['RuntimeProbeError']
    if not isinstance(error, probe_error):
        return {'stage': None, 'reason': None}
    stage = error.stage if error.stage in PROBE_STAGES else 'unknown'
    reason = error.reason if error.reason in PROBE_REASONS else 'unknown'
    return {'stage': stage, 'reason': reason}


def quiet_runtime_with_retry(observer=None, failures=None):
    """Retry one local observation only; never retry a website request."""
    failures = [] if failures is None else failures
    probe_error = CORE['ATTEST']['V5']['PROBE']['RuntimeProbeError']
    for attempt in range(2):
        try:
            CORE['quiet_runtime'](observer)
            return
        except probe_error as error:
            diagnostic = probe_diagnostic(error)
            failures.append(diagnostic)
            if (attempt == 0
                    and diagnostic['stage'] in PROBE_STAGES
                    and diagnostic['reason'] in TRANSIENT_PROBE_REASONS):
                continue
            raise


def guard(root, *, run=False, replacements=()):
    root = Path(root)
    require(not root.is_symlink(), 'province source root symlink rejected')
    root = root.resolve()
    if root == ROOT:
        require(all(item is None for item in replacements),
                'production province run cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents,
                'test province source must be under temporary root')
        if run:
            require(all(item is not None for item in replacements),
                    'temporary province run requires fake safety dependencies')
    return root


def gate_from_probe_rows(run_100, run_101, rows_100, rows_101):
    require(type(run_100) is str and PROBE_ID.fullmatch(run_100)
            and type(run_101) is str and PROBE_ID.fullmatch(run_101)
            and run_100 != run_101, 'probe run IDs invalid')

    def ids(rows):
        require(type(rows) is list and len(rows) == 10,
                'adjacent probe row count differs')
        values = [row.get('axbe0001') if type(row) is dict else row[0]
                  for row in rows]
        require(all(type(item) is str and item for item in values)
                and len(set(values)) == 10, 'adjacent probe IDs invalid')
        return set(values)

    require(not ids(rows_100) & ids(rows_101),
            'adjacent province deep pages overlap; pagination gate closed')
    return {'probe100RunId': run_100, 'probe101RunId': run_101,
            'knownPages': [[HENAN, 100], [HENAN, 101]],
            'distinctIds': True}


def load_gate(root, run_100, run_101):
    first = PROBE['verify_run'](root, run_100)
    second = PROBE['verify_run'](root, run_101)
    require(first['pageNumber'] == 100 and second['pageNumber'] == 101,
            'adjacent province probe page numbers differ')
    folder = Path(root) / 'national-root-deep-page-probes-v1/runs'
    _raw, one = CORE['read'](folder / run_100 / 'response.json')
    _raw, two = CORE['read'](folder / run_101 / 'response.json')
    gate = gate_from_probe_rows(
        run_100, run_101, one['response']['data']['records'],
        two['response']['data']['records'])
    gate['probe100ResponseSha256'] = one['responseSha256']
    gate['probe101ResponseSha256'] = two['responseSha256']
    return gate


def checked_gate(gate, run_100, run_101):
    require(type(gate) is dict
            and gate.get('probe100RunId') == run_100
            and gate.get('probe101RunId') == run_101
            and gate.get('knownPages') == [[HENAN, 100], [HENAN, 101]]
            and gate.get('distinctIds') is True
            and all(type(gate.get(key)) is str
                    and SHA.fullmatch(gate[key]) for key in
                    ('probe100ResponseSha256', 'probe101ResponseSha256')),
            'adjacent province deep-page gate invalid')
    return gate


def load_sources(root):
    root = Path(root)
    document, seed_sha = FIRST['load_verified_seeds'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119')
    seeds = [item for item in document['seeds'] if item.get('level') == 1]
    require(len(seeds) == 32
            and len({item['sbcode'] for item in seeds}) == 32
            and all(item.get('queryable') is True for item in seeds),
            'expected exactly 32 verified level-1 roots')
    roots = []
    for seed in seeds:
        code = seed['sbcode']
        require(type(code) is str and CODE.fullmatch(code),
                'invalid province root code')
        path = (root / 'national-area-first-pages-20261119'
                / f'area-{code}/pages/00001.json')
        first = FIRST['checked_cached_page'](path, code)
        require(first['serverPageSize'] == 10
                and type(first['reportedTotal']) is int
                and 0 <= first['reportedTotal'] <= MAX_ROOT_PAGES * 10,
                'province root first-page total or size invalid')
        roots.append({'areaCode': code,
                      'firstPageFileSha256': first['storedFileSha256'],
                      'reportedTotal': first['reportedTotal'],
                      'serverPageSize': first['serverPageSize']})
    return seed_sha, roots


def page_key(code, page):
    return f'{code}:{page}'


def page_rel(code, page):
    return f'pages/area-{code}/{page:05d}.json'


def scan_runs(root, roots, seed_sha, gate, *, source_loader=None,
              probe_loader=None, recovery_pins=None):
    """Resume only from sealed raw files; institution-field audit is deferred."""
    known = {item['areaCode']: item for item in roots}
    evidence = {}
    runs = Path(root) / RUNS_REL
    if not runs.exists():
        return evidence
    require(runs.is_dir() and not runs.is_symlink(),
            'province run root invalid')
    for folder in sorted(runs.iterdir()):
        require(folder.is_dir() and not folder.is_symlink()
                and RUN_ID.fullmatch(folder.name),
                'unknown province run entry')
        plan_raw, plan = CORE['read'](folder / 'plan.json')
        status_raw, status = CORE['read'](folder / 'status.json')
        recovered = (folder.name in RECOVERY_SPECS
                     and status.get('phase') == 'blocked')
        if recovered:
            receipt = verify_recovery(
                root, run_id=folder.name, source_loader=source_loader,
                probe_loader=probe_loader, pins=recovery_pins)
        else:
            require((folder / 'receipt.json').is_file(),
                    'province run unsealed; manual review required')
            _receipt_raw, receipt = CORE['read'](folder / 'receipt.json')
        selected = plan.get('selectedPages')
        completed = status.get('completedPages')
        observed = status.get('observedPages')
        hashes = receipt.get('filesSha256')
        require(plan.get('schemaVersion') == status.get('schemaVersion') == 1
                and plan.get('runId') == status.get('runId')
                == receipt.get('runId') == folder.name
                and plan.get('sourceSeedSha256') == seed_sha
                and plan.get('gate') == gate
                and type(selected) is list and 1 <= len(selected) <= 10
                and type(completed) is list
                and type(observed) is list and len(completed) == len(observed)
                and ((status.get('phase') in ('finished', 'yielded')
                      and status.get('errorType') is None and not recovered)
                     or (recovered and status.get('errorType')
                         == 'RuntimeProbeError'))
                and type(status.get('requestsThisRun')) is int
                and 0 <= status['requestsThisRun'] <= 20
                and type(hashes) is dict
                and hashes.get('plan.json') == sha(plan_raw)
                and hashes.get('status.json') == sha(status_raw)
                and receipt.get('kind') == (
                    'mca-province-root-runtime-probe-recovery-receipt'
                    if recovered else 'mca-province-root-raw-run-receipt')
                and all(plan.get(key) is False and status.get(key) is False
                        and receipt.get(key) is False for key in FLAGS),
                'province run metadata unsealed or differs')
        require(completed == [page_key(x['areaCode'], x['pageNumber'])
                              for x in selected[:len(completed)]]
                and (status['phase'] != 'finished'
                     or len(completed) == len(selected)),
                'province completed page prefix differs')
        selected_keys = []
        for task in selected:
            code, page = task['areaCode'], task['pageNumber']
            require(code in known and type(page) is int
                    and 2 <= page <= MAX_ROOT_PAGES
                    and (code, page) not in {(HENAN, 100), (HENAN, 101)}
                    and task.get('firstPageSha256')
                        == known[code]['firstPageFileSha256'],
                    'province task outside anchored root scope')
            selected_keys.append((code, page))
        require(len(set(selected_keys)) == len(selected_keys),
                'province run has duplicate planned pages')
        expected = {'plan.json', 'status.json'}
        for task, value in zip(selected[:len(completed)], observed):
            code, page = task['areaCode'], task['pageNumber']
            relative = page_rel(code, page)
            path = folder / relative
            require(path.is_file() and not path.is_symlink()
                    and type(hashes.get(relative)) is str
                    and SHA.fullmatch(hashes[relative])
                    and sha(path.read_bytes()) == hashes[relative],
                    'province raw page missing or SHA differs from receipt')
            expected.add(relative)
            require(type(value) is dict
                    and value.get('areaCode') == code
                    and value.get('pageNumber') == page
                    and type(value.get('reportedTotal')) is int
                    and value['reportedTotal'] >= 0
                    and value.get('serverSize') == 10
                    and type(value.get('rowCount')) is int
                    and 0 <= value['rowCount'] <= 10
                    and value.get('totalDrift') is
                        (value['reportedTotal'] != known[code]['reportedTotal']),
                    'province page observation metadata differs')
            require((code, page) not in evidence,
                    'duplicate province raw page observation')
            evidence[(code, page)] = value
        require(set(hashes) == expected,
                'province receipt file inventory differs')
        actual_files = {item.relative_to(folder).as_posix()
                        for item in folder.rglob('*') if item.is_file()}
        require(actual_files == (expected if recovered
                                 else expected | {'receipt.json'}),
                'province run contains unexpected or missing files')
    return evidence


def choose_pages(roots, observed, probe_pages, max_pages):
    require(type(max_pages) is int and 1 <= max_pages <= 10,
            'invalid province batch page limit')
    require(len({item['areaCode'] for item in roots}) == len(roots),
            'duplicate province roots')
    targets = {}
    for root in roots:
        code = root['areaCode']
        totals = [root['reportedTotal']]
        totals.extend(value['reportedTotal']
                      for (area, _page), value in observed.items()
                      if area == code)
        targets[code] = math.ceil(max(totals) / 10)
        require(targets[code] <= MAX_ROOT_PAGES,
                'province reported page count exceeds bound')
    tasks = []
    for page in range(2, max(targets.values(), default=1) + 1):
        for root in roots:
            code = root['areaCode']
            if (page <= targets[code]
                    and (code, page) not in observed
                    and (code, page) not in probe_pages):
                tasks.append({'areaCode': code, 'pageNumber': page,
                              'firstPageSha256': root['firstPageFileSha256']})
                if len(tasks) == max_pages:
                    return tasks
    return tasks


def inspect_response(wrapper, code, page, baseline_total):
    require(type(wrapper) is dict and wrapper.get('request') == {
        'url': FETCHER['API_BASE'] + FETCHER['LIST_PATH'],
        'method': 'POST',
        'params': FETCHER['page_params'](page, code, True),
    } and wrapper.get('httpStatus') == 200,
            'province request identity or HTTP status differs')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    response = json.loads(raw)
    require(sha(raw) == wrapper.get('responseSha256')
            and response == wrapper.get('response')
            and type(response) is dict and response.get('code') == 0,
            'province original response SHA or business code differs')
    require(CORE['moment'](wrapper['requestedAtUtc'])
            <= CORE['moment'](wrapper['fetchedAtUtc']),
            'province response time window differs')
    data = response.get('data')
    require(type(data) is dict and data.get('current') == page
            and type(data.get('total')) is int and data['total'] >= 0
            and data.get('size') == 10
            and type(data.get('records')) is list
            and len(data['records']) <= 10,
            'province response page envelope differs')
    expected = min(10, max(0, data['total'] - (page - 1) * 10))
    return {'areaCode': code, 'pageNumber': page,
            'reportedTotal': data['total'], 'serverSize': 10,
            'rowCount': len(data['records']),
            'totalDrift': data['total'] != baseline_total,
            'pageLengthIssue': len(data['records']) != expected}


def recovery_rel(run_id):
    require(run_id in RECOVERY_SPECS,
            'province runtime-probe recovery run ID not approved')
    return Path('national-root-page-raw-v1/recoveries') / run_id


def recovery_document(root, source_loader=None, probe_loader=None, pins=None,
                      *, run_id=RECOVERY_ID):
    """Reconstruct one explicitly approved blocked run without site I/O."""
    root = guard(root, replacements=(source_loader, probe_loader, pins))
    require(run_id in RECOVERY_SPECS,
            'province runtime-probe recovery run ID not approved')
    expected_pages, expected_slots, production_pins = RECOVERY_SPECS[run_id]
    pins = production_pins if pins is None else pins
    if 'plan.json' not in pins:
        pins = pins.get(run_id)
    require(type(pins) is dict and all(type(value) is str
            and SHA.fullmatch(value) for value in pins.values()),
            'pinned recovery source SHA invalid')
    folder = root / RUNS_REL / run_id
    require(folder.is_dir() and not folder.is_symlink()
            and not (folder / 'receipt.json').exists(),
            'original blocked run must remain unsealed')
    plan_raw, plan = CORE['read'](folder / 'plan.json')
    status_raw, status = CORE['read'](folder / 'status.json')
    require(sha(plan_raw) == pins.get('plan.json')
            and sha(status_raw) == pins.get('status.json'),
            'blocked plan or status differs from pinned bytes')
    seed_sha, roots = (source_loader or load_sources)(root)
    gate = checked_gate((probe_loader or load_gate)(
        root, plan['gate']['probe100RunId'],
        plan['gate']['probe101RunId']),
        plan['gate']['probe100RunId'], plan['gate']['probe101RunId'])
    by_code = {item['areaCode']: item for item in roots}
    selected = plan.get('selectedPages')
    completed = status.get('completedPages')
    observed = status.get('observedPages')
    require(plan.get('schemaVersion') == status.get('schemaVersion') == 1
            and plan.get('kind') == 'mca-province-root-raw-run-plan'
            and plan.get('runId') == status.get('runId') == run_id
            and plan.get('sourceSeedSha256') == seed_sha
            and plan.get('gate') == gate
            and plan.get('maxPages') == 10
            and plan.get('maxRequests') == 20
            and type(selected) is list and len(selected) == 10
            and type(completed) is list and len(completed) == expected_pages
            and type(observed) is list and len(observed) == expected_pages
            and status.get('phase') == 'blocked'
            and status.get('errorType') == 'RuntimeProbeError'
            and status.get('requestsThisRun') == expected_slots
            and completed == [page_key(item['areaCode'], item['pageNumber'])
                              for item in selected[:expected_pages]]
            and all(plan.get(flag) is False and status.get(flag) is False
                    for flag in FLAGS),
            'exact blocked province run contract differs')
    if run_id == RECOVERY_ID_0010:
        require(status.get('probeStage') == 'processes'
                and status.get('probeReason') == 'collector_process_present',
                'second blocked province probe reason differs')
    selected_keys = []
    for task in selected:
        code, page = task['areaCode'], task['pageNumber']
        require(code in by_code and type(page) is int
                and 2 <= page <= MAX_ROOT_PAGES
                and task.get('firstPageSha256')
                    == by_code[code]['firstPageFileSha256'],
                'blocked province selected task outside verified root scope')
        selected_keys.append((code, page))
    require(len(set(selected_keys)) == 10,
            'blocked province selected pages duplicate')
    start = CORE['moment'](status['startedAtUtc'])
    end = CORE['moment'](status['endedAtUtc'])
    require(start < end, 'blocked province run time window invalid')
    files = {'plan.json': sha(plan_raw), 'status.json': sha(status_raw)}
    request_times = []
    for task, value in zip(selected[:expected_pages], observed):
        code, page = task['areaCode'], task['pageNumber']
        relative = page_rel(code, page)
        raw, wrapper = CORE['read'](folder / relative)
        require(sha(raw) == pins.get(relative),
                'blocked province original page differs from pinned bytes')
        require(inspect_response(wrapper, code, page,
                                 by_code[code]['reportedTotal']) == value,
                'blocked province page status differs from original response')
        requested = CORE['moment'](wrapper['requestedAtUtc'])
        fetched = CORE['moment'](wrapper['fetchedAtUtc'])
        require(start <= requested <= fetched <= end,
                'blocked province page time outside run window')
        request_times.append(requested)
        files[relative] = sha(raw)
    expected_files = set(files)
    actual_files = {item.relative_to(folder).as_posix()
                    for item in folder.rglob('*') if item.is_file()}
    require(actual_files == expected_files
            and set(pins) == expected_files | {'ledgerSnapshotSha256'},
            'blocked province original file inventory differs')
    snapshot = root / recovery_rel(run_id) / 'ledger-snapshot.json'
    ledger_raw, ledger = CORE['read'](snapshot)
    require(sha(ledger_raw) == pins['ledgerSnapshotSha256']
            and ledger.get('schemaVersion') == 1
            and ledger.get('windowSeconds') == 3600
            and ledger.get('limit') == 60
            and type(ledger.get('requestStartedAtUtc')) is list,
            'frozen shared request ledger differs')
    slots = [CORE['moment'](item) for item in ledger['requestStartedAtUtc']]
    require(slots == sorted(set(slots)),
            'frozen shared request ledger ordering differs')
    in_run = [item for item in slots if start <= item <= end]
    require(len(in_run) == expected_slots
            and all(0 <= (requested - slot).total_seconds() <= 1
                    for slot, requested in zip(in_run[1:], request_times)),
            'blocked province request slots do not match saved POSTs')
    return {'schemaVersion': 1,
            'kind': 'mca-province-root-runtime-probe-recovery-receipt',
            'runId': run_id, 'sourceSeedSha256': seed_sha,
            'gate': gate, 'filesSha256': files,
            'ledgerSnapshotSha256': sha(ledger_raw),
            'requestStartedAtUtc': [item.isoformat() for item in in_run],
            'requestsThisRun': expected_slots, 'completedPages': completed,
            'remainingPages': selected[expected_pages:],
            'originalProbeStage': status.get('probeStage'),
            'originalProbeReason': status.get('probeReason'), **FLAGS}


def verify_recovery(root=ROOT, *, run_id=RECOVERY_ID, source_loader=None,
                    probe_loader=None, pins=None):
    root = guard(root, replacements=(source_loader, probe_loader, pins))
    candidate = recovery_document(root, source_loader, probe_loader, pins,
                                  run_id=run_id)
    raw, receipt = CORE['read'](root / recovery_rel(run_id) / 'receipt.json')
    require(receipt == candidate,
            'province runtime-probe recovery receipt differs')
    return {'phase': 'verified', 'receiptSha256': sha(raw), **receipt}


def create_recovery(root=ROOT, *, run_id=RECOVERY_ID, source_loader=None,
                    probe_loader=None, pins=None):
    root = guard(root, replacements=(source_loader, probe_loader, pins))
    candidate = recovery_document(root, source_loader, probe_loader, pins,
                                  run_id=run_id)
    receipt_path = root / recovery_rel(run_id) / 'receipt.json'
    require(not receipt_path.exists(),
            'province runtime-probe recovery receipt already exists')
    CORE['write'](receipt_path, candidate)
    return verify_recovery(root, run_id=run_id, source_loader=source_loader,
                           probe_loader=probe_loader, pins=pins)


def run_batch(root=ROOT, *, run_id, gate_run_100, gate_run_101,
              max_pages=10, max_requests=20, source_loader=None,
              probe_loader=None, transport=None, limiter_factory=None,
              lockers=None, runtime_observer=None, capacity=None,
              recovery_pins=None):
    replacements = (source_loader, probe_loader, transport, limiter_factory,
                    lockers, runtime_observer, capacity)
    root = guard(root, run=True, replacements=replacements)
    require(root != ROOT or recovery_pins is None,
            'production province run cannot replace recovery pins')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(max_pages) is int and 1 <= max_pages <= 10
            and type(max_requests) is int and max_requests == 20
            and type(gate_run_100) is str and PROBE_ID.fullmatch(gate_run_100)
            and type(gate_run_101) is str and PROBE_ID.fullmatch(gate_run_101),
            'invalid bounded province batch settings')
    probe_failures = []
    quiet_runtime_with_retry(runtime_observer, probe_failures)
    active_locks = lockers or (FETCHER['exclusive_run_lock'],
                               CORE['INC']['CONTROLLER_LOCK'],
                               FETCHER['exclusive_run_lock'])
    stage, tree, site = active_locks
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        quiet_runtime_with_retry(runtime_observer, probe_failures)
        FETCHER['enforce_site_cooldown'](root)
        FIRST['require_hourly_ledger'](root)
        # Start the first-request pacing clock while offline source checks run.
        # No request slot is consumed until request_json calls limiter.wait().
        limiter = (limiter_factory or FETCHER['RateLimiter'])(
            60, 10, max_requests, root / 'hourly-request-budget.json')
        seed_sha, roots = (source_loader or load_sources)(root)
        gate = checked_gate((probe_loader or load_gate)(
            root, gate_run_100, gate_run_101), gate_run_100, gate_run_101)
        require(type(seed_sha) is str and SHA.fullmatch(seed_sha)
                and type(roots) is list and roots,
                'province source inventory invalid')
        observed = scan_runs(root, roots, seed_sha, gate,
                             source_loader=source_loader,
                             probe_loader=probe_loader,
                             recovery_pins=recovery_pins)
        probe_pages = {(HENAN, 100), (HENAN, 101)}
        selected = choose_pages(roots, observed, probe_pages, max_pages)
        previous_id = (f'{run_id[:-4]}{int(run_id[-4:]) - 1:04d}'
                       if int(run_id[-4:]) > 1 else None)
        previous = root / RUNS_REL / previous_id if previous_id else None
        if previous_id in RECOVERY_SPECS and previous.is_dir():
            _old_status_raw, old_status = CORE['read'](
                previous / 'status.json')
            if old_status.get('phase') == 'blocked':
                recovery = verify_recovery(
                    root, run_id=previous_id, source_loader=source_loader,
                    probe_loader=probe_loader, pins=recovery_pins)
                remaining = recovery['remainingPages']
                limit = min(max_pages, len(remaining))
                require(selected[:limit] == remaining[:limit]
                        and all((task['areaCode'], task['pageNumber'])
                                not in observed for task in remaining),
                        'recovered province remaining pages differ')
                selected = remaining[:limit]
        if not selected:
            return {'phase': 'idle', 'runId': run_id,
                    'observedPages': len(observed), **FLAGS}
        available = (capacity or CORE['capacity'])(root)
        if available < 2:
            return {'phase': 'waiting_capacity', 'runId': run_id,
                    'availableHourlySlots': available, **FLAGS}
        folder = CORE['safe'](root / RUNS_REL / run_id)
        folder.mkdir(parents=True, exist_ok=False)
        plan = {'schemaVersion': 1, 'kind': 'mca-province-root-raw-run-plan',
                'runId': run_id, 'sourceSeedSha256': seed_sha,
                'gate': gate, 'selectedPages': selected,
                'maxPages': max_pages, 'maxRequests': max_requests, **FLAGS}
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': now_utc(), 'endedAtUtc': None,
                  'completedPages': [], 'observedPages': [],
                  'requestsThisRun': 0, 'requestBudgetReached': False,
                   'errorType': None, 'probeFailures': probe_failures,
                   'probeStage': None, 'probeReason': None, **FLAGS}
        CORE['write'](folder / 'plan.json', plan)
        CORE['write'](folder / 'status.json', status)
        try:
            by_code = {item['areaCode']: item for item in roots}
            for task in selected:
                if (max_requests - limiter.requests_started < 2
                        or (capacity or CORE['capacity'])(root) < 2):
                    status['phase'] = 'yielded'
                    status['requestBudgetReached'] = True
                    break
                quiet_runtime_with_retry(runtime_observer, probe_failures)
                FETCHER['enforce_site_cooldown'](root)
                code, page = task['areaCode'], task['pageNumber']
                if transport is None:
                    wrapper = FETCHER['request_json'](
                        FETCHER['LIST_PATH'],
                        FETCHER['page_params'](page, code, True),
                        limiter, 30, 1, preserve_raw=True)
                else:
                    wrapper = transport(page, code, limiter)
                CORE['write'](folder / page_rel(code, page), wrapper)
                value = inspect_response(
                    wrapper, code, page, by_code[code]['reportedTotal'])
                status['completedPages'].append(page_key(code, page))
                status['observedPages'].append(value)
                status['requestsThisRun'] = limiter.requests_started
                FETCHER['save_json'](folder / 'status.json', status)
            if status['phase'] == 'running':
                status['phase'] = 'finished'
        except FETCHER['BudgetExhausted']:
            status['phase'] = 'yielded'
            status['requestBudgetReached'] = True
        except Exception as error:
            status['phase'] = 'blocked'
            status['errorType'] = type(error).__name__
            diagnostic = probe_diagnostic(error)
            status['probeStage'] = diagnostic['stage']
            status['probeReason'] = diagnostic['reason']
        status['endedAtUtc'] = now_utc()
        status['requestsThisRun'] = limiter.requests_started
        status['requestBudgetReached'] = (
            status['requestBudgetReached']
            or limiter.exhausted.is_set())
        if limiter.blocked.is_set():
            FETCHER['save_json'](root / 'rate-limit.json', {
                'reason': limiter.block_reason,
                'detectedAtUtc': now_utc(),
                'cooldownUntilUtc': limiter.cooldown_until_utc})
        FETCHER['save_json'](folder / 'status.json', status)
        if status['phase'] != 'blocked':
            CORE['write'](folder / 'receipt.json', {
                'schemaVersion': 1,
                'kind': 'mca-province-root-raw-run-receipt',
                'runId': run_id,
                'filesSha256': CORE['inventory'](folder), **FLAGS})
        return status


def sealed_child(folder, run_id, *, root=None, source_loader=None,
                 probe_loader=None, recovery_pins=None):
    require(folder.is_dir() and not folder.is_symlink(),
            'province scheduler child run missing')
    plan_raw, plan = CORE['read'](folder / 'plan.json')
    status_raw, status = CORE['read'](folder / 'status.json')
    if run_id in RECOVERY_SPECS and status.get('phase') == 'blocked':
        require(root is not None
                and folder == Path(root) / RUNS_REL / run_id,
                'recovered province scheduler child path differs')
        recovered = verify_recovery(
            root, run_id=run_id, source_loader=source_loader,
            probe_loader=probe_loader, pins=recovery_pins)
        require(recovered['completedPages'] == status['completedPages']
                and recovered['requestsThisRun'] == status['requestsThisRun'],
                'recovered province scheduler totals differ')
        return status
    _raw, receipt = CORE['read'](folder / 'receipt.json')
    selected = plan.get('selectedPages')
    completed = status.get('completedPages')
    hashes = receipt.get('filesSha256')
    require(plan.get('kind') == 'mca-province-root-raw-run-plan'
            and plan.get('runId') == status.get('runId')
            == receipt.get('runId') == run_id
            and plan.get('maxRequests') == 20
            and plan.get('maxPages') == 10
            and type(selected) is list and 1 <= len(selected) <= 10
            and type(completed) is list
            and status.get('phase') in ('finished', 'yielded')
            and status.get('errorType') is None
            and type(status.get('requestsThisRun')) is int
            and 0 <= status['requestsThisRun'] <= 20
            and receipt.get('kind') == 'mca-province-root-raw-run-receipt'
            and type(hashes) is dict
            and hashes.get('plan.json') == sha(plan_raw)
            and hashes.get('status.json') == sha(status_raw)
            and all(plan.get(key) is False and status.get(key) is False
                    and receipt.get(key) is False for key in FLAGS),
            'province scheduler child unsealed or contract differs')
    return status


def resume_state(root, prefix, max_batches, *, source_loader=None,
                 probe_loader=None, recovery_pins=None):
    runs = Path(root) / RUNS_REL
    indexed = {}
    for folder in runs.glob(prefix + '-*'):
        match = re.fullmatch(re.escape(prefix) + r'-([0-9]{4})', folder.name)
        require(match is not None and folder.is_dir()
                and not folder.is_symlink(),
                'unknown province scheduler child entry')
        indexed[int(match.group(1))] = folder
    require(not indexed or sorted(indexed) == list(range(1, max(indexed) + 1)),
            'province scheduler batch sequence has a gap')
    require(len(indexed) <= max_batches,
            'province scheduler batches exceed configured ceiling')
    totals = {'nextBatch': len(indexed) + 1,
              'completedBatches': len(indexed), 'newPages': 0,
              'requestSlots': 0, **FLAGS}
    for number in sorted(indexed):
        run_id = f'{prefix}-{number:04d}'
        status = sealed_child(
            indexed[number], run_id, root=root,
            source_loader=source_loader, probe_loader=probe_loader,
            recovery_pins=recovery_pins)
        totals['newPages'] += len(status['completedPages'])
        totals['requestSlots'] += status['requestsThisRun']
    return totals


def check(root=ROOT, *, gate_run_100, gate_run_101, prefix,
          max_batches=9999, source_loader=None, probe_loader=None,
           capacity=None, recovery_pins=None):
    root = guard(root, replacements=(source_loader, probe_loader, capacity,
                                     recovery_pins))
    require(type(prefix) is str and PREFIX.fullmatch(prefix),
            'invalid province scheduler prefix')
    seed_sha, roots = (source_loader or load_sources)(root)
    gate = checked_gate((probe_loader or load_gate)(
        root, gate_run_100, gate_run_101), gate_run_100, gate_run_101)
    observed = scan_runs(root, roots, seed_sha, gate,
                         source_loader=source_loader,
                         probe_loader=probe_loader,
                         recovery_pins=recovery_pins)
    pending = 0
    for item in roots:
        code = item['areaCode']
        observed_totals = [value['reportedTotal'] for (area, _page), value
                           in observed.items() if area == code]
        target = math.ceil(max([item['reportedTotal'], *observed_totals]) / 10)
        pending += sum((code, page) not in observed
                       and [code, page] not in gate['knownPages']
                       for page in range(2, target + 1))
    result = {'phase': 'ready', 'rootCount': len(roots),
              'sourceSeedSha256': seed_sha,
              'observedRootFollowupPages': len(observed),
              'probePagesReferenced': len(gate['knownPages']),
              'pendingRootFollowupPages': pending,
              'availableHourlySlots': (capacity or CORE['capacity'])(root),
              **resume_state(root, prefix, max_batches,
                             source_loader=source_loader,
                             probe_loader=probe_loader,
                             recovery_pins=recovery_pins), **FLAGS}
    return result


def run_controller(root=ROOT, *, prefix, gate_run_100, gate_run_101,
                   max_batches=1, max_idle_seconds=3600, batch=None,
                   capacity=None, locker=None, sleeper=None):
    replacements = (batch, capacity, locker, sleeper)
    root = guard(root, run=True, replacements=replacements)
    require(type(prefix) is str and PREFIX.fullmatch(prefix)
            and type(max_batches) is int and 1 <= max_batches <= 9999
            and type(max_idle_seconds) is int
            and 0 <= max_idle_seconds <= 86400,
            'invalid province scheduler settings')
    batch = batch or run_batch
    capacity = capacity or CORE['capacity']
    locker = locker or TREE['controller_lock']
    sleeper = sleeper or time.sleep
    auto = root / AUTO_REL
    auto.mkdir(parents=True, exist_ok=True)
    stop = auto / (prefix + '.stop')
    with locker(auto):
        totals = resume_state(root, prefix, max_batches)
        idle_wait = 0
        while totals['completedBatches'] < max_batches:
            if stop.exists():
                return {'phase': 'stopped', **totals}
            available = capacity(root)
            require(type(available) is int and 0 <= available <= 60,
                    'province shared site capacity differs')
            if available < 2:
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
                continue
            run_id = f'{prefix}-{totals["nextBatch"]:04d}'
            result = batch(root, run_id=run_id,
                           gate_run_100=gate_run_100,
                           gate_run_101=gate_run_101,
                           max_pages=10, max_requests=20)
            require(type(result) is dict and result.get('runId') == run_id
                    and all(result.get(flag) is False for flag in FLAGS),
                    'province child result contract differs')
            phase = result.get('phase')
            if phase == 'idle':
                return {'phase': 'observed_scope_exhausted', **totals}
            if phase == 'waiting_capacity':
                if idle_wait >= max_idle_seconds:
                    return {'phase': 'waiting_capacity', **totals}
                duration = min(30, max_idle_seconds - idle_wait)
                sleeper(duration)
                idle_wait += duration
                continue
            if phase not in ('finished', 'yielded'):
                return {'phase': 'blocked',
                        'errorType': result.get('errorType'), **totals}
            sealed = sealed_child(root / RUNS_REL / run_id, run_id)
            require(sealed == result,
                    'province child result differs from sealed status')
            totals['completedBatches'] += 1
            totals['nextBatch'] += 1
            totals['newPages'] += len(sealed['completedPages'])
            totals['requestSlots'] += sealed['requestsThisRun']
            idle_wait = 0
            if root == ROOT:
                print(json.dumps({'phase': phase, 'runId': run_id,
                                  'newPages': len(sealed['completedPages']),
                                  'requestSlots': sealed['requestsThisRun'],
                                  'completedBatches': totals['completedBatches']},
                                 ensure_ascii=False), flush=True)
        return {'phase': 'batch_limit_reached', **totals}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    action.add_argument('--attest-recovery', action='store_true')
    parser.add_argument('--recovery-run-id')
    parser.add_argument('--batch-prefix')
    parser.add_argument('--gate-run-100')
    parser.add_argument('--gate-run-101')
    parser.add_argument('--max-batches', type=int)
    parser.add_argument('--max-idle-seconds', type=int, default=3600)
    args = parser.parse_args(argv)
    try:
        if args.attest_recovery:
            require(args.batch_prefix is None
                    and args.gate_run_100 is None
                    and args.gate_run_101 is None
                    and args.max_batches is None,
                    '--attest-recovery does not accept scheduler settings')
            run_id = args.recovery_run_id or RECOVERY_ID
            path = ROOT / recovery_rel(run_id) / 'receipt.json'
            result = (verify_recovery(run_id=run_id) if path.exists()
                      else create_recovery(run_id=run_id))
            print(json.dumps(result, ensure_ascii=False, sort_keys=True),
                  flush=True)
            return 0
        require(args.recovery_run_id is None,
                '--recovery-run-id only applies to --attest-recovery')
        require(type(args.batch_prefix) is str
                and PREFIX.fullmatch(args.batch_prefix),
                'invalid province scheduler prefix')
        require(type(args.gate_run_100) is str
                and PROBE_ID.fullmatch(args.gate_run_100)
                and type(args.gate_run_101) is str
                and PROBE_ID.fullmatch(args.gate_run_101),
                'invalid province gate run IDs')
        if args.check:
            require(args.max_batches is None,
                    '--check does not accept a batch ceiling')
            result = check(gate_run_100=args.gate_run_100,
                           gate_run_101=args.gate_run_101,
                           prefix=args.batch_prefix,
                           max_batches=9999)
        else:
            require(args.max_batches is not None,
                    '--run requires an explicit --max-batches')
            result = run_controller(
                prefix=args.batch_prefix,
                gate_run_100=args.gate_run_100,
                gate_run_101=args.gate_run_101,
                max_batches=args.max_batches,
                max_idle_seconds=args.max_idle_seconds)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True),
              flush=True)
        return (0 if result['phase'] in ('ready', 'batch_limit_reached',
                                         'observed_scope_exhausted') else
                3 if result['phase'] in ('waiting_capacity', 'stopped') else 2)
    except (RuntimeError, ValueError, OSError) as error:
        diagnostic = probe_diagnostic(error)
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__,
                          'probeStage': diagnostic['stage'],
                          'probeReason': diagnostic['reason'], **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
