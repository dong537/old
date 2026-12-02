"""Capture bounded raw pages of the website's default filtered national list.

This is a private observation lane, never proof of nationwide completeness.
Only --run sends requests; --verify-run is offline. No HTTP is sent on import.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROJECT = Path(__file__).resolve().parents[1]
F = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-institutions.py'),
                   run_name='mca_default_list_fetch_primitives')
ROOT = F['ROOT'].resolve()
RUNS = Path('national-default-list-raw-v1/runs')
RUN_ID = re.compile(r'defaultlist-[0-9]{8}-[0-9]{4}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
ID = re.compile(r'(?:[A-Za-z0-9_-]{7,64}|[0-9]{4,6})\Z')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
PAGE_SIZE = 10
MAX_PAGE = 5000


class NoRedirect(HTTPRedirectHandler):
    """A single ledger reservation must never hide a second HTTP request."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


OPEN_ONCE = build_opener(NoRedirect()).open


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def query(page):
    require(type(page) is int and 1 <= page <= MAX_PAGE, 'invalid page number')
    return {'current': page, 'size': PAGE_SIZE, 'ahae0635': 1}


def path_for_page(page):
    return f'pages/{page:05d}.json'


def receipt_for_page(page):
    return f'page-receipts/{page:05d}.json'


def read(path):
    require(path.is_file() and not path.is_symlink(), 'missing/unsafe file: ' + str(path))
    raw = path.read_bytes()
    return raw, json.loads(raw)


def write_once(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink(), 'unsafe output file')
    with path.open('xb') as stream:
        stream.write(canonical(value))


def replace_status(path, value):
    temporary = path.with_name(path.name + '.tmp')
    require(not temporary.exists(), 'orphan status temporary file')
    with temporary.open('xb') as stream:
        stream.write(canonical(value))
    os.replace(temporary, path)


