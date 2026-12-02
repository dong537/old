"""Disconnected behavior tests for the isolated 32-root raw-page lane."""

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


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/run-mca-province-root-raw-v1.py'
HENAN = '410000000000'
HUBEI = '420000000000'


class ProvinceRootRawTests(unittest.TestCase):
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
        self.calls = []
        self.lock_stack = []
        self.echo_page = None
        self.total_override = None
        self.fail_429 = False
        self.runtime_checks = 0
        self.runtime_fault_at = None
        self.runtime_fault_reason = 'collector_process_present'

    def sources(self, _root):
        return 'c' * 64, [
            {'areaCode': HENAN, 'firstPageFileSha256': 'a' * 64,
             'reportedTotal': 1020, 'serverPageSize': 10},
            {'areaCode': HUBEI, 'firstPageFileSha256': 'b' * 64,
             'reportedTotal': 30, 'serverPageSize': 10},
        ]

    def gate(self, _root, run_100, run_101):
        self.assertEqual((run_100, run_101),
                         ('deepprobe-20261120-0002', 'deepprobe-20261120-0001'))
        return {'probe100RunId': run_100, 'probe101RunId': run_101,
                'probe100ResponseSha256': 'd' * 64,
                'probe101ResponseSha256': 'e' * 64,
                'knownPages': [[HENAN, 100], [HENAN, 101]],
                'distinctIds': True}

    def limiter_factory(self, interval, jitter, max_requests, ledger):
        self.assertEqual((interval, jitter, max_requests), (60, 10, 20))
        self.assertEqual(ledger, self.root / 'hourly-request-budget.json')

        class Limiter:
            requests_started = 0
            blocked = threading.Event()
            exhausted = threading.Event()
            block_reason = None
            cooldown_until_utc = None

            def wait(self):
                self.requests_started += 1

            def trip(self, reason, _retry_after=None):
                self.block_reason = reason
                self.cooldown_until_utc = datetime.now(timezone.utc).isoformat()
                self.blocked.set()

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
        self.runtime_checks += 1
        if self.runtime_checks == self.runtime_fault_at:
            error = self.module['CORE']['ATTEST']['V5']['PROBE']['RuntimeProbeError']
            raise error('processes', self.runtime_fault_reason, 3)
        attest = self.module['CORE']['ATTEST']
        names = set(attest['V5']['PROBE']['TASK_NAMES']) | {attest['TASK_NAME']}
        return {'tasks': {name: 'Disabled' for name in names}, 'processes': []}

    def transport(self, page, code, limiter):
        self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
        self.calls.append((code, page))
        if limiter.requests_started == 0:
            limiter.wait()  # 校时 HEAD
        limiter.wait()  # 列表 POST
        if self.fail_429:
            limiter.trip('HTTP 429')
            raise RuntimeError('HTTP 429')
        actual_page = page if self.echo_page is None else self.echo_page
        total = (1020 if code == HENAN else 30)
        if self.total_override is not None and code == HENAN:
            total = self.total_override
        response = {'code': 0, 'data': {'current': actual_page,
                    'total': total, 'size': 10,
                    'records': [{'axbe0001': f'{code}-{page}-{i}'}
                                for i in range(10)]}}
        raw = json.dumps(response).encode('utf-8')
        now = datetime.now(timezone.utc).isoformat()
        return {'schemaVersion': 1, 'request': {
            'url': self.module['FETCHER']['API_BASE']
                   + self.module['FETCHER']['LIST_PATH'],
            'method': 'POST', 'params': {
                'current': page, 'size': 10,
                'areaCode': code, 'checkSort': 1}},
            'requestedAtUtc': now, 'fetchedAtUtc': now,
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': response}

    def batch(self, run_id='rootraw-20261120-0001', max_pages=3,
              recovery_pins=None):
        return self.module['run_batch'](
            self.root, run_id=run_id,
            gate_run_100='deepprobe-20261120-0002',
            gate_run_101='deepprobe-20261120-0001',
            max_pages=max_pages, max_requests=20,
            source_loader=self.sources, probe_loader=self.gate,
            transport=self.transport, limiter_factory=self.limiter_factory,
            lockers=self.lockers(), runtime_observer=self.runtime_observer,
            capacity=lambda _root: 60, recovery_pins=recovery_pins)

    def test_only_root_followup_pages_are_selected_and_probe_pages_skipped(self):
        _sha, roots = self.sources(self.root)
        tasks = self.module['choose_pages'](
            roots, {}, {(HENAN, 100), (HENAN, 101)}, 5)
        self.assertEqual([(x['areaCode'], x['pageNumber']) for x in tasks],
                         [(HENAN, 2), (HUBEI, 2), (HENAN, 3),
                          (HUBEI, 3), (HENAN, 4)])

    def test_read_only_check_counts_missing_probe_pages_separately(self):
        result = self.module['check'](
            self.root, prefix='rootraw-20261120',
            gate_run_100='deepprobe-20261120-0002',
            gate_run_101='deepprobe-20261120-0001',
            source_loader=self.sources, probe_loader=self.gate,
            capacity=lambda _root: 60)
        self.assertEqual((result['rootCount'], result['probePagesReferenced'],
                          result['pendingRootFollowupPages']), (2, 2, 101))
        self.assertFalse((self.root / 'national-root-page-raw-v1').exists())

    def test_batch_saves_raw_body_receipt_and_resumes_without_duplicate(self):
        sentinel = self.root / 'national-area-page-observations-v1/runs/old.json'
        sentinel.parent.mkdir(parents=True)
        sentinel.write_bytes(b'unchanged')
        first = self.batch()
        self.assertEqual((first['phase'], len(first['completedPages'])),
                         ('finished', 3))
        self.assertEqual(self.calls,
                         [(HENAN, 2), (HUBEI, 2), (HENAN, 3)])
        folder = self.root / 'national-root-page-raw-v1/runs/rootraw-20261120-0001'
        self.assertTrue((folder / 'receipt.json').is_file())
        self.assertIn('rawBodyBase64', json.loads((folder / 'pages'
                         / f'area-{HENAN}/00002.json').read_text(encoding='utf-8')))
        self.assertEqual(sentinel.read_bytes(), b'unchanged')
        second = self.batch('rootraw-20261120-0002', max_pages=1)
        self.assertEqual(second['completedPages'], [f'{HUBEI}:3'])

    def test_limiter_starts_after_safety_checks_before_offline_source_scan(self):
        events = []

        def source(root):
            events.append('source')
            return self.sources(root)

        def gate(root, run_100, run_101):
            events.append('gate')
            return self.gate(root, run_100, run_101)

        def limiter(interval, jitter, max_requests, ledger):
            self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
            self.assertEqual(self.runtime_checks, 2)
            events.append('limiter')
            return self.limiter_factory(interval, jitter, max_requests, ledger)

        def transport(page, code, rate_limiter):
            events.append('request')
            return self.transport(page, code, rate_limiter)

        with patch.dict(self.module['FETCHER'], {
                'enforce_site_cooldown': lambda _root: events.append('cooldown')}), \
             patch.dict(self.module['FIRST'], {
                'require_hourly_ledger': lambda _root: events.append('ledger')}):
            result = self.module['run_batch'](
                self.root, run_id='rootraw-20261120-0001',
                gate_run_100='deepprobe-20261120-0002',
                gate_run_101='deepprobe-20261120-0001',
                max_pages=1, max_requests=20,
                source_loader=source, probe_loader=gate,
                transport=transport, limiter_factory=limiter,
                lockers=self.lockers(), runtime_observer=self.runtime_observer,
                capacity=lambda _root: 60)
        self.assertEqual(result['phase'], 'finished')
        self.assertLess(events.index('cooldown'), events.index('limiter'))
        self.assertLess(events.index('ledger'), events.index('limiter'))
        self.assertLess(events.index('limiter'), events.index('source'))
        self.assertLess(events.index('source'), events.index('request'))

    def test_failed_offline_source_scan_consumes_no_request_slot(self):
        events = []

        def source(_root):
            events.append('source')
            raise RuntimeError('offline source unavailable')

        def limiter(interval, jitter, max_requests, ledger):
            events.append('limiter')
            return self.limiter_factory(interval, jitter, max_requests, ledger)

        with self.assertRaisesRegex(RuntimeError, 'offline source unavailable'):
            self.module['run_batch'](
                self.root, run_id='rootraw-20261120-0001',
                gate_run_100='deepprobe-20261120-0002',
                gate_run_101='deepprobe-20261120-0001',
                max_pages=1, max_requests=20,
                source_loader=source, probe_loader=self.gate,
                transport=lambda *_args: self.fail('website request sent'),
                limiter_factory=limiter, lockers=self.lockers(),
                runtime_observer=self.runtime_observer,
                capacity=lambda _root: 60)
        self.assertEqual(events, ['limiter', 'source'])
        ledger = json.loads((self.root / 'hourly-request-budget.json')
                            .read_text(encoding='utf-8'))
        self.assertEqual(ledger['requestStartedAtUtc'], [])
        self.assertFalse((self.root / 'national-root-page-raw-v1/runs'
                          / 'rootraw-20261120-0001').exists())

    def test_drifting_total_is_marked_and_expands_pending_pages(self):
        self.total_override = 1030
        first = self.batch(max_pages=1)
        self.assertTrue(first['observedPages'][0]['totalDrift'])
        _sha, roots = self.sources(self.root)
        observed = self.module['scan_runs'](
            self.root, roots, 'c' * 64, self.gate(self.root,
                'deepprobe-20261120-0002', 'deepprobe-20261120-0001'))
        for page in range(3, 103):
            observed[(HENAN, page)] = observed[(HENAN, 2)]
        for page in (2, 3):
            observed[(HUBEI, page)] = {
                **observed[(HENAN, 2)], 'reportedTotal': 30}
        tasks = self.module['choose_pages'](
            roots, observed, {(HENAN, 100), (HENAN, 101)}, 10)
        self.assertIn((HENAN, 103),
                      {(x['areaCode'], x['pageNumber']) for x in tasks})

    def test_bad_page_and_429_block_without_receipt(self):
        self.echo_page = 1
        bad = self.batch(max_pages=1)
        self.assertEqual(bad['phase'], 'blocked')
        self.assertFalse((self.root / 'national-root-page-raw-v1/runs'
                          / 'rootraw-20261120-0001/receipt.json').exists())
        with self.assertRaises(RuntimeError):
            self.batch('rootraw-20261120-0002')

    def test_corrupt_sealed_page_cannot_be_skipped_on_resume(self):
        self.batch(max_pages=1)
        page = (self.root / 'national-root-page-raw-v1/runs'
                / 'rootraw-20261120-0001/pages'
                / f'area-{HENAN}/00002.json')
        with page.open('ab') as output:
            output.write(b'corrupt')
        with self.assertRaisesRegex(RuntimeError, 'SHA differs'):
            self.batch('rootraw-20261120-0002', max_pages=1)
        self.assertEqual(self.calls, [(HENAN, 2)])

    def test_429_opens_shared_cooldown_and_stops(self):
        self.fail_429 = True
        blocked = self.batch(max_pages=1)
        self.assertEqual(blocked['phase'], 'blocked')
        self.assertTrue((self.root / 'rate-limit.json').is_file())
        self.assertFalse((self.root / 'national-root-page-raw-v1/runs'
                          / 'rootraw-20261120-0001/receipt.json').exists())

    def test_gate_rejects_same_ids_and_production_injection(self):
        with self.assertRaisesRegex(RuntimeError, 'overlap'):
            self.module['gate_from_probe_rows'](
                'deepprobe-20261120-0002', 'deepprobe-20261120-0001',
                [(f'id-{i}', 'x') for i in range(10)],
                [(f'id-{i}', 'y') for i in range(10)])
        with self.assertRaisesRegex(RuntimeError, 'cannot replace'):
            self.module['run_batch'](
                self.module['ROOT'], run_id='rootraw-20261120-0001',
                gate_run_100='deepprobe-20261120-0002',
                gate_run_101='deepprobe-20261120-0001',
                transport=self.transport)

    def test_scheduler_stop_then_resume_sealed_batches(self):
        prefix = 'rootraw-20261120'
        auto = self.root / 'national-root-page-raw-v1/auto'
        auto.mkdir(parents=True)
        stop = auto / (prefix + '.stop')
        stop.write_bytes(b'')

        @contextmanager
        def controller_lock(_path):
            yield

        def batch(_root, *, run_id, gate_run_100, gate_run_101,
                  max_pages, max_requests):
            self.assertEqual((gate_run_100, gate_run_101, max_pages,
                              max_requests),
                             ('deepprobe-20261120-0002',
                              'deepprobe-20261120-0001', 10, 20))
            return self.batch(run_id, max_pages=max_pages)

        def controller(max_batches):
            return self.module['run_controller'](
                self.root, prefix=prefix,
                gate_run_100='deepprobe-20261120-0002',
                gate_run_101='deepprobe-20261120-0001',
                max_batches=max_batches, max_idle_seconds=0,
                batch=batch, capacity=lambda _root: 60,
                locker=controller_lock,
                sleeper=lambda _seconds: self.fail('unexpected sleep'))

        self.assertEqual(controller(1)['phase'], 'stopped')
        self.assertEqual(self.calls, [])
        stop.unlink()
        first = controller(1)
        self.assertEqual((first['phase'], first['completedBatches']),
                         ('batch_limit_reached', 1))
        self.assertEqual(len(self.calls), 10)
        second = controller(2)
        self.assertEqual(second['completedBatches'], 2)
        self.assertEqual(len(self.calls), 20)
        self.assertEqual(len(set(self.calls)), 20)

    def test_local_probe_transient_retries_once_without_site_request(self):
        failures = []
        self.runtime_fault_at = 1
        self.runtime_fault_reason = 'command_failed'
        self.module['quiet_runtime_with_retry'](
            self.runtime_observer, failures)
        self.assertEqual(self.runtime_checks, 2)
        self.assertEqual(failures, [{'stage': 'processes',
                                     'reason': 'command_failed'}])
        self.assertEqual(self.calls, [])

    def test_local_probe_real_collector_signal_never_retries(self):
        failures = []
        self.runtime_fault_at = 1
        with self.assertRaisesRegex(RuntimeError, 'collector_process_present'):
            self.module['quiet_runtime_with_retry'](
                self.runtime_observer, failures)
        self.assertEqual(self.runtime_checks, 1)
        self.assertEqual(failures, [{'stage': 'processes',
                                     'reason': 'collector_process_present'}])

    def test_recovery_preserves_blocked_run_and_resumes_six_pages(self):
        self.runtime_fault_at = 7  # 两次起始检查 + 四页，再在第五页前阻断。
        blocked = self.batch(max_pages=10)
        self.assertEqual((blocked['phase'], len(blocked['completedPages']),
                          blocked['requestsThisRun']), ('blocked', 4, 5))
        original = self.root / 'national-root-page-raw-v1/runs/rootraw-20261120-0001'
        plan_raw = (original / 'plan.json').read_bytes()
        status_raw = (original / 'status.json').read_bytes()
        plan = json.loads(plan_raw)
        wrapper_paths = [original / self.module['page_rel'](
            task['areaCode'], task['pageNumber'])
            for task in plan['selectedPages'][:4]]
        self.assertEqual(len(wrapper_paths), 4)
        self.assertFalse((original / 'receipt.json').exists())
        self.assertEqual(blocked['probeStage'], 'processes')
        self.assertEqual(blocked['probeReason'], 'collector_process_present')
        times = [blocked['startedAtUtc']]
        times.extend(json.loads(path.read_bytes())['requestedAtUtc']
                     for path in wrapper_paths)
        self.assertEqual(len(set(times)), 5)
        ledger = {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                  'requestStartedAtUtc': times}
        frozen = self.root / 'national-root-page-raw-v1/recoveries' \
            / 'rootraw-20261120-0001/ledger-snapshot.json'
        frozen.parent.mkdir(parents=True)
        frozen.write_bytes(json.dumps(ledger).encode('utf-8'))
        pins = {'plan.json': hashlib.sha256(plan_raw).hexdigest(),
                'status.json': hashlib.sha256(status_raw).hexdigest(),
                'ledgerSnapshotSha256': hashlib.sha256(
                    frozen.read_bytes()).hexdigest()}
        for path in wrapper_paths:
            pins[path.relative_to(original).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
        receipt = self.module['create_recovery'](
            self.root, source_loader=self.sources,
            probe_loader=self.gate, pins=pins)
        self.assertEqual(len(receipt['completedPages']), 4)
        verified = self.module['verify_recovery'](
            self.root, source_loader=self.sources,
            probe_loader=self.gate, pins=pins)
        self.assertEqual(len(verified['remainingPages']), 6)
        self.assertEqual((original / 'status.json').read_bytes(), status_raw)
        self.assertFalse((original / 'receipt.json').exists())
        state = self.module['resume_state'](
            self.root, 'rootraw-20261120', 9999,
            source_loader=self.sources, probe_loader=self.gate,
            recovery_pins=pins)
        self.assertEqual((state['nextBatch'], state['completedBatches'],
                          state['newPages'], state['requestSlots']),
                         (2, 1, 4, 5))
        self.runtime_fault_at = None
        resumed = self.batch('rootraw-20261120-0002', max_pages=10,
                             recovery_pins=pins)
        self.assertEqual((resumed['phase'], len(resumed['completedPages'])),
                         ('finished', 6))
        self.assertEqual(len(set(self.calls)), 10)

    def test_second_probe_recovery_preserves_five_pages_then_continues(self):
        for number in range(1, 10):
            run_id = f'rootraw-20261120-{number:04d}'
            result = self.batch(run_id, max_pages=10)
            self.assertEqual((result['phase'], len(result['completedPages'])),
                             ('finished', 10))

        self.runtime_fault_at = self.runtime_checks + 8
        run_id = 'rootraw-20261120-0010'
        blocked = self.batch(run_id, max_pages=10)
        self.assertEqual((blocked['phase'], len(blocked['completedPages']),
                          blocked['requestsThisRun']), ('blocked', 5, 6))
        self.assertEqual((blocked['probeStage'], blocked['probeReason']),
                         ('processes', 'collector_process_present'))
        original = self.root / 'national-root-page-raw-v1/runs' / run_id
        plan_raw = (original / 'plan.json').read_bytes()
        status_path = original / 'status.json'
        status_raw = status_path.read_bytes()
        plan = json.loads(plan_raw)
        wrappers = [original / self.module['page_rel'](
            task['areaCode'], task['pageNumber'])
            for task in plan['selectedPages'][:5]]
        times = [blocked['startedAtUtc']]
        times.extend(json.loads(path.read_bytes())['requestedAtUtc']
                     for path in wrappers)
        self.assertEqual(len(set(times)), 6)
        ledger = {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                  'requestStartedAtUtc': times}
        frozen = self.root / 'national-root-page-raw-v1/recoveries' \
            / run_id / 'ledger-snapshot.json'
        frozen.parent.mkdir(parents=True)
        frozen.write_bytes(json.dumps(ledger).encode('utf-8'))
        pins = {'plan.json': hashlib.sha256(plan_raw).hexdigest(),
                'status.json': hashlib.sha256(status_raw).hexdigest(),
                'ledgerSnapshotSha256': hashlib.sha256(
                    frozen.read_bytes()).hexdigest()}
        for path in wrappers:
            pins[path.relative_to(original).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()

        receipt = self.module['create_recovery'](
            self.root, run_id=run_id, source_loader=self.sources,
            probe_loader=self.gate, pins=pins)
        self.assertEqual((len(receipt['completedPages']),
                          len(receipt['remainingPages'])), (5, 5))
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.module['create_recovery'](
                self.root, run_id=run_id, source_loader=self.sources,
                probe_loader=self.gate, pins=pins)
        raw = wrappers[0].read_bytes()
        wrappers[0].write_bytes(raw + b' ')
        with self.assertRaisesRegex(RuntimeError, 'pinned bytes'):
            self.module['verify_recovery'](
                self.root, run_id=run_id, source_loader=self.sources,
                probe_loader=self.gate, pins=pins)
        wrappers[0].write_bytes(raw)
        bad_status = json.loads(status_raw)
        bad_status['errorType'] = 'RuntimeError'
        changed_status = json.dumps(bad_status).encode('utf-8')
        status_path.write_bytes(changed_status)
        bad_pins = {**pins, 'status.json': hashlib.sha256(
            changed_status).hexdigest()}
        with self.assertRaisesRegex(RuntimeError,
                                    'exact blocked province run contract'):
            self.module['recovery_document'](
                self.root, self.sources, self.gate, bad_pins, run_id=run_id)
        status_path.write_bytes(status_raw)

        state = self.module['resume_state'](
            self.root, 'rootraw-20261120', 9999,
            source_loader=self.sources, probe_loader=self.gate,
            recovery_pins=pins)
        self.assertEqual((state['nextBatch'], state['completedBatches'],
                          state['newPages']), (11, 10, 95))
        self.assertEqual(status_path.read_bytes(), status_raw)
        self.assertFalse((original / 'receipt.json').exists())
        self.runtime_fault_at = None
        resumed = self.batch('rootraw-20261120-0011', max_pages=10,
                             recovery_pins=pins)
        self.assertEqual((resumed['phase'], len(resumed['completedPages'])),
                         ('finished', 5))
        following = self.batch('rootraw-20261120-0012', max_pages=10,
                               recovery_pins=pins)
        self.assertEqual((following['phase'], len(following['completedPages'])),
                         ('finished', 1))
        self.assertEqual(len(self.calls), len(set(self.calls)))


if __name__ == '__main__':
    unittest.main()
