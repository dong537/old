"""Isolated, one-page MCA area list-size probe; never edits the formal queue."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                      run_name='mca_size_probe_sources')
ROOT = AREA['ROOT']
FIRST = AREA['FIRST']
FETCHER = AREA['FETCHER']
CORE = AREA['CORE']
REL = Path('national-area-page-size-probes-v1/runs')
RUN_ID = re.compile(r'sizeprobe-[0-9]{8}-[0-9]{4}\Z')
CODE = re.compile(r'[0-9]{12}\Z')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def query(area_code, requested_size):
    require(type(area_code) is str and CODE.fullmatch(area_code)
            and requested_size in (20, 100) and type(requested_size) is int,
            'invalid isolated area-size query')
    return {'current': 1, 'size': requested_size,
            'areaCode': area_code, 'checkSort': 1}


def checked_response(wrapper, params):
    """Verify transport bytes and shape only; do not clean institution fields."""
    require(type(wrapper) is dict and wrapper.get('request') == {
        'url': FETCHER['API_BASE'] + FETCHER['LIST_PATH'],
        'method': 'POST', 'params': params,
    } and wrapper.get('httpStatus') == 200,
            'size-probe request provenance or HTTP status differs')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    response = json.loads(raw)
    require(digest(raw) == wrapper.get('responseSha256')
            and response == wrapper.get('response')
            and type(response) is dict and response.get('code') == 0,
            'size-probe original response SHA or business code differs')
    requested = CORE['moment'](wrapper['requestedAtUtc'])
    fetched = CORE['moment'](wrapper['fetchedAtUtc'])
    require(requested <= fetched, 'size-probe request time window differs')
    data = response.get('data')
    require(type(data) is dict and data.get('current') == 1
            and type(data.get('total')) is int and data['total'] >= 0
            and type(data.get('size')) is int and data['size'] > 0
            and type(data.get('records')) is list
            and len(data['records']) == min(data['total'], data['size']),
            'size-probe page shape differs')
    return {'requestedSize': params['size'], 'serverSize': data['size'],
            'reportedTotal': data['total'], 'rowCount': len(data['records'])}


def run_probe(root=ROOT, *, run_id, area_code, requested_size,
              seed_loader=None, transport=None, limiter_factory=None,
              lockers=None, runtime_observer=None):
    """One bounded signed request under the existing site controls."""
    root = Path(root)
    require(not root.is_symlink(), 'probe root symlink rejected')
    root = root.resolve()
    replacements = (seed_loader, transport, limiter_factory,
                    lockers, runtime_observer)
    if root == ROOT:
        require(all(item is None for item in replacements),
                'production size probe cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and all(item is not None for item in replacements),
                'test size probe requires temporary root and fake transport')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid size-probe run ID')
    params = query(area_code, requested_size)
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
        require(area_code in {row['sbcode'] for row in document['seeds']},
                'area code not in verified official query seeds')
        FETCHER['enforce_site_cooldown'](root)
        FIRST['require_hourly_ledger'](root)
        require(CORE['capacity'](root) >= 2,
                'fewer than two shared request slots available')
        folder = CORE['safe'](root / REL / run_id)
        folder.mkdir(parents=True, exist_ok=False)
        plan = {'schemaVersion': 1, 'kind': 'mca-area-size-probe-plan',
                'runId': run_id, 'sourceSeedSha256': seed_sha,
                'areaCode': area_code, 'requestedSize': requested_size,
                'requestParams': params, 'maxRequests': 2, **FLAGS}
        CORE['write'](folder / 'plan.json', plan)
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': now_utc(), 'endedAtUtc': None,
                  'requestsThisRun': 0, 'errorType': None, **FLAGS}
        FETCHER['save_json'](folder / 'status.json', status)
        limiter = None
        try:
            limiter = (limiter_factory or FETCHER['RateLimiter'])(
                60, 10, 2, root / 'hourly-request-budget.json')
            wrapper = ((transport(params, limiter)) if transport else
                       FETCHER['request_json'](
                           FETCHER['LIST_PATH'], params, limiter, 30, 1,
                           preserve_raw=True))
            CORE['write'](folder / 'response.json', wrapper)
            result = checked_response(wrapper, params)
            status.update(phase='finished', endedAtUtc=now_utc(),
                          requestsThisRun=limiter.requests_started, **result)
            FETCHER['save_json'](folder / 'status.json', status)
            CORE['write'](folder / 'receipt.json', {
                'schemaVersion': 1, 'kind': 'mca-area-size-probe-receipt',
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


def verify_run(root, run_id):
    """Offline proof that the isolated raw capture and receipt still match."""
    root = CORE['safe'](Path(root).resolve())
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid size-probe run ID')
    folder = CORE['safe'](root / REL / run_id)
    _raw, plan = CORE['read'](folder / 'plan.json')
    _raw, status = CORE['read'](folder / 'status.json')
    _raw, receipt = CORE['read'](folder / 'receipt.json')
    _raw, wrapper = CORE['read'](folder / 'response.json')
    require(plan.get('kind') == 'mca-area-size-probe-plan'
            and plan.get('runId') == status.get('runId')
            == receipt.get('runId') == run_id
            and status.get('phase') == 'finished'
            and status.get('errorType') is None
            and plan.get('maxRequests') == 2
            and status.get('requestsThisRun') == 2
            and receipt.get('kind') == 'mca-area-size-probe-receipt'
            and receipt.get('filesSha256') == CORE['inventory'](folder)
            and all(plan.get(key) is False and status.get(key) is False
                    and receipt.get(key) is False for key in FLAGS),
            'size-probe run receipt or status differs')
    params = query(plan['areaCode'], plan['requestedSize'])
    require(plan.get('requestParams') == params,
            'size-probe frozen query differs')
    result = checked_response(wrapper, params)
    require(all(status.get(key) == value for key, value in result.items()),
            'size-probe stored result differs from raw response')
    return {'phase': 'verified', 'runId': run_id, 'areaCode': plan['areaCode'],
            **result, 'requestsThisRun': 2, 'verified': True, **FLAGS}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run')
    parser.add_argument('--run-id')
    parser.add_argument('--area-code')
    parser.add_argument('--size', type=int, choices=(20, 100))
    args = parser.parse_args(argv)
    try:
        if args.run:
            require(all(value is not None for value in
                        (args.run_id, args.area_code, args.size)),
                    'run requires run ID, area code and size')
            result = run_probe(run_id=args.run_id, area_code=args.area_code,
                               requested_size=args.size)
        else:
            require(args.run_id is None and args.area_code is None
                    and args.size is None,
                    'verify-run cannot take query settings')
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