def request_page(params, limiter, timeout=30, *, opener=None, clock=None):
    """One signed POST; the existing clock and hourly ledger count every HEAD/POST."""
    clock = clock or F['SERVER_CLOCK']
    clock.timestamp_ms(limiter)
    limiter.wait()
    try:
        timestamp = clock.timestamp_ms(None, False)
    except F['FetchError'] as error:
        if str(error) != 'server clock expired during request wait; no POST sent':
            raise
        clock.timestamp_ms(limiter)
        limiter.wait()
        timestamp = clock.timestamp_ms(None, False)
    requested_at = now_utc()
    endpoint = F['API_BASE'] + F['LIST_PATH']
    request = Request(endpoint, data=urlencode(params).encode('ascii'),
                      headers=F['signed_headers'](timestamp), method='POST')
    before = time.time()
    try:
        with (opener or OPEN_ONCE)(request, timeout=timeout) as response:
            raw = response.read()
            status = response.status
            response_date = response.headers.get('Date')
            retry_after = response.headers.get('Retry-After')
    except HTTPError as error:
        raw, status = error.read(), error.code
        response_date = error.headers.get('Date') if error.headers else None
        retry_after = error.headers.get('Retry-After') if error.headers else None
    after = time.time()
    if status == 429:
        limiter.trip('HTTP 429 on default list', retry_after)
    if status == 200:
        clock.observe_response_date(response_date, before, after)
    try:
        payload = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError):
        payload = None
    return {'schemaVersion': 1, 'requestedAtUtc': requested_at,
            'fetchedAtUtc': now_utc(), 'responseDate': response_date,
            'request': {'url': endpoint, 'method': 'POST', 'params': params},
            'httpStatus': status, 'businessCode': (
                payload.get('code') if type(payload) is dict else None),
            'responseSha256': digest(raw),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': payload}


def checked_page(wrapper, page, anchor_total):
    require(type(wrapper) is dict and wrapper.get('request') == {
        'url': F['API_BASE'] + F['LIST_PATH'], 'method': 'POST',
        'params': query(page)}, 'default list request parameters differ')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    require(digest(raw) == wrapper.get('responseSha256'), 'raw response SHA differs')
    response = json.loads(raw)
    require(response == wrapper.get('response') and type(response) is dict,
            'raw response JSON differs')
    require(wrapper.get('httpStatus') == 200 and response.get('code') == 0,
            'HTTP or business code is not successful')
    data = response.get('data')
    require(type(data) is dict, 'list data is not an object')
    total, size, current, pages = (data.get(k) for k in
                                    ('total', 'size', 'current', 'pages'))
    rows = data.get('records')
    require(type(total) is int and 0 < total <= MAX_PAGE * PAGE_SIZE
            and type(size) is int and 0 < size <= PAGE_SIZE
            and type(current) is int and current == page
            and type(pages) is int and pages == math.ceil(total / size)
            and page <= pages and type(rows) is list
            and len(rows) == min(size, total - (page - 1) * size),
            'list page metadata/row count differs')
    ids = [item.get('axbe0001') if type(item) is dict else None for item in rows]
    require(all(type(identifier) is str and ID.fullmatch(identifier)
                for identifier in ids) and len(ids) == len(set(ids)),
            'list page ID missing/duplicate')
    require(type(anchor_total) is int and anchor_total > 0,
            'invalid anchored total')
    return {'pageNumber': page, 'reportedTotal': total, 'reportedSize': size,
            'reportedPages': pages, 'rowCount': len(rows),
            'totalDrift': total != anchor_total,
            'sizeDrift': size != PAGE_SIZE}


def file_inventory(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        require(not path.is_symlink(), 'unsafe run artifact')
        if path.is_file() and path.name != 'receipt.json':
            result[path.relative_to(folder).as_posix()] = digest(path.read_bytes())
    return result


def verify_prefix(folder, plan, status):
    """Only a sealed, contiguous prefix may be resumed after interruption."""
    done = status.get('completedPages')
    require(status.get('schemaVersion') == 1
            and status.get('runId') == plan['runId']
            and status.get('phase') == 'running'
            and status.get('anchoredTotal') == (
                plan['anchorTotal'] if plan['startPage'] > 1
                else status.get('anchoredTotal'))
            and type(status.get('requestsThisRun')) is int
            and status['requestsThisRun'] >= 0
            and type(done) is list and done == list(range(
        plan['startPage'], plan['startPage'] + len(done)))
        and len(done) <= plan['maxPages'], 'completed page prefix differs')
    expected = {'plan.json', 'status.json'}
    observations = []
    for page in done:
        relative, receipt_relative = path_for_page(page), receipt_for_page(page)
        raw, wrapper = read(folder / relative)
        _, receipt = read(folder / receipt_relative)
        require(receipt.get('kind') == 'mca-default-list-page-receipt'
                and receipt.get('pageNumber') == page
                and receipt.get('fileSha256') == digest(raw)
                and receipt.get('responseSha256') == wrapper.get('responseSha256'),
                'page receipt differs')
        observation = checked_page(wrapper, page, plan['anchorTotal'] or
                                   status['anchoredTotal'])
        require(receipt.get('observation') == observation,
                'page receipt observation differs')
        observations.append(observation)
        expected.update((relative, receipt_relative))
    actual = set(file_inventory(folder))
    require(actual == expected, 'unsealed/orphan run file')
    require(status.get('observations') == observations,
            'status observations differ')
    return done


def run(*, run_id, start_page, max_pages, anchor_total=None, root=ROOT,
        transport=None, limiter_factory=None, lock_factory=None,
        cooldown_check=None):
    root = Path(root)
    require(not root.is_symlink(), 'unsafe source root')
    root = root.resolve()
    replacements = (transport, limiter_factory, lock_factory, cooldown_check)
    if root == ROOT:
        require(all(value is None for value in replacements),
                'production safety dependencies cannot be replaced')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and all(value is not None for value in replacements),
                'test root requires fake safety dependencies')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'invalid run ID')
    query(start_page)
    require(type(max_pages) is int and 1 <= max_pages <= 10
            and start_page + max_pages - 1 <= MAX_PAGE, 'invalid bounded page range')
    require((start_page == 1 and anchor_total is None)
            or (start_page > 1 and type(anchor_total) is int
                and (start_page - 1) * PAGE_SIZE < anchor_total <= MAX_PAGE * PAGE_SIZE),
            'later batches require the first-page total anchor')
    lock = lock_factory or F['exclusive_run_lock']
    with lock(root):
        (cooldown_check or F['enforce_site_cooldown'])(root)
        folder = root / RUNS / run_id
        plan = {'schemaVersion': 1, 'kind': 'mca-default-list-raw-plan',
                'runId': run_id, 'startPage': start_page, 'maxPages': max_pages,
                'anchorTotal': anchor_total, 'filterParams': {'ahae0635': 1},
                'requestedSize': PAGE_SIZE, **FLAGS}
        if folder.exists():
            require(folder.is_dir() and not folder.is_symlink(), 'unsafe run folder')
            _, prior_plan = read(folder / 'plan.json')
            _, status = read(folder / 'status.json')
            require(prior_plan == plan and status.get('phase') == 'running',
                    'run is sealed/blocked or its plan differs')
            done = verify_prefix(folder, plan, status)
        else:
            folder.mkdir(parents=True, exist_ok=False)
            write_once(folder / 'plan.json', plan)
            status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                      'startedAtUtc': now_utc(), 'endedAtUtc': None,
                      'anchoredTotal': anchor_total, 'completedPages': [],
                      'observations': [], 'requestsThisRun': 0,
                      'errorType': None, 'errorReason': None, **FLAGS}
            write_once(folder / 'status.json', status)
            done = []
        prior_requests = status['requestsThisRun']
        limiter = None
        try:
            factory = limiter_factory or (lambda limit, ledger: F['RateLimiter'](
                60, 10, limit, ledger))
            limiter = factory(3 * max_pages, root / 'hourly-request-budget.json')
            for page in range(start_page + len(done), start_page + max_pages):
                params = query(page)
                wrapper = (transport or request_page)(params, limiter)
                relative = path_for_page(page)
                write_once(folder / relative, wrapper)  # Preserve even an HTTP/business failure.
                if status['anchoredTotal'] is None:
                    require(wrapper.get('httpStatus') == 200
                            and type(wrapper.get('response')) is dict
                            and type(wrapper['response'].get('data')) is dict
                            and type(wrapper['response']['data'].get('total')) is int,
                            'first-page total unavailable')
                    status['anchoredTotal'] = wrapper['response']['data']['total']
                observation = checked_page(wrapper, page, status['anchoredTotal'])
                page_raw, _ = read(folder / relative)
                write_once(folder / receipt_for_page(page), {
                    'schemaVersion': 1, 'kind': 'mca-default-list-page-receipt',
                    'runId': run_id, 'pageNumber': page,
                    'fileSha256': digest(page_raw),
                    'responseSha256': wrapper['responseSha256'],
                    'observation': observation, **FLAGS})
                status['completedPages'].append(page)
                status['observations'].append(observation)
                status['requestsThisRun'] = prior_requests + limiter.requests_started
                replace_status(folder / 'status.json', status)
                if observation['totalDrift'] or observation['sizeDrift']:
                    status['phase'] = 'drifted'
                    break
                if page == observation['reportedPages']:
                    status['phase'] = 'finished'
                    break
            if status['phase'] == 'running':
                status['phase'] = 'yielded'
        except Exception as error:
            status['phase'] = 'blocked'
            status['errorType'] = type(error).__name__
            status['errorReason'] = ''.join(
                char if char.isprintable() else ' ' for char in str(error))[:240]
            if limiter is not None and limiter.blocked.is_set():
                F['save_json'](root / 'rate-limit.json', {
                    'reason': limiter.block_reason, 'detectedAtUtc': now_utc(),
                    'cooldownUntilUtc': limiter.cooldown_until_utc})
        status['requestsThisRun'] = prior_requests + (limiter.requests_started if limiter else 0)
        status['endedAtUtc'] = now_utc()
        replace_status(folder / 'status.json', status)
        write_once(folder / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-default-list-run-receipt',
            'runId': run_id, 'filesSha256': file_inventory(folder), **FLAGS})
        return status


