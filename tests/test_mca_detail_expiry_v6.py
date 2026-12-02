"""Offline V6 transport tests; no official request is sent."""

import base64
from datetime import datetime, timezone
from email.utils import format_datetime
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/fetch-mca-detail-expiry-v6.py'
FETCHER = PROJECT / 'scripts/fetch-mca-institutions.py'


class Response:
    status = 200

    def __init__(self, raw=b''):
        self.raw = raw
        self.headers = {'Date': format_datetime(datetime.now(timezone.utc), usegmt=True)}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.raw


class Clock:
    def __init__(self):
        self.heads = 0
        self.timestamp = '100000'

    def timestamp_ms(self, limiter=None, refresh=True):
        if refresh and self.heads == 0:
            limiter.wait()
            self.heads += 1
        return self.timestamp

    def force_refresh(self, limiter):
        limiter.wait()
        self.heads += 1
        self.timestamp = '107000'


class DetailExpiryV6Tests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.fetcher = runpy.run_path(str(FETCHER))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / 'v6'
        self.ledger = self.root / 'hourly-request-budget.json'
        self.clock = Clock()
        self.posts = []
        self.actions = []

    def body(self, identifier):
        return json.dumps({'code': 0, 'data': {'axbe0001': identifier}},
                          separators=(',', ':')).encode()

    def post(self, request, *, timeout):
        self.posts.append(request)
        action = self.actions.pop(0)
        if isinstance(action, Exception):
            raise action
        return Response(action)

    def collect(self):
        return self.module['bind_fetcher'](
            self.fetcher, opener=self.post, clock=self.clock)

    def limiter(self, slots=6):
        return self.fetcher['RateLimiter'](60, 0, slots, self.ledger)

    def test_four_and_five_digits_preserve_string_and_leading_zero(self):
        for identifier in ('0071', '01365'):
            with self.subTest(identifier=identifier):
                self.actions = [self.body(identifier), self.body(identifier)]
                self.posts = []
                self.clock = Clock()
                folder = self.folder / identifier
                with patch('time.sleep'):
                    result = self.collect()(identifier, folder, self.limiter(),
                                            1, 1, preserve_raw=True)
                self.assertEqual(result, identifier)
                self.assertEqual(self.clock.heads, 1)
                self.assertEqual(len(self.posts), 2)
                self.assertTrue(all(post.data ==
                                    ('axbe0001=' + identifier).encode('ascii')
                                    for post in self.posts))
                for name in self.fetcher['DETAIL_PATHS']:
                    wrapper = json.loads((folder / 'detail-checkpoints' /
                                          identifier / f'{name}.json').read_text())
                    self.assertEqual(wrapper['request']['params'],
                                     {'axbe0001': identifier})
                    self.assertEqual(base64.b64decode(wrapper['rawBodyBase64']),
                                     self.body(identifier))

    def test_invalid_ids_never_use_budget_or_post(self):
        for identifier in ('001', '000001', '00/1', '../1', '７４５１',
                           '1234?x=1', 7451, None):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                self.collect()(identifier, self.folder, self.limiter(),
                               1, 1, preserve_raw=True)
        self.assertEqual(self.posts, [])
        self.assertFalse(self.ledger.exists())

    def test_second_endpoint_failure_keeps_first_raw_checkpoint(self):
        identifier = '0071'
        first = self.body(identifier)
        self.actions = [first, HTTPError('https://example.invalid', 403,
                                         'Forbidden', {}, None)]
        with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
            self.collect()(identifier, self.folder, self.limiter(),
                           1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 2)
        checkpoint = (self.folder / 'detail-checkpoints' / identifier /
                      (self.fetcher['DETAIL_PATHS'][0] + '.json'))
        self.assertEqual(base64.b64decode(json.loads(checkpoint.read_text())
                                           ['rawBodyBase64']), first)
        self.assertFalse((self.folder / 'details' / f'{identifier}.json').exists())
        self.assertEqual(len(list((self.folder / 'errors').glob('*.json'))), 1)

    def test_reuses_first_checkpoint_and_charges_only_remaining_calls(self):
        identifier = '01365'
        first_name = self.fetcher['DETAIL_PATHS'][0]
        raw = self.body(identifier)
        checkpoint = self.folder / 'detail-checkpoints' / identifier / f'{first_name}.json'
        self.fetcher['save_json'](checkpoint, {
            'schemaVersion': 1,
            'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.fetcher['API_BASE'] + first_name,
                        'method': 'POST', 'params': {'axbe0001': identifier}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode(),
            'response': json.loads(raw),
        })
        self.actions = [raw]
        with patch('time.sleep'):
            self.collect()(identifier, self.folder, self.limiter(),
                           1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertTrue(self.posts[0].full_url.endswith(
            self.fetcher['DETAIL_PATHS'][1]))
        self.assertEqual(len(json.loads(self.ledger.read_text())
                             ['requestStartedAtUtc']), 2)

    def test_expiry_refreshes_once_and_accounts_five_slots(self):
        identifier = '7451'
        expired = json.dumps({'code': 1,
                              'msg': self.module['V3']['EXPIRED_MESSAGE']},
                             ensure_ascii=False).encode('utf-8')
        self.actions = [expired, self.body(identifier), self.body(identifier)]
        with patch('time.sleep'):
            self.collect()(identifier, self.folder, self.limiter(),
                           1, 1, preserve_raw=True)
        self.assertEqual(self.clock.heads, 2)
        self.assertEqual(len(self.posts), 3)
        self.assertEqual([post.headers['X-auth-timestamp'] for post in self.posts],
                         ['100000', '107000', '107000'])
        self.assertEqual(len(json.loads(self.ledger.read_text())
                             ['requestStartedAtUtc']), 5)

    def test_429_blocks_without_retry_and_keeps_private_error(self):
        self.actions = [HTTPError('https://example.invalid', 429,
                                  'Too Many Requests', {'Retry-After': '3600'},
                                  None)]
        limiter = self.limiter()
        with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
            self.collect()('7451', self.folder, limiter,
                           1, 1, preserve_raw=True)
        self.assertTrue(limiter.blocked.is_set())
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(len(list((self.folder / 'errors').glob('*.json'))), 1)

    def test_unrelated_business_error_does_not_retry(self):
        self.actions = [json.dumps({'code': 2, 'msg': 'no record'}).encode()]
        with patch('time.sleep'), self.assertRaises(self.fetcher['FetchError']):
            self.collect()('7451', self.folder, self.limiter(),
                           1, 1, preserve_raw=True)
        self.assertEqual(len(self.posts), 1)
        self.assertFalse((self.folder / 'details' / '7451.json').exists())


if __name__ == '__main__':
    unittest.main()
