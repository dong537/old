"""Probe frozen unencoded MCA area candidates, without promoting query seeds.

--check/--verify-run/--sync/--verify-sync are offline. Only --run contacts MCA.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
DEFAULT_TARGET = Path('C:/Users/Lenovo/Desktop/search/newdata/mca-uncoded-area-code-probe-v1')
RUNS_REL = Path('uncoded-area-code-probe-v1/runs')
CANDIDATE_REL = Path('research/uncoded-area-code-candidates-20261120.json')
FROZEN_SHA = '29d9c48e23c32aabe85dbf234eafb2ca11f1d491f1337141057b692181bde02e'
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                      run_name='mca_uncoded_area_verifier')
CORE = AREA['CORE']
FETCHER = AREA['FETCHER']
FIRST = AREA['FIRST']
MIRROR = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'),
                        run_name='mca_uncoded_area_mirror')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}\Z')
CODE = re.compile(r'[0-9]{12}\Z')
NODE_CODE = re.compile(r'([0-9a-fA-F]{32}):([0-9]{12})\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
SCOPE = 'private-uncoded-mca-area-probe-one-page-evidence-not-query-seeds'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_file(root, relative):
    """Resolve only an ordinary JSON path beneath the private evidence root."""
    require(type(relative) is str and chr(92) not in relative and ':' not in relative,
            'source evidence path invalid')
    parts = PurePosixPath(relative).parts
    require(parts and all(part not in ('.', '..') for part in parts)
            and PurePosixPath(relative).as_posix() == relative
            and relative.endswith('.json'), 'source evidence path invalid')
    path = Path(root).joinpath(*parts)
    CORE['safe'](path)
    require(Path(root).resolve() in path.resolve().parents,
            'source evidence path outside private root')
    return path


def guard(root, expected_candidate_sha=None, *, running=False, replacements=()):
    root = Path(root).resolve()
    CORE['safe'](root)
    if root == ROOT:
        require(expected_candidate_sha in (None, FROZEN_SHA)
                and all(value is None for value in replacements),
                'production probe cannot replace frozen evidence or safety dependencies')
        expected_candidate_sha = FROZEN_SHA
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and type(expected_candidate_sha) is str
                and SHA.fullmatch(expected_candidate_sha),
                'test probe requires temporary root and pinned candidate SHA')
        if running:
            require(all(value is not None for value in replacements),
                    'temporary run requires fake transport and safety dependencies')
    return root, expected_candidate_sha


def raw_wrapper(wrapper, expected_sha):
    try:
        raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
        parsed = json.loads(raw)
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError('source raw evidence invalid') from error
    require(digest(raw) == expected_sha == wrapper.get('responseSha256')
            and parsed == wrapper.get('response'), 'source raw evidence SHA differs')
    return parsed


def contains_node(value, node):
    if isinstance(value, dict):
        if value.get('id') == node['id'] and value.get('code') == node['code']:
            return True
        return any(contains_node(child, node) for child in value.values())
    if isinstance(value, list):
        return any(contains_node(child, node) for child in value)
    return False


def evidence(root, node):
    tree_path = source_file(root, node['sourceResponsePath'])
    _raw, tree_wrapper = CORE['read'](tree_path)
    require(contains_node(raw_wrapper(tree_wrapper, node['sourceResponseSha256']),
                          node['rawNode']), 'candidate node absent from source tree response')
    code = node['rawCodeSuffix']
    count = 0
    for page in node['observedListRows']['pages']:
        path = source_file(root, page['sourcePagePath'])
        _raw, wrapper = CORE['read'](path, page['sourceFileSha256'])
        require(raw_wrapper(wrapper, page['responseSha256']) == wrapper['response']
                and wrapper['fetchedAtUtc'] == page['fetchedAtUtc'],
                'candidate page source evidence differs')
        data = AREA['verify_wrapper'](wrapper, page['pageNumber'],
                                      page['requestAreaCode'])
        hits = sum(row.get('areaCode') == code for row in data['records'])
        require(hits == page['rowCount'] and hits > 0,
                'candidate list row evidence differs')
        count += hits
    require(count == node['observedListRows']['rowCount'],
            'candidate aggregate row count differs')


def load_candidates(root, expected_candidate_sha):
    candidate_path = root / CANDIDATE_REL
    _raw, doc = CORE['read'](candidate_path, expected_candidate_sha)
    require(doc.get('schemaVersion') == 1
            and doc.get('kind') == 'mca-uncoded-area-code-candidates'
            and doc.get('candidateCodeStatus') == 'unverified_raw_code_suffix_not_query_seed'
            and all(doc.get(key) is False for key in FLAGS),
            'candidate document identity or scope differs')
    seed_path = source_file(root, doc['sourceSeedPath'])
    tree_path = source_file(root, doc['sourceTreeManifestPath'])
    _seed_raw, seed_doc = CORE['read'](seed_path, doc['sourceSeedSha256'])
    CORE['read'](tree_path, doc['sourceTreeManifestSha256'])
    seeds = seed_doc.get('seeds')
    require(type(seeds) is list and seed_doc.get('seedCount') == len(seeds)
            and all(type(item.get('sbcode')) is str
                    and CODE.fullmatch(item['sbcode']) for item in seeds),
            'official query seed schema differs')
    seeded = {item['sbcode'] for item in seeds}
    require(len(seeded) == len(seeds)
            and doc['counts']['queryableSeeds'] == len(seeds),
            'official query seed inventory differs')
    nodes = doc.get('uncodedNodes')
    require(type(nodes) is list and doc['counts']['uncodedNodes'] == len(nodes),
            'candidate node inventory differs')
    if root == ROOT:
        require(len(seeds) == 3289 and len(nodes) == 435,
                'frozen official candidate coverage differs')
    codes = set()
    eligible, conflicts = [], []
    held = 0
    for node in nodes:
        code = node.get('rawCodeSuffix')
        raw = node.get('rawNode')
        match = NODE_CODE.fullmatch(raw.get('code', '')) if type(raw) is dict else None
        require(match is not None and match.group(1) == node.get('sourceNodeId')
                == raw.get('id') and match.group(2) == code
                and code not in codes, 'candidate raw node code differs')
        codes.add(code)
        rows = node.get('observedListRows')
        require(type(rows) is dict and type(rows.get('rowCount')) is int
                and rows['rowCount'] >= 0 and type(rows.get('pages')) is list,
                'candidate row evidence invalid')
        if code in seeded or node.get('seedCodeConflict') is not None:
            require(code in seeded and node.get('seedCodeConflict', {}).get('sbcode') == code,
                    'candidate seed conflict evidence differs')
            conflicts.append(code)
        elif rows['rowCount'] > 0:
            require(rows['pages'], 'candidate has row count without source page')
            evidence(root, node)
            eligible.append(node)
        else:
            require(not rows['pages'], 'candidate has pages without row evidence')
            held += 1
    unmatched = doc.get('unmatchedListAreaCodes')
    require(type(unmatched) is list
            and all(type(row.get('rawAreaCode')) is str
                    and CODE.fullmatch(row['rawAreaCode'])
                    and row['rawAreaCode'] not in codes for row in unmatched),
            'unmatched row code evidence differs')
    return {'candidateSha256': expected_candidate_sha,
            'sourceSeedSha256': doc['sourceSeedSha256'],
            'eligible': sorted(eligible, key=lambda item: item['rawCodeSuffix']),
            'conflicts': sorted(conflicts), 'heldNoRowEvidence': held,
            'unmatchedRowCodes': len(unmatched)}


def run_folder(root, run_id):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'probe run ID invalid')
    return CORE['safe'](root / RUNS_REL / run_id)


def page_result(wrapper, code):
    data = AREA['verify_wrapper'](wrapper, 1, code)
    hits = sum(row.get('areaCode') == code for row in data['records'])
    return {'areaCode': code, 'reportedTotal': data['total'],
            'observedRows': len(data['records']), 'matchingAreaCodeRows': hits,
            'verification': 'matching-list-row' if hits else 'unresolved'}


def inspect_runs(root, plan):
    runs = root / RUNS_REL
    if not runs.exists():
        return []
    require(runs.is_dir() and not runs.is_symlink(), 'probe run root invalid')
    eligible = {node['rawCodeSuffix'] for node in plan['eligible']}
    seen = set()
    reports = []
    for folder in sorted(runs.iterdir()):
        require(folder.is_dir() and not folder.is_symlink()
                and RUN_ID.fullmatch(folder.name), 'probe run folder invalid')
        _raw, selection = CORE['read'](folder / 'plan.json')
        _raw, status = CORE['read'](folder / 'status.json')
        receipt_path = folder / 'receipt.json'
        require(receipt_path.is_file(), 'unsealed probe run blocks continuation')
        _raw, receipt = CORE['read'](receipt_path)
        selected = selection.get('selectedCodes')
        completed = status.get('completedCodes')
        results = status.get('results')
        require(selection.get('kind') == 'mca-uncoded-area-probe-plan'
                and selection.get('runId') == status.get('runId') == folder.name
                and selection.get('sourceCandidateSha256') == plan['candidateSha256']
                and type(selected) is list and 1 <= len(selected) <= 8
                and all(code in eligible for code in selected)
                and len(set(selected)) == len(selected)
                and not seen.intersection(completed)
                and type(completed) is list and completed == selected[:len(completed)]
                and type(results) is list and len(results) == len(completed)
                and status.get('phase') in ('finished', 'yielded')
                and status.get('error') is None
                and (status['phase'] != 'finished' or completed == selected)
                and type(selection.get('maxCodes')) is int
                and 1 <= selection['maxCodes'] <= 8
                and len(selected) <= selection['maxCodes']
                and type(selection.get('maxRequests')) is int
                and 2 <= selection['maxRequests'] <= 60
                and type(status.get('requestsThisRun')) is int
                and 0 <= status['requestsThisRun'] <= selection['maxRequests']
                and all(selection.get(key) is False and status.get(key) is False
                        and receipt.get(key) is False for key in FLAGS),
                'probe run blocked or plan/status differs')
        seen.update(completed)
        expected_files = {'plan.json', 'status.json'}
        used_slots = 0
        for code, expected_result in zip(completed, results):
            item = folder / 'items' / code
            paths = {name: item / name for name in
                     ('source.json', 'page.json', 'ledger-before.json', 'ledger-after.json')}
            expected_files.update(f'items/{code}/{name}' for name in paths)
            _raw, binding = CORE['read'](paths['source.json'])
            node = next(node for node in plan['eligible']
                        if node['rawCodeSuffix'] == code)
            require(binding == {'sourceCandidateSha256': plan['candidateSha256'],
                    'sourceNodeId': node['sourceNodeId'],
                    'sourceResponsePath': node['sourceResponsePath'],
                    'sourceResponseSha256': node['sourceResponseSha256'],
                    'observedListRows': node['observedListRows']},
                    'probe item source binding differs')
            _raw, wrapper = CORE['read'](paths['page.json'])
            require(page_result(wrapper, code) == expected_result,
                    'probe result differs from saved original response')
            _raw, before = CORE['read'](paths['ledger-before.json'])
            _raw, after = CORE['read'](paths['ledger-after.json'])
            before_slots = CORE['slots'](before)
            after_slots = CORE['slots'](after)
            delta = set(after_slots) - set(before_slots)
            require(1 <= len(delta) <= selection['maxRequests']
                    and all(value <= CORE['now']() for value in delta),
                    'probe item ledger transition differs')
            used_slots += len(delta)
        require(used_slots == status['requestsThisRun']
                and receipt.get('kind') == 'mca-uncoded-area-probe-run-receipt'
                and receipt.get('runId') == folder.name
                and set(CORE['inventory'](folder)) == expected_files
                and receipt.get('filesSha256') == CORE['inventory'](folder),
                'probe receipt or file inventory differs')
        reports.append({'runId': folder.name, 'phase': status['phase'],
                        'observedCodes': completed, 'results': results,
                        'fileSha256': CORE['inventory'](folder)})
    return reports


def check(root=ROOT, *, expected_candidate_sha=None):
    root, expected = guard(root, expected_candidate_sha)
    plan = load_candidates(root, expected)
    reports = inspect_runs(root, plan)
    observed = [code for report in reports for code in report['observedCodes']]
    eligible = [node['rawCodeSuffix'] for node in plan['eligible']]
    return {'phase': 'ready', 'candidateSha256': expected,
            'eligibleCodes': eligible, 'heldConflictCodes': plan['conflicts'],
            'heldNoRowEvidence': plan['heldNoRowEvidence'],
            'unmatchedRowCodes': plan['unmatchedRowCodes'],
            'observedCodes': observed,
            'pendingCodes': [code for code in eligible if code not in observed],
            **FLAGS}


def verify_run(root, run_id, *, expected_candidate_sha=None):
    root, expected = guard(root, expected_candidate_sha)
    plan = load_candidates(root, expected)
    report = next((item for item in inspect_runs(root, plan)
                   if item['runId'] == run_id), None)
    require(report is not None, 'sealed probe run missing')
    return {'runId': run_id, 'observedCodes': report['observedCodes'],
            'matchingRowCodes': [item['areaCode'] for item in report['results']
                                 if item['verification'] == 'matching-list-row'],
            'verified': True, **FLAGS}


def run_batch(root=ROOT, *, run_id, max_codes=2, max_requests=4,
              expected_candidate_sha=None, transport=None,
              limiter_factory=None, lockers=None, runtime_observer=None):
    root, expected = guard(root, expected_candidate_sha, running=True,
                           replacements=(transport, limiter_factory, lockers,
                                         runtime_observer))
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(max_codes) is int and 1 <= max_codes <= 8
            and type(max_requests) is int and 2 <= max_requests <= 60,
            'probe run bounds invalid')
    CORE['quiet_runtime'](runtime_observer)
    active_locks = lockers or (FETCHER['exclusive_run_lock'],
                               CORE['INC']['CONTROLLER_LOCK'],
                               FETCHER['exclusive_run_lock'])
    stage, tree, site = active_locks
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        CORE['quiet_runtime'](runtime_observer)
        plan = load_candidates(root, expected)
        reports = inspect_runs(root, plan)
        observed = {code for report in reports for code in report['observedCodes']}
        FETCHER['enforce_site_cooldown'](root)
        FIRST['require_hourly_ledger'](root)
        pending = [node for node in plan['eligible']
                   if node['rawCodeSuffix'] not in observed]
        selected = pending[:max_codes]
        if not selected:
            return {'phase': 'idle', 'runId': run_id, 'observedCodes': [], **FLAGS}
        if CORE['capacity'](root) < 2:
            return {'phase': 'waiting_capacity', 'runId': run_id,
                    'observedCodes': [], **FLAGS}
        folder = run_folder(root, run_id)
        folder.mkdir(parents=True, exist_ok=False)
        selected_codes = [node['rawCodeSuffix'] for node in selected]
        CORE['write'](folder / 'plan.json', {
            'schemaVersion': 1, 'kind': 'mca-uncoded-area-probe-plan',
            'runId': run_id, 'selectedCodes': selected_codes,
            'sourceCandidateSha256': expected, 'maxCodes': max_codes,
            'maxRequests': max_requests, **FLAGS})
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': datetime.now(timezone.utc).isoformat(),
                  'endedAtUtc': None, 'completedCodes': [], 'results': [],
                  'requestsThisRun': 0, 'error': None, **FLAGS}
        CORE['write'](folder / 'status.json', status)
        limiter = None
        active_item = None
        try:
            limiter = (limiter_factory or FETCHER['RateLimiter'])(
                60, 10, max_requests, root / 'hourly-request-budget.json')
            for node in selected:
                if (max_requests - limiter.requests_started < 2
                        or CORE['capacity'](root) < 2):
                    status['phase'] = 'yielded'
                    break
                CORE['quiet_runtime'](runtime_observer)
                FETCHER['enforce_site_cooldown'](root)
                require(load_candidates(root, expected) == plan,
                        'frozen candidate evidence changed before request')
                code = node['rawCodeSuffix']
                active_item = folder / 'items' / code
                active_item.mkdir(parents=True, exist_ok=False)
                CORE['write'](active_item / 'source.json', {
                    'sourceCandidateSha256': expected,
                    'sourceNodeId': node['sourceNodeId'],
                    'sourceResponsePath': node['sourceResponsePath'],
                    'sourceResponseSha256': node['sourceResponseSha256'],
                    'observedListRows': node['observedListRows']})
                before_raw, _before = CORE['read'](root / 'hourly-request-budget.json')
                CORE['write_raw'](active_item / 'ledger-before.json', before_raw)
                if transport is None:
                    wrapper = FETCHER['request_json'](
                        FETCHER['LIST_PATH'], FETCHER['page_params'](1, code, True),
                        limiter, 30, 1, preserve_raw=True)
                else:
                    wrapper = transport(code, limiter)
                CORE['write'](active_item / 'page.json', wrapper)
                result = page_result(wrapper, code)
                require(load_candidates(root, expected) == plan,
                        'frozen candidate evidence changed after request')
                after_raw, _after = CORE['read'](root / 'hourly-request-budget.json')
                CORE['write_raw'](active_item / 'ledger-after.json', after_raw)
                status['completedCodes'].append(code)
                status['results'].append(result)
                status['requestsThisRun'] = limiter.requests_started
                FETCHER['save_json'](folder / 'status.json', status)
                active_item = None
            if status['phase'] == 'running':
                status['phase'] = 'finished'
        except Exception as error:
            status['phase'] = 'blocked'
            status['error'] = f'{type(error).__name__}: {error}'
            if limiter is not None and 'HTTP 403' in str(error) and not limiter.blocked.is_set():
                limiter.trip('HTTP 403; probe stopped')
            if active_item is not None and (active_item / 'ledger-before.json').exists():
                try:
                    after_raw, _after = CORE['read'](root / 'hourly-request-budget.json')
                    if not (active_item / 'ledger-after.json').exists():
                        CORE['write_raw'](active_item / 'ledger-after.json', after_raw)
                except Exception as auxiliary:
                    status['error'] += (f'; ledger-after freeze failed: '
                                        f'{type(auxiliary).__name__}: {auxiliary}')
        status['endedAtUtc'] = datetime.now(timezone.utc).isoformat()
        status['requestsThisRun'] = limiter.requests_started if limiter else 0
        if limiter is not None and limiter.blocked.is_set():
            FETCHER['save_json'](root / 'rate-limit.json', {
                'reason': limiter.block_reason,
                'detectedAtUtc': datetime.now(timezone.utc).isoformat(),
                'cooldownUntilUtc': limiter.cooldown_until_utc})
        FETCHER['save_json'](folder / 'status.json', status)
        if status['phase'] != 'blocked':
            CORE['write'](folder / 'receipt.json', {
                'schemaVersion': 1, 'kind': 'mca-uncoded-area-probe-run-receipt',
                'runId': run_id, 'filesSha256': CORE['inventory'](folder), **FLAGS})
            inspect_runs(root, plan)
        return status


def mirror_guard(root, target, expected_candidate_sha):
    root, expected = guard(root, expected_candidate_sha)
    target = Path(target).resolve()
    CORE['safe'](target)
    require(root != target and root not in target.parents and target not in root.parents,
            'probe source and sidecar must be separate')
    if root == ROOT:
        require(target == DEFAULT_TARGET.resolve(),
                'production probe sidecar target cannot be replaced')
    else:
        require(Path(tempfile.gettempdir()).resolve() in target.parents,
                'temporary probe sidecar must remain temporary')
    return root, target, expected


def mirror_rows(root, target, reports):
    rows = []
    added = 0
    for report in reports:
        folder = run_folder(root, report['runId'])
        paths = sorted((*report['fileSha256'], 'receipt.json'))
        for relative in paths:
            path = source_file(folder, relative)
            raw = MIRROR['stable_read'](path)
            expected = digest(raw)
            blob = Path('objects') / expected[:2] / f'{expected}.json'
            added += MIRROR['put_immutable'](target / blob, raw)
            rows.append({'sourceRelativePath': f'{report["runId"]}/{relative}',
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(raw)})
    return sorted(rows, key=lambda row: row['sourceRelativePath']), added


def verify_rows(root, target, rows):
    require(type(rows) is list and rows, 'probe mirror snapshot rows invalid')
    seen = set()
    for row in rows:
        relative = row.get('sourceRelativePath')
        require(type(relative) is str and '/' in relative
                and relative not in seen, 'probe mirror row identity invalid')
        seen.add(relative)
        run_id, path = relative.split('/', 1)
        original = source_file(run_folder(root, run_id), path)
        expected = row.get('sha256')
        require(type(expected) is str and SHA.fullmatch(expected)
                and row.get('objectRelativePath')
                    == (Path('objects') / expected[:2] / f'{expected}.json').as_posix(),
                'probe mirror object identity invalid')
        raw = MIRROR['stable_read'](original)
        copied = MIRROR['stable_read'](target / row['objectRelativePath'])
        require(type(row.get('bytes')) is int and len(raw) == row['bytes']
                and digest(raw) == expected and copied == raw,
                'probe mirror source or object SHA differs')


def sync(root=ROOT, target=DEFAULT_TARGET, *, expected_candidate_sha=None):
    root, target, expected = mirror_guard(root, target, expected_candidate_sha)
    plan = load_candidates(root, expected)
    reports = inspect_runs(root, plan)
    require(reports and any(report['observedCodes'] for report in reports),
            'no sealed probe observations to mirror')
    target.mkdir(parents=True, exist_ok=True)
    prior = MIRROR['load_latest'](target)
    require(prior is None or (prior.get('sourceRoot') == str(root)
            and prior.get('scope') == SCOPE), 'probe sidecar belongs to another source')
    rows, added = mirror_rows(root, target, reports)
    require(inspect_runs(root, plan) == reports,
            'sealed probe source changed during mirror')
    verify_rows(root, target, rows)
    count = sum(len(report['observedCodes']) for report in reports)
    if prior and prior.get('files') == rows and prior.get('sealedRuns') == len(reports):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'sealedRuns': len(reports), 'observedCodes': count, 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': SCOPE, 'sourceRoot': str(root),
                'sourceCandidateSha256': expected,
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'sealedRuns': len(reports), 'observedCodes': count,
                'files': rows, **FLAGS}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snap_sha = digest(payload)
    MIRROR['put_immutable'](target / 'snapshots' / f'{snap_sha}.json', payload)
    MIRROR['replace_pointer'](target, snap_sha)
    return {'unchanged': False, 'snapshotSha256': snap_sha,
            'sealedRuns': len(reports), 'observedCodes': count, 'newObjects': added}


def verify_sync(root=ROOT, target=DEFAULT_TARGET, *, expected_candidate_sha=None):
    root, target, expected = mirror_guard(root, target, expected_candidate_sha)
    plan = load_candidates(root, expected)
    reports = inspect_runs(root, plan)
    snapshot = MIRROR['load_latest'](target)
    require(snapshot is not None and snapshot.get('scope') == SCOPE
            and snapshot.get('sourceRoot') == str(root)
            and snapshot.get('sourceCandidateSha256') == expected
            and all(snapshot.get(key) is False for key in FLAGS)
            and snapshot.get('sealedRuns') == len(reports)
            and snapshot.get('observedCodes')
                == sum(len(report['observedCodes']) for report in reports),
            'probe sidecar snapshot stale or invalid')
    expected_paths = {f'{report["runId"]}/{name}'
                      for report in reports
                      for name in (*report['fileSha256'], 'receipt.json')}
    require(expected_paths == {row['sourceRelativePath'] for row in snapshot['files']},
            'probe sidecar file inventory differs')
    verify_rows(root, target, snapshot['files'])
    return {'verified': True, 'snapshotSha256': snapshot['snapshotSha256'],
            'sealedRuns': len(reports), 'observedCodes': snapshot['observedCodes'],
            **FLAGS}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run', action='store_true')
    action.add_argument('--sync', action='store_true')
    action.add_argument('--verify-sync', action='store_true')
    parser.add_argument('--run-id')
    parser.add_argument('--max-codes', type=int, default=2)
    parser.add_argument('--max-requests', type=int, default=4)
    args = parser.parse_args(argv)
    try:
        require((args.run or args.verify_run) == (args.run_id is not None)
                and (args.run or (args.max_codes == 2 and args.max_requests == 4)),
                'probe action arguments invalid')
        if args.run:
            result = run_batch(run_id=args.run_id, max_codes=args.max_codes,
                               max_requests=args.max_requests)
        elif args.verify_run:
            result = verify_run(ROOT, args.run_id)
        elif args.sync:
            result = sync()
        elif args.verify_sync:
            result = verify_sync()
        else:
            result = check()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result.get('phase') == 'blocked' else 3 if result.get('phase') in (
            'yielded', 'waiting_capacity') else 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked', 'error': f'{type(error).__name__}: {error}',
                          **FLAGS}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
