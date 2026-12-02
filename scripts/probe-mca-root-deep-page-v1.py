"""Isolated MCA Henan province page-101 probe; never enters the formal queue.

This is a bounded API capability test, not a proof of complete pagination.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                      run_name='mca_root_deep_probe_sources')
ROOT = AREA['ROOT']
FIRST = AREA['FIRST']
FETCHER = AREA['FETCHER']
CORE = AREA['CORE']
ROOT_CODE = '410000000000'  # Henan, with 3,789 on its saved first page.
PAGE = 101
ALLOWED_PAGES = (100, 101, 102)
PAGE_SIZE = 10
REL = Path('national-root-deep-page-probes-v1/runs')
RUN_ID = re.compile(r'deepprobe-[0-9]{8}-[0-9]{4}$')
SHA = re.compile(r'[0-9a-f]{64}$')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def query(page=PAGE):
    require(type(page) is int and page in ALLOWED_PAGES,
            'unsupported adjacent deep-probe page')
    return {'current': page, 'size': PAGE_SIZE,
            'areaCode': ROOT_CODE, 'checkSort': 1}


def load_baseline(root, code):
    path = (root / 'national-area-first-pages-20261119'
            / f'area-{code}' / 'pages/00001.json')
    return FIRST['checked_cached_page'](path, code)


def checked_response(wrapper, baseline_total, page=PAGE):
    params = query(page)
    require(type(wrapper) is dict and wrapper.get('request') == {
        'url': FETCHER['API_BASE'] + FETCHER['LIST_PATH'],
        'method': 'POST', 'params': params,
    } and wrapper.get('httpStatus') == 200,
            'deep-page request provenance or HTTP status differs')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    response = json.loads(raw)
    require(digest(raw) == wrapper.get('responseSha256')
            and response == wrapper.get('response')
            and type(response) is dict and response.get('code') == 0,
            'deep-page original response SHA or business code differs')
    requested = CORE['moment'](wrapper['requestedAtUtc'])
    fetched = CORE['moment'](wrapper['fetchedAtUtc'])
    require(requested <= fetched, 'deep-page request time window differs')
    data = response.get('data')
    offset = (page - 1) * PAGE_SIZE
    require(type(data) is dict and data.get('current') == page
            and type(data.get('total')) is int and data['total'] > offset
            and data.get('size') == PAGE_SIZE
            and type(data.get('records')) is list
            and len(data['records']) == min(PAGE_SIZE, data['total'] - offset),
            'deep-page response shape differs')
    return {'pageNumber': page, 'reportedTotal': data['total'],
            'serverSize': data['size'], 'rowCount': len(data['records']),
            'totalDrift': data['total'] != baseline_total}


def run_probe(root=ROOT, *, run_id, page=PAGE, seed_loader=None,
              baseline_loader=None, transport=None, limiter_factory=None,
              lockers=None, runtime_observer=None):
    """Fetch one raw page with existing locks, cooldown and rolling budget."""
    root = Path(root)
    require(not root.is_symlink(), 'probe root symlink rejected')
    root = root.resolve()
    replacements = (seed_loader, baseline_loader, transport, limiter_factory,
                    lockers, runtime_observer)
    if root == ROOT:
        require(all(value is None for value in replacements),
                'production deep probe cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and all(value is not None for value in replacements),
                'test deep probe requires temporary root and fake safety tools')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid deep-probe run ID')
    query(page)
    CORE['quiet_runtime'](runtime_observer)
    active_locks = lockers or (FETCHER['exclusive_run_lock'],
                               CORE['INC']['CONTROLLER_LOCK'],
                               FETCHER['exclusive_run_lock'])
    stage, tree, site = active_locks
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        CORE['quiet_runtime'](runtime_observer)
        document, seed_sha = (seed_loader or FIRST['load_verified_seeds'])(
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119')
        require(any(seed.get('sbcode') == ROOT_CODE and seed.get('level') == 1
                    for seed in document['seeds']),
                'Henan root missing from verified area seeds')
        baseline = (baseline_loader or load_baseline)(root, ROOT_CODE)
        require(type(baseline) is dict
                and SHA.fullmatch(str(baseline.get('storedFileSha256', '')))
                and baseline.get('serverPageSize') == PAGE_SIZE
                and type(baseline.get('reportedTotal')) is int
                and baseline['reportedTotal'] > (page - 1) * PAGE_SIZE,
                'Henan first-page anchor cannot support requested page')
        FETCHER['enforce_site_cooldown'](root)
        FIRST['require_hourly_ledger'](root)
        require(CORE['capacity'](root) >= 2,
                'fewer than two shared request slots available')
        folder = CORE['safe'](root / REL / run_id)
        folder.mkdir(parents=True, exist_ok=False)
        plan = {'schemaVersion': 1, 'kind': 'mca-root-deep-page-probe-plan',
                'runId': run_id, 'sourceSeedSha256': seed_sha,
                'areaCode': ROOT_CODE, 'pageNumber': page,
                'requestParams': query(page), 'maxRequests': 2,
                'firstPageFileSha256': baseline['storedFileSha256'],
                'firstPageReportedTotal': baseline['reportedTotal'], **FLAGS}
        CORE['write'](folder / 'plan.json', plan)
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': now_utc(), 'endedAtUtc': None,
                  'requestsThisRun': 0, 'errorType': None, **FLAGS}
        FETCHER['save_json'](folder / 'status.json', status)
        limiter = None
        try:
            limiter = (limiter_factory or FETCHER['RateLimiter'])(
                60, 10, 2, root / 'hourly-request-budget.json')
            wrapper = (transport(query(page), limiter) if transport else
                       FETCHER['request_json'](
                           FETCHER['LIST_PATH'], query(page), limiter, 30, 1,
                           preserve_raw=True))
            CORE['write'](folder / 'response.json', wrapper)
            result = checked_response(wrapper, baseline['reportedTotal'], page)
            status.update(phase='finished', endedAtUtc=now_utc(),
                          requestsThisRun=limiter.requests_started, **result)
            FETCHER['save_json'](folder / 'status.json', status)
            CORE['write'](folder / 'receipt.json', {
                'schemaVersion': 1, 'kind': 'mca-root-deep-page-probe-receipt',
                'runId': run_id, 'filesSha256': CORE['inventory'](folder),
                **FLAGS})
        except Exception as error:
            status.update(phase='blocked', endedAtUtc=now_utc(),
                          requestsThisRun=(limiter.requests_started if limiter else 0),
                          errorType=type(error).__name__)
            FETCHER['save_json'](folder / 'status.json', status)
            if limiter is not None and limiter.blocked.is_set():
                FETCHER['save_json'](root / 'rate-limit.json', {
                    'reason': limiter.block_reason,
                    'detectedAtUtc': now_utc(),
                    'cooldownUntilUtc': limiter.cooldown_until_utc})
        return status


def verify_run(root, run_id, *, baseline_loader=None):
    """Recheck the isolated response bytes, receipt and first-page anchor."""
    root = Path(root)
    require(not root.is_symlink(), 'probe root symlink rejected')
    root = root.resolve()
    require(root != ROOT or baseline_loader is None,
            'production deep-probe verification cannot replace anchor')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid deep-probe run ID')
    folder = CORE['safe'](root / REL / run_id)
    _raw, plan = CORE['read'](folder / 'plan.json')
    _raw, status = CORE['read'](folder / 'status.json')
    _raw, receipt = CORE['read'](folder / 'receipt.json')
    _raw, wrapper = CORE['read'](folder / 'response.json')
    page = plan.get('pageNumber')
    query(page)
    require(plan.get('kind') == 'mca-root-deep-page-probe-plan'
            and plan.get('runId') == status.get('runId')
            == receipt.get('runId') == run_id
            and status.get('phase') == 'finished'
            and status.get('errorType') is None
            and plan.get('areaCode') == ROOT_CODE
            and plan.get('requestParams') == query(page)
            and plan.get('maxRequests') == 2
            and status.get('requestsThisRun') == 2
            and receipt.get('kind') == 'mca-root-deep-page-probe-receipt'
            and receipt.get('filesSha256') == CORE['inventory'](folder)
            and all(plan.get(key) is False and status.get(key) is False
                    and receipt.get(key) is False for key in FLAGS),
            'deep-page run receipt or status differs')
    baseline = (baseline_loader or load_baseline)(root, ROOT_CODE)
    require(baseline['storedFileSha256'] == plan['firstPageFileSha256']
            and baseline['reportedTotal'] == plan['firstPageReportedTotal']
            and baseline['serverPageSize'] == PAGE_SIZE,
            'deep-page first-page anchor differs')
    result = checked_response(wrapper, baseline['reportedTotal'], page)
    require(all(status.get(key) == value for key, value in result.items()),
            'deep-page stored result differs from original response')
    return {'phase': 'verified', 'runId': run_id, 'areaCode': ROOT_CODE,
            **result, 'requestsThisRun': 2, 'verified': True, **FLAGS}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run')
    parser.add_argument('--run-id')
    parser.add_argument('--page', type=int)
    args = parser.parse_args(argv)
    try:
        if args.run:
            require(args.run_id is not None, '--run requires --run-id')
            result = run_probe(run_id=args.run_id,
                               page=PAGE if args.page is None else args.page)
        else:
            require(args.run_id is None and args.page is None,
                    '--verify-run cannot take --run-id or --page')
            result = verify_run(ROOT, args.verify_run)
        visible = {key: value for key, value in result.items()
                   if key != 'errorType'}
        visible['errorType'] = result.get('errorType')
        print(json.dumps(visible, ensure_ascii=False, sort_keys=True), flush=True)
        return 0 if result['phase'] in ('finished', 'verified') else 2
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__, **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
