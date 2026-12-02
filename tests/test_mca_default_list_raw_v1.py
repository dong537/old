"""No-network tests for the bounded national default-filter list lane."""
from __future__ import annotations

import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import threading
import unittest
from urllib.error import HTTPError

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/mca-default-list-raw-v1.py'
M = runpy.run_path(str(SCRIPT), run_name='default_list_raw_test')


class FakeLimiter:
    def __init__(self, maximum, ledger):
        self.maximum = maximum
        self.ledger = ledger
        self.requests_started = 0
        self.blocked = threading.Event()
        self.block_reason = None
        self.cooldown_until_utc = None

    def wait(self):
        self.requests_started += 1

    def trip(self, reason, retry_after):
        self.block_reason = reason
        self.cooldown_until_utc = datetime.now(timezone.utc).isoformat()
        self.blocked.set()


def wrapper(page, total=20, size=10, *, status=200, code=0):
    records = [{'axbe0001': f'ID{page:02d}{n:04d}', 'name': '机构'}
               for n in range(min(size, max(0, total - (page - 1) * size)))]
    response = {'code': code, 'data': {'current': page, 'size': size,
                                      'total': total, 'pages': (total + size - 1) // size,
                                      'records': records}}
    raw = json.dumps(response, ensure_ascii=False).encode()
    return {'schemaVersion': 1, 'requestedAtUtc': '2026-11-21T10:00:00+00:00',
            'fetchedAtUtc': '2026-11-21T10:00:01+00:00',
            'request': {'url': M['F']['API_BASE'] + M['F']['LIST_PATH'],
                        'method': 'POST', 'params': M['query'](page)},
            'httpStatus': status, 'businessCode': code,
            'rawBodyBase64': base64.b64encode(raw).decode(),
            'responseSha256': hashlib.sha256(raw).hexdigest(),
            'response': response}


def fake_run(root, run_id, start_page, max_pages, transport, anchor_total=None):
    return M['run'](root=root, run_id=run_id, start_page=start_page,
                    max_pages=max_pages, anchor_total=anchor_total,
                    transport=transport,
                    limiter_factory=FakeLimiter,
                    lock_factory=lambda _root: nullcontext(),
                    cooldown_check=lambda _root: None)


class DefaultListRawTests(unittest.TestCase):
    def test_exact_default_filter_page_one_and_sealed_raw(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seen = []

            def fetch(params, limiter):
                seen.append(params)
                limiter.wait()
                return wrapper(params['current'])

            result = fake_run(root, 'defaultlist-20261121-0001', 1, 1, fetch)
            self.assertEqual(seen, [{'current': 1, 'size': 10, 'ahae0635': 1}])
            self.assertEqual(result['phase'], 'yielded')
            folder = root / M['RUNS'] / 'defaultlist-20261121-0001'
            saved = json.loads((folder / 'pages/00001.json').read_text(encoding='utf-8'))
            raw = base64.b64decode(saved['rawBodyBase64'])
            self.assertEqual(json.loads(raw), saved['response'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), saved['responseSha256'])
            self.assertEqual(result['observations'][0]['reportedTotal'], 20)
            self.assertEqual(result['observations'][0]['reportedSize'], 10)
            self.assertEqual(M['verify_run']('defaultlist-20261121-0001', root), result)
            with self.assertRaisesRegex(ValueError, 'sealed/blocked'):
                fake_run(root, 'defaultlist-20261121-0001', 1, 1, fetch)

    def test_later_page_requires_an_explicit_first_page_anchor(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, 'require the first-page total'):
                fake_run(Path(temp), 'defaultlist-20261121-0002', 2, 1,
                         lambda *_: self.fail('must not fetch'))

    def test_total_drift_is_observed_and_stops_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seen = []

            def fetch(params, limiter):
                page = params['current']
                seen.append(page)
                limiter.wait()
                return wrapper(page, total=21 if page == 2 else 20)

            result = fake_run(root, 'defaultlist-20261121-0003', 1, 3, fetch)
            self.assertEqual(seen, [1, 2])
            self.assertEqual(result['phase'], 'drifted')
            self.assertEqual(result['completedPages'], [1, 2])
            self.assertTrue(result['observations'][-1]['totalDrift'])
            self.assertEqual(M['verify_run']('defaultlist-20261121-0003', root), result)

    def test_resume_only_sealed_prefix_after_interruption(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            calls = []

            def interrupt(params, limiter):
                page = params['current']
                calls.append(page)
                if page == 2:
                    raise KeyboardInterrupt()
                limiter.wait()
                return wrapper(page)

            with self.assertRaises(KeyboardInterrupt):
                fake_run(root, 'defaultlist-20261121-0004', 1, 2, interrupt)
            def resume(params, limiter):
                calls.append(params['current'])
                limiter.wait()
                return wrapper(params['current'])

            result = fake_run(root, 'defaultlist-20261121-0004', 1, 2, resume)
            self.assertEqual(calls, [1, 2, 2])
            self.assertEqual(result['phase'], 'finished')
            self.assertEqual(result['completedPages'], [1, 2])
            self.assertEqual(result['requestsThisRun'], 2)
            self.assertEqual(M['verify_run']('defaultlist-20261121-0004', root), result)

    def test_orphan_or_tampered_page_blocks_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def interrupt(params, limiter):
                if params['current'] == 2:
                    raise KeyboardInterrupt()
                limiter.wait()
                return wrapper(1)
            with self.assertRaises(KeyboardInterrupt):
                fake_run(root, 'defaultlist-20261121-0005', 1, 2, interrupt)
            folder = root / M['RUNS'] / 'defaultlist-20261121-0005'
            (folder / 'pages/00001.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'page receipt differs'):
                fake_run(root, 'defaultlist-20261121-0005', 1, 2,
                         lambda *_: self.fail('must not fetch'))

    def test_http_429_preserves_raw_and_site_cooldown(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def fetch(params, limiter):
                limiter.wait()
                result = wrapper(1, status=429)
                limiter.trip('HTTP 429 on default list', '60')
                return result
            result = fake_run(root, 'defaultlist-20261121-0006', 1, 1, fetch)
            self.assertEqual(result['phase'], 'blocked')
            folder = root / M['RUNS'] / 'defaultlist-20261121-0006'
            self.assertTrue((folder / 'pages/00001.json').is_file())
            self.assertTrue((folder / 'receipt.json').is_file())
            self.assertTrue((root / 'rate-limit.json').is_file())
            self.assertEqual(M['verify_run']('defaultlist-20261121-0006', root), result)

    def test_request_page_retains_exact_http_error_bytes_without_cookie(self):
        seen = []
        body = b'{"code":429,"msg":"limit"}'
        class FakeClock:
            def timestamp_ms(self, limiter=None, refresh=True):
                return '1795255200000'
            def observe_response_date(self, *_):
                return False
        def opener(request, timeout):
            seen.append(request)
            raise HTTPError(request.full_url, 429, 'Too Many Requests',
                            {'Retry-After': '60'}, io.BytesIO(body))
        limiter = FakeLimiter(3, Path('unused'))
        result = M['request_page'](M['query'](1), limiter, opener=opener,
                                   clock=FakeClock())
        self.assertEqual(base64.b64decode(result['rawBodyBase64']), body)
        self.assertEqual(result['responseSha256'], hashlib.sha256(body).hexdigest())
        self.assertEqual(result['httpStatus'], 429)
        self.assertTrue(limiter.blocked.is_set())
        self.assertNotIn('Cookie', dict(seen[0].header_items()))


if __name__ == '__main__':
    unittest.main()
