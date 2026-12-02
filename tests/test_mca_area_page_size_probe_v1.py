"""Offline behavior tests for the isolated MCA list page-size probe."""

import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/probe-mca-area-page-size-v1.py'
CODE = '440000000000'


class PageSizeProbeTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('offline')).start()
        patch.object(socket, 'create_connection', side_effect=AssertionError('offline')).start()
        self.module = runpy.run_path(str(SCRIPT), run_name='offline_test')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'source'
        self.root.mkdir()
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [],
        }), encoding='utf-8')
        self.expected_size = 10
        self.calls = []
        self.lock_stack = []

    def seed_loader(self, _path, _tree):
        return {'seeds': [{'sbcode': CODE}], 'seedCount': 1}, 'a' * 64

    def limiter_factory(self, interval, jitter, max_requests, ledger):
        self.assertEqual((interval, jitter, max_requests), (60, 10, 2))
        self.assertEqual(ledger, self.root / 'hourly-request-budget.json')

        class Limiter:
            requests_started = 0
            blocked = threading.Event()
            exhausted = threading.Event()
            block_reason = None
            cooldown_until_utc = None

            def wait(self):
                self.requests_started += 1

        return Limiter()

    def lockers(self):
        def make(name):
            @contextmanager
            def lock(_path):
                self.lock_stack.append(name)
                try:
                    yield
                finally:
                    self.lock_stack.pop()
            return lock
        return tuple(make(name) for name in ('stage', 'tree', 'site'))

    def runtime_observer(self):
        core = self.module['CORE']
        attest = core['ATTEST']
        names = set(attest['V5']['PROBE']['TASK_NAMES']) | {attest['TASK_NAME']}
        return {'tasks': {name: 'Disabled' for name in names}, 'processes': []}

    def transport(self, params, limiter):
        self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
        self.calls.append(params.copy())
        limiter.wait()  # 校时 HEAD
        limiter.wait()  # 列表 POST
        records = [{'axbe0001': f'id-{index}'}
                   for index in range(self.expected_size)]
        response = {'code': 0, 'data': {'current': 1, 'total': 120,
                                      'size': self.expected_size, 'records': records}}
        raw = json.dumps(response).encode('utf-8')
        now = datetime.now(timezone.utc).isoformat()
        return {'schemaVersion': 1, 'request': {
            'url': self.module['FETCHER']['API_BASE']
                   + self.module['FETCHER']['LIST_PATH'],
            'method': 'POST', 'params': params},
            'requestedAtUtc': now, 'fetchedAtUtc': now,
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': response}

    def run_probe(self, size):
        return self.module['run_probe'](
            self.root, run_id=f'sizeprobe-20261120-{size:04d}',
            area_code=CODE, requested_size=size,
            seed_loader=self.seed_loader, transport=self.transport,
            limiter_factory=self.limiter_factory, lockers=self.lockers(),
            runtime_observer=self.runtime_observer)

    def test_server_cap_is_saved_without_formal_queue_write(self):
        result = self.run_probe(100)
        self.assertEqual((result['requestedSize'], result['serverSize'],
                          result['rowCount'], result['requestsThisRun']),
                         (100, 10, 10, 2))
        self.assertEqual(self.calls, [{'current': 1, 'size': 100,
                                       'areaCode': CODE, 'checkSort': 1}])
        self.assertFalse((self.root / 'national-area-first-pages-20261119').exists())
        verified = self.module['verify_run'](self.root,
                                             'sizeprobe-20261120-0100')
        self.assertTrue(verified['verified'])

    def test_size_twenty_response_is_preserved(self):
        self.expected_size = 20
        result = self.run_probe(20)
        self.assertEqual((result['serverSize'], result['rowCount']), (20, 20))

    def test_tampered_raw_response_fails_offline_verification(self):
        self.run_probe(100)
        folder = (self.root / 'national-area-page-size-probes-v1/runs'
                  / 'sizeprobe-20261120-0100')
        with (folder / 'response.json').open('ab') as out:
            out.write(b'x')
        with self.assertRaises((RuntimeError, ValueError)):
            self.module['verify_run'](self.root, 'sizeprobe-20261120-0100')


if __name__ == '__main__':
    unittest.main()
