"""Disconnected tests for one isolated province-level deep-page probe."""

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


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/probe-mca-root-deep-page-v1.py'
ROOT_CODE = '410000000000'
PAGE = 101


class RootDeepPageProbeTests(unittest.TestCase):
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
        self.lock_stack = []
        self.calls = []
        self.response_page = PAGE
        self.response_total = 3789

    def seed_loader(self, _path, _tree):
        return {'seeds': [{'sbcode': ROOT_CODE, 'level': 1}]}, 'a' * 64

    def baseline_loader(self, root, code):
        self.assertEqual((root, code), (self.root, ROOT_CODE))
        return {'storedFileSha256': 'b' * 64, 'reportedTotal': 3789,
                'serverPageSize': 10}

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
        attest = self.module['CORE']['ATTEST']
        names = set(attest['V5']['PROBE']['TASK_NAMES']) | {attest['TASK_NAME']}
        return {'tasks': {name: 'Disabled' for name in names}, 'processes': []}

    def transport(self, params, limiter):
        self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
        self.calls.append(params.copy())
        limiter.wait()  # HEAD clock sync
        limiter.wait()  # list POST
        response = {'code': 0, 'data': {'current': self.response_page,
                    'total': self.response_total, 'size': 10,
                    'records': [{'axbe0001': f'id-{index}'} for index in range(10)]}}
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

    def run_probe(self, *, page=PAGE):
        return self.module['run_probe'](
            self.root, run_id='deepprobe-20261120-0001', page=page,
            seed_loader=self.seed_loader, baseline_loader=self.baseline_loader,
            transport=self.transport, limiter_factory=self.limiter_factory,
            lockers=self.lockers(), runtime_observer=self.runtime_observer)

    def test_deep_page_is_saved_outside_formal_queue(self):
        formal = self.root / 'national-area-page-observations-v1/runs/sentinel.json'
        formal.parent.mkdir(parents=True)
        formal.write_bytes(b'formal queue untouched')
        result = self.run_probe()
        self.assertEqual((result['pageNumber'], result['rowCount'],
                          result['requestsThisRun']), (101, 10, 2))
        self.assertEqual(self.calls, [{'current': 101, 'size': 10,
                                       'areaCode': ROOT_CODE, 'checkSort': 1}])
        self.assertEqual(formal.read_bytes(), b'formal queue untouched')
        verified = self.module['verify_run'](
            self.root, 'deepprobe-20261120-0001',
            baseline_loader=self.baseline_loader)
        self.assertTrue(verified['verified'])

    def test_total_drift_is_reported_without_blocking_raw_observation(self):
        self.response_total = 3801
        result = self.run_probe()
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(result['reportedTotal'], 3801)
        self.assertTrue(result['totalDrift'])
        verified = self.module['verify_run'](
            self.root, 'deepprobe-20261120-0001',
            baseline_loader=self.baseline_loader)
        self.assertTrue(verified['totalDrift'])

    def test_adjacent_page_100_keeps_its_own_request_and_receipt(self):
        self.response_page = 100
        result = self.run_probe(page=100)
        self.assertEqual(result['pageNumber'], 100)
        self.assertEqual(self.calls[0]['current'], 100)
        verified = self.module['verify_run'](
            self.root, 'deepprobe-20261120-0001',
            baseline_loader=self.baseline_loader)
        self.assertEqual(verified['pageNumber'], 100)

    def test_adjacent_page_102_rejects_echoed_page_101(self):
        self.response_page = 101
        result = self.run_probe(page=102)
        self.assertEqual(result['phase'], 'blocked')
        self.assertFalse((self.root / 'national-root-deep-page-probes-v1/runs'
                          / 'deepprobe-20261120-0001/receipt.json').exists())

    def test_only_bounded_adjacent_probe_pages_are_allowed(self):
        with self.assertRaisesRegex(RuntimeError, 'page'):
            self.run_probe(page=99)

    def test_production_probe_refuses_injected_transport(self):
        with self.assertRaisesRegex(RuntimeError, 'cannot replace safety'):
            self.module['run_probe'](
                self.module['ROOT'], run_id='deepprobe-20261120-0001',
                transport=self.transport)

    def test_wrong_page_blocks_and_leaves_no_receipt(self):
        self.response_page = 1
        result = self.run_probe()
        self.assertEqual(result['phase'], 'blocked')
        self.assertFalse((self.root / 'national-root-deep-page-probes-v1/runs'
                          / 'deepprobe-20261120-0001/receipt.json').exists())

    def test_tampered_raw_cannot_verify(self):
        self.run_probe()
        path = (self.root / 'national-root-deep-page-probes-v1/runs'
                / 'deepprobe-20261120-0001/response.json')
        with path.open('ab') as out:
            out.write(b'x')
        with self.assertRaises((RuntimeError, ValueError)):
            self.module['verify_run'](
                self.root, 'deepprobe-20261120-0001',
                baseline_loader=self.baseline_loader)


if __name__ == '__main__':
    unittest.main()
