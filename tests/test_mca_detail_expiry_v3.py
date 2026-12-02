"""Offline contract tests for bounded MCA detail expiry recovery."""

import base64
from datetime import datetime, timezone
from email.utils import format_datetime
import hashlib
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/fetch-mca-detail-expiry-v3.py'
LEGACY = ROOT / 'scripts/fetch-mca-institutions.py'
ID = 'ID000001'


class Response:
    status = 200

    def __init__(self, body=b''):
        self.body = body
        self.headers = {'Date': format_datetime(datetime.now(timezone.utc), usegmt=True)}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.body


class Clock:
    def __init__(self):
        self.timestamp = '100000'
        self.heads = 0

    def timestamp_ms(self, limiter=None, refresh=True):
        if self.heads == 0 and refresh:
            limiter.wait()
            self.heads += 1
        return self.timestamp

    def force_refresh(self, limiter):
        limiter.wait()
        self.heads += 1
        self.timestamp = '107000'


class InterruptedErrorBody:
    def __init__(self, partial):
        self.partial = partial

    def read(self):
        raise IncompleteRead(self.partial, 12)

    def close(self):
        pass


class DetailExpiryV3Tests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.fetcher = runpy.run_path(str(LEGACY))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / 'national-incremental-details-20261119'
        self.ledger = self.root / 'hourly-request-budget.json'
        self.clock = Clock()
        self.posts = []
        self.actions = []

    def body(self, code=0, message=None):
        payload = ({'code': 0, 'data': {'axbe0001': ID}} if code == 0
                   else {'code': code, 'msg': message})
        return json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()

    def post(self, request, *, timeout):
        self.posts.append((request.full_url, request.data,
                           request.headers['X-auth-timestamp'],
                           request.headers['X-auth-signature']))
        action = self.actions.pop(0)
        if isinstance(action, Exception):
            raise action
        return Response(action)

    def collector(self, *, clock=None, head_opener=None):
        return self.module['bind_fetcher'](
            self.fetcher, opener=self.post, clock=clock or self.clock,
            head_opener=head_opener)

    def limiter(self, budget=6):
        return self.fetcher['RateLimiter'](60, 0, budget, self.ledger)

    def diagnostics(self):
        return [json.loads(path.read_text(encoding='utf-8'))
                for path in sorted((self.folder / 'errors').glob('*.json'))]

    def ledger_count(self):
        return len(json.loads(self.ledger.read_text(encoding='utf-8'))
                   ['requestStartedAtUtc'])

    def test_expiry_recalibrates_once_and_saves_raw_details(self):
        expired = self.body(1, '请求已过期')
        self.actions = [expired, self.body(), self.body()]
        limiter = self.limiter(5)
        with patch('time.sleep'):
            self.assertEqual(self.collector()(ID, self.folder, limiter, 1, 1,
                                             preserve_raw=True), ID)
        self.assertEqual(self.clock.heads, 2)
        self.assertEqual(limiter.requests_started, 5)
        self.assertEqual(self.ledger_count(), 5)
        self.assertEqual(len(self.posts), 3)
        self.assertEqual(self.posts[0][:2], self.posts[1][:2])
        self.assertEqual([post[2] for post in self.posts],
                         ['100000', '107000', '107000'])
        self.assertNotEqual(self.posts[0][3], self.posts[1][3])
        error = self.diagnostics()[0]
        self.assertEqual(base64.b64decode(error['rawBodyBase64']), expired)
        self.assertEqual(error['responseSha256'], hashlib.sha256(expired).hexdigest())
        self.assertGreaterEqual(error['elapsedMs'], 0)
        for endpoint in self.fetcher['DETAIL_PATHS']:
            saved = json.loads((self.folder / 'detail-checkpoints' / ID /
                                f'{endpoint}.json').read_text(encoding='utf-8'))
            self.assertEqual(base64.b64decode(saved['rawBodyBase64']), self.body())
        self.assertTrue((self.folder / 'details' / f'{ID}.json').is_file())

    def test_second_expiry_stops_with_two_private_raw_diagnostics(self):
        expired = self.body(1, '请求已过期')
        self.actions = [expired, expired]
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'],
                                                         'business code 1'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(self.clock.heads, 2)
        self.assertEqual(len(self.posts), 2)
        self.assertEqual(limiter.requests_started, 4)
        self.assertEqual(len(self.diagnostics()), 2)
        self.assertFalse((self.folder / 'details' / f'{ID}.json').exists())

    def test_unrelated_failures_have_no_retry(self):
        cases = [self.body(2, '请求已过期'), self.body(1, '请求已过期 '),
                 HTTPError('https://example.invalid', 403, 'Forbidden', {}, None),
                 HTTPError('https://example.invalid', 503, 'Unavailable', {}, None),
                 URLError('connection reset'), TimeoutError('timed out')]
        for action in cases:
            with self.subTest(action=str(action)), tempfile.TemporaryDirectory() as temporary:
                folder = Path(temporary) / 'national-incremental-details-20261119'
                limiter = self.fetcher['RateLimiter'](60, 0, 5, Path(temporary) / 'ledger.json')
                clock = Clock()
                self.actions = [action]
                self.posts = []
                with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
                    self.module['bind_fetcher'](self.fetcher, opener=self.post, clock=clock)(
                        ID, folder, limiter, 1, 1, preserve_raw=True)
                self.assertEqual(clock.heads, 1)
                self.assertEqual(len(self.posts), 1)
                self.assertEqual(limiter.requests_started, 2)

    def test_429_opens_circuit_without_retry(self):
        self.actions = [HTTPError('https://example.invalid', 429,
                                  'Too Many Requests', {'Retry-After': '3600'}, None)]
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'], '429'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertTrue(limiter.blocked.is_set())
        self.assertEqual(limiter.requests_started, 2)
        self.assertEqual(len(self.posts), 1)

    def test_429_opens_circuit_even_if_diagnostic_write_fails(self):
        self.actions = [HTTPError('https://example.invalid', 429,
                                  'Too Many Requests', {'Retry-After': '3600'}, None)]
        limiter = self.limiter(5)
        original_save = self.fetcher['save_json']
        def fail_errors(path, value):
            if path.parent.name == 'errors':
                raise OSError('private disk unavailable')
            return original_save(path, value)
        with patch.dict(self.fetcher, {'save_json': fail_errors}), patch('time.sleep'):
            with self.assertRaises(OSError):
                self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertTrue(limiter.blocked.is_set())
        self.assertEqual(len(self.posts), 1)

    def test_http_error_body_is_saved_privately_without_retrial(self):
        raw = b'{"error":"upstream unavailable"}'
        self.actions = [HTTPError('https://example.invalid', 503,
                                  'Unavailable', {}, io.BytesIO(raw))]
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'], '503'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(base64.b64decode(self.diagnostics()[0]['rawBodyBase64']), raw)
        self.assertGreaterEqual(self.diagnostics()[0]['elapsedMs'], 0)

    def test_incomplete_post_body_preserves_partial_bytes_and_does_not_retry(self):
        partial = b'{"code":0,"data":'
        class Interrupted(Response):
            def read(self):
                raise IncompleteRead(partial, 20)
        def post(request, *, timeout):
            self.posts.append(request.full_url)
            return Interrupted()
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'],
                                                         'IncompleteRead'):
            self.module['bind_fetcher'](self.fetcher, opener=post,
                                        clock=self.clock)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(limiter.requests_started, 2)
        self.assertEqual(base64.b64decode(self.diagnostics()[0]['rawBodyBase64']), partial)

    def test_incomplete_head_blocks_post_and_records_private_diagnostic(self):
        heads = []
        def head(request, *, timeout):
            heads.append(request)
            raise IncompleteRead(b'partial head', 10)
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'],
                                                         'IncompleteRead'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(heads), 1)
        self.assertEqual(self.posts, [])
        self.assertEqual(limiter.requests_started, 1)
        event = next((self.folder / 'clock-events').glob('*.json'))
        self.assertEqual(base64.b64decode(json.loads(event.read_text(encoding='utf-8'))
                                           ['rawBodyBase64']), b'partial head')

    def test_incomplete_http_error_body_keeps_partial_post_and_zero_retry(self):
        partial = b'{"partial":"503"'
        self.actions = [HTTPError('https://example.invalid', 503, 'Unavailable',
                                  {}, InterruptedErrorBody(partial))]
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'], '503'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(limiter.requests_started, 2)
        self.assertEqual(base64.b64decode(self.diagnostics()[0]['rawBodyBase64']), partial)
        self.assertEqual(self.diagnostics()[0]['category'], 'http_503_body_IncompleteRead')

    def test_incomplete_http_error_body_keeps_partial_head_and_blocks_post(self):
        partial = b'head error'
        def head(request, *, timeout):
            raise HTTPError(request.full_url, 503, 'Unavailable',
                            {}, InterruptedErrorBody(partial))
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'], '503'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(self.posts, [])
        self.assertEqual(limiter.requests_started, 1)
        event = next((self.folder / 'clock-events').glob('*.json'))
        diagnostic = json.loads(event.read_text(encoding='utf-8'))
        self.assertEqual(base64.b64decode(diagnostic['rawBodyBase64']), partial)
        self.assertEqual(diagnostic['category'], 'http_503_body_IncompleteRead')

    def test_incomplete_429_error_body_keeps_circuit_open(self):
        partial = b'rate limit body'
        self.actions = [HTTPError('https://example.invalid', 429, 'Too Many Requests',
                                  {'Retry-After': '3600'}, InterruptedErrorBody(partial))]
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'], '429'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertTrue(limiter.blocked.is_set())
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(base64.b64decode(self.diagnostics()[0]['rawBodyBase64']), partial)
        self.assertEqual(self.diagnostics()[0]['category'], 'http_429_body_IncompleteRead')

    def test_failed_head_blocks_post_and_records_clock_event(self):
        heads = []
        def head(request, *, timeout):
            heads.append(request)
            raise HTTPError(request.full_url, 503, 'Unavailable', {}, None)
        limiter = self.limiter(5)
        with patch('time.sleep'), self.assertRaisesRegex(self.fetcher['FetchError'],
                                                         'clock calibration failed'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(heads), 1)
        self.assertEqual(self.posts, [])
        self.assertEqual(self.ledger_count(), 1)
        events = list((self.folder / 'clock-events').glob('*.json'))
        self.assertEqual(len(events), 1)
        self.assertEqual(json.loads(events[0].read_text(encoding='utf-8'))['httpStatus'], 503)

    def test_budget_blocks_recovery_head_and_second_post(self):
        self.actions = [self.body(1, '请求已过期')]
        limiter = self.limiter(2)
        with patch('time.sleep'), self.assertRaises(self.fetcher['BudgetExhausted']):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.clock.heads, 1)
        self.assertEqual(self.ledger_count(), 2)
        self.assertEqual(len(self.diagnostics()), 1)

    def test_budget_blocks_recovery_post_after_accounted_head(self):
        self.actions = [self.body(1, '请求已过期')]
        limiter = self.limiter(3)
        with patch('time.sleep'), self.assertRaises(self.fetcher['BudgetExhausted']):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(self.clock.heads, 2)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.ledger_count(), 3)
        self.assertEqual(len(self.diagnostics()), 1)

    def test_reuses_existing_first_checkpoint(self):
        raw = self.body()
        first = self.fetcher['DETAIL_PATHS'][0]
        path = self.folder / 'detail-checkpoints' / ID / f'{first}.json'
        self.fetcher['save_json'](path, {
            'schemaVersion': 1, 'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.fetcher['API_BASE'] + first, 'method': 'POST',
                        'params': {'axbe0001': ID}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode(), 'response': json.loads(raw),
        })
        self.actions = [raw]
        limiter = self.limiter(2)
        with patch('time.sleep'):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertTrue(self.posts[0][0].endswith(self.fetcher['DETAIL_PATHS'][1]))
        self.assertEqual(limiter.requests_started, 2)

    def test_invalid_cached_source_blocks_second_endpoint(self):
        raw = self.body()
        first = self.fetcher['DETAIL_PATHS'][0]
        path = self.folder / 'detail-checkpoints' / ID / f'{first}.json'
        self.fetcher['save_json'](path, {
            'schemaVersion': 1, 'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.fetcher['API_BASE'] + 'differentEndpoint',
                        'method': 'POST', 'params': {'axbe0001': ID}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode(), 'response': json.loads(raw),
        })
        with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
            self.collector()(ID, self.folder, self.limiter(3), 1, 1, preserve_raw=True)
        self.assertEqual(self.posts, [])
        self.assertFalse(self.ledger.exists())

    def test_unexpected_detail_id_keeps_raw_failure_without_checkpoint(self):
        raw = b'{"code":0,"data":{"axbe0001":"WRONGID"}}'
        self.actions = [raw]
        limiter = self.limiter(3)
        with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(limiter.requests_started, 2)
        self.assertFalse((self.folder / 'detail-checkpoints' / ID).exists())
        self.assertEqual(base64.b64decode(self.diagnostics()[0]['rawBodyBase64']), raw)

    def test_default_clock_uses_one_head_and_shared_ledger(self):
        heads = []
        def head(request, *, timeout):
            heads.append(request)
            self.assertEqual(request.get_method(), 'HEAD')
            return Response()
        self.actions = [self.body(), self.body()]
        limiter = self.limiter(3)
        with patch('time.sleep'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(heads), 1)
        self.assertEqual(len(self.posts), 2)
        self.assertEqual(self.ledger_count(), 3)

    def test_default_clock_recovery_uses_second_real_head_slot(self):
        heads = []
        def head(request, *, timeout):
            heads.append(request)
            self.assertEqual(request.get_method(), 'HEAD')
            return Response()
        self.actions = [self.body(1, '请求已过期'), self.body(), self.body()]
        limiter = self.limiter(5)
        with patch('time.sleep'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, limiter, 1, 1, preserve_raw=True)
        self.assertEqual(len(heads), 2)
        self.assertEqual(len(self.posts), 3)
        self.assertEqual(self.ledger_count(), 5)
        self.assertEqual(len(list((self.folder / 'clock-events').glob('*.json'))), 2)

    def test_v3_raw_wrappers_pass_existing_cache_audit_and_newdata_sync(self):
        def head(request, *, timeout):
            return Response()
        self.actions = [self.body(1, '请求已过期'), self.body(), self.body()]
        with patch('time.sleep'):
            self.module['bind_fetcher'](self.fetcher, opener=self.post,
                                        head_opener=head)(
                ID, self.folder, self.limiter(5), 1, 1, preserve_raw=True)

        source = {'areaCode': '440000000000', 'pageNumber': 1,
                  'pagePath': str(self.root / 'source-page.json'),
                  'storedFileSha256': 'b' * 64,
                  'sourceResponseSha256': 'c' * 64,
                  'fetchedAtUtc': datetime.now(timezone.utc).isoformat()}
        queue = {'sourceSeedSha256': 'a' * 64,
                 'items': [{'institutionId': ID, 'sourcePages': [source]}]}
        self.fetcher['save_json'](self.folder / 'sources' / f'{ID}.json', {
            'schemaVersion': 1, 'institutionId': ID,
            'sourceSeedSha256': queue['sourceSeedSha256'],
            'firstPageManifestSha256': 'd' * 64,
            **source, 'attestedAtUtc': datetime.now(timezone.utc).isoformat(),
        })
        incremental = runpy.run_path(str(ROOT / 'scripts/collect-mca-incremental-details.py'))
        completed, attested = incremental['scan_incremental_cache'](self.folder, queue)
        self.assertEqual(completed, {ID})
        self.assertEqual(attested, {ID})

        sync_module = runpy.run_path(str(ROOT / 'scripts/sync-mca-newdata.py'))
        mirror = self.root / 'newdata'
        report = sync_module['sync'](self.folder, mirror)
        self.assertEqual(report['rawBodyCounts']['rawBodiesVerified'], 4)
        self.assertEqual(report['rawBodyCounts']['rawBodiesInvalid'], 0)
        self.assertEqual(report['rawBodyCounts']['rawBodiesMissing'], 0)
        pointer = json.loads((mirror / 'latest.json').read_text(encoding='utf-8'))
        snapshot = json.loads((mirror / 'snapshots' /
                               (pointer['snapshotSha256'] + '.json')).read_text(encoding='utf-8'))
        for name in self.fetcher['DETAIL_PATHS']:
            relative = f'detail-checkpoints/{ID}/{name}.json'
            entry = next(row for row in snapshot['files']
                         if row['sourceRelativePath'] == relative)
            wrapper_bytes = (self.folder / relative).read_bytes()
            self.assertEqual((mirror / entry['objectRelativePath']).read_bytes(), wrapper_bytes)
            self.assertIn('elapsedMs', json.loads(wrapper_bytes))

    def test_invalid_contract_rejects_before_request(self):
        limiter = self.fetcher['RateLimiter'](1, 0, 5, self.ledger)
        with self.assertRaises(ValueError):
            self.collector()(ID, self.folder, limiter, 1, 1, preserve_raw=True)
        long_wait = self.fetcher['RateLimiter'](295, 0, 5, self.ledger)
        with self.assertRaises(ValueError):
            self.collector()(ID, self.folder, long_wait, 1, 1, preserve_raw=True)
        self.assertFalse(self.ledger.exists())
        self.assertEqual(self.posts, [])


if __name__ == '__main__':
    unittest.main()