def verify_run(run_id, root=ROOT):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'invalid run ID')
    folder = Path(root) / RUNS / run_id
    require(folder.is_dir() and not folder.is_symlink(), 'run missing/unsafe')
    _, plan = read(folder / 'plan.json')
    _, status = read(folder / 'status.json')
    _, receipt = read(folder / 'receipt.json')
    require(plan.get('runId') == status.get('runId') == receipt.get('runId') == run_id
            and plan.get('kind') == 'mca-default-list-raw-plan'
            and receipt.get('kind') == 'mca-default-list-run-receipt'
            and status.get('phase') in ('finished', 'yielded', 'drifted', 'blocked')
            and receipt.get('filesSha256') == file_inventory(folder)
            and all(plan.get(k) is v and status.get(k) is v
                    and receipt.get(k) is v for k, v in FLAGS.items()),
            'run receipt/status differs')
    if status['phase'] != 'blocked':
        done = status['completedPages']
        require(done and done == list(range(plan['startPage'],
                                           plan['startPage'] + len(done))),
                'run completed prefix differs')
        for page, observation in zip(done, status['observations']):
            raw, wrapper = read(folder / path_for_page(page))
            _, page_receipt = read(folder / receipt_for_page(page))
            require(page_receipt.get('fileSha256') == digest(raw)
                    and page_receipt.get('observation') == observation
                    and checked_page(wrapper, page, status['anchoredTotal']) == observation,
                    'page receipt/observation differs')
    return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run')
    parser.add_argument('--run-id')
    parser.add_argument('--start-page', type=int)
    parser.add_argument('--max-pages', type=int)
    parser.add_argument('--anchor-total', type=int)
    args = parser.parse_args(argv)
    try:
        if args.run:
            result = run(run_id=args.run_id, start_page=args.start_page,
                         max_pages=args.max_pages, anchor_total=args.anchor_total)
        else:
            require(all(value is None for value in (args.run_id, args.start_page,
                    args.max_pages, args.anchor_total)), 'verify accepts only a run ID')
            result = verify_run(args.verify_run)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result['phase'] in ('finished', 'yielded') else 2
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError,
            URLError, F['FetchError']) as error:
        print(json.dumps({'phase': 'blocked', 'error': str(error), **FLAGS},
                         ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
