"""Offline behavioral tests; every socket connection is forbidden."""

import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-detail-collection.py'


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


class DetailCollectionTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('offline test')).start()
        patch.object(socket, 'create_connection', side_effect=AssertionError('offline test')).start()
        self.assertTrue(SCRIPT.is_file(), 'bounded detail entry missing')
        self.module = runpy.run_path(str(SCRIPT), run_name='bounded_detail_test')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.case_base = Path(temp.name)
        self.root = Path(temp.name) / 'source'
        self.root.mkdir()
        self.now = datetime.now(timezone.utc) - timedelta(hours=6)
        self.calls, self.locks, self.events = [], [], []
        self.runtime_checks = []
        self.ids = ['OLD0001', '7451', '13651', 'A000001', 'B000002']
        page = self.root / 'pages/first.json'
        self.put(page, {'records': [{'axbe0001': value} for value in self.ids]})
        self.page_sha = digest(page.read_bytes())
        self.queue = {
            'schemaVersion': 1, 'scope': 'partial-first-page-observed-ids-only',
            'sourceSeedSha256': 'a' * 64,
            'sourceFirstPageManifestSha256': 'b' * 64,
            'sourceInventorySha256': 'c' * 64,
            'seedCount': 3289, 'completedAreaCount': 216,
            'uniqueIdCount': len(self.ids),
            'items': [{'institutionId': value, 'listCoverageVerified': False,
                       'sourcePages': [{'areaCode': '370200000000', 'pageNumber': 1,
                           'pagePath': str(page), 'storedFileSha256': self.page_sha,
                           'sourceResponseSha256': 'd' * 64,
                           'fetchedAtUtc': self.now.isoformat()}]}
                      for value in self.ids],
            'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
        self.ledger([])

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw(value))

    def ledger(self, starts):
        self.put(self.root / 'hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': starts})

    def isolate_case(self, label):
        self.root = self.case_base / label / 'source'
        self.root.mkdir(parents=True)
        page = self.root / 'pages/first.json'
        self.put(page, {'records': [{'axbe0001': value} for value in self.ids]})
        for item in self.queue['items']:
            item['sourcePages'][0]['pagePath'] = str(page)
        self.ledger([])

    def queue_builder(self, _root):
        if digest((self.root / 'pages/first.json').read_bytes()) != self.page_sha:
            raise RuntimeError('source drift')
        return json.loads(raw(self.queue))

    def factory(self, interval, jitter, cap, path):
        self.events.append(('limiter', len(self.calls), interval, jitter, cap))
        owner = self
        class Limiter:
            requests_started = 0
            blocked = threading.Event()
            block_reason = None
            cooldown_until_utc = None
            def wait(self):
                if self.requests_started >= cap:
                    raise RuntimeError('budget exhausted')
                owner.now += timedelta(seconds=61)
                state = json.loads(path.read_bytes())
                cutoff = owner.now - timedelta(hours=1)
                starts = [value for value in state['requestStartedAtUtc']
                          if datetime.fromisoformat(value) > cutoff]
                owner.ledger(starts + [owner.now.isoformat()])
                self.requests_started += 1
            def trip(self, reason, retry_after=None):
                self.block_reason = reason
                self.cooldown_until_utc = (owner.now + timedelta(hours=1)).isoformat()
                self.blocked.set()
        return Limiter()

    def lockers(self):
        def lock(name):
            @contextmanager
            def enter(_path):
                self.locks.append(name)
                try:
                    yield
                finally:
                    self.locks.pop()
            return enter
        return tuple(lock(name) for name in ('stage', 'tree', 'site'))

    def transport(self, identifier, folder, limiter, timeout, attempts, *, preserve_raw):
        self.assertEqual(self.locks, ['stage', 'tree', 'site'])
        self.assertEqual((timeout, attempts, preserve_raw), (30, 1, True))
        self.calls.append(identifier)
        limiter.wait()
        self.put(folder / 'clock-events/head.json', {
            'schemaVersion': 3, 'kind': 'clock-head', 'httpStatus': 200,
            'category': 'calibrated', 'requestedAtUtc': self.now.isoformat(),
            'endedAtUtc': self.now.isoformat(), 'responseSha256': digest(b''),
            'rawBodyBase64': ''})
        endpoints = {}
        for name in ('orgBaseDetail', 'yangLaoOrgDetail'):
            limiter.wait()
            response = {'code': 0, 'data': {'axbe0001': identifier}
                        if name == 'orgBaseDetail' else {}}
            body = raw(response)
            wrapper = {'schemaVersion': 1, 'httpStatus': 200,
                       'request': {'url': self.module['API_BASE'] + name,
                                   'method': 'POST', 'params': {'axbe0001': identifier}},
                       'response': response, 'rawBodyBase64': base64.b64encode(body).decode(),
                       'responseSha256': digest(body),
                       'requestedAtUtc': self.now.isoformat(), 'fetchedAtUtc': self.now.isoformat()}
            self.put(folder / f'detail-checkpoints/{identifier}/{name}.json', wrapper)
            endpoints[name] = wrapper
        self.put(folder / f'details/{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': self.now.isoformat(), 'endpoints': endpoints})

    def dependencies(self, **overrides):
        return {'queue_builder': self.queue_builder,
                'history_loader': lambda _root, _queue: {'OLD0001', '7451'},
                'clock': lambda: self.now,
                **overrides}

    def observe_runtime(self):
        self.runtime_checks.append(list(self.locks))
        expected = (*self.module['ATTEST']['V5']['PROBE']['TASK_NAMES'],
                    self.module['ATTEST']['TASK_NAME'])
        return {'tasks': {name: 'Disabled' for name in expected},
                'processes': []}

    def run_batch(self, run_id='test-1', **overrides):
        options = {'max_ids': 2, 'max_requests': 12,
                   'transport': self.transport, 'limiter_factory': self.factory,
                   'lockers': self.lockers(), 'runtime_observer': self.observe_runtime,
                   **self.dependencies(), **overrides}
        return self.module['run_batch'](self.root, run_id=run_id, **options)

    def test_check_deduplicates_history_and_sends_no_requests(self):
        result = self.module['check'](self.root, **self.dependencies())
        self.assertEqual((result['observedIds'], result['completedIds'], result['pendingIds']), (5, 2, 3))
        self.assertEqual(result['phase'], 'ready')
        self.assertFalse((self.root.parent / 'mca-detail-collection').exists())
        self.assertEqual(self.calls, [])

    def test_serial_run_prioritizes_five_digit_id_and_rechecks_receipts(self):
        result = self.run_batch()
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(self.calls, ['13651', 'A000001'])
        self.assertEqual(result['requestsThisRun'], 6)
        self.assertEqual(self.events, [('limiter', 0, 60, 10, 6), ('limiter', 1, 60, 10, 6)])
        self.assertEqual(self.runtime_checks,
                         [[], ['stage', 'tree', 'site'],
                          ['stage', 'tree', 'site'], ['stage', 'tree', 'site']])
        checked = self.module['verify_run'](self.root, 'test-1', **self.dependencies())
        self.assertEqual(checked['completedIds'], self.calls)
        next_check = self.module['check'](self.root, **self.dependencies())
        self.assertEqual(next_check['pendingIds'], 1)
        self.assertFalse(checked['publishable'])

    def test_batch_or_hourly_capacity_below_six_opens_no_transport(self):
        result = self.run_batch(max_requests=5)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(self.calls, [])
        self.ledger([(self.now - timedelta(minutes=1, seconds=value)).isoformat()
                     for value in reversed(range(55))])
        result = self.run_batch('test-2')
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(self.calls, [])

    def test_total_budget_reserves_six_before_each_new_id(self):
        result = self.run_batch(max_ids=20, max_requests=8)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(self.calls, ['13651'])
        self.assertEqual(result['requestsThisRun'], 3)

    def test_hourly_ledger_prunes_prior_slot_between_new_requests(self):
        # The prior slot is still live at HEAD but expires before the last POST.
        prior = self.now - timedelta(minutes=58, seconds=30)
        self.ledger([prior.isoformat()])
        result = self.run_batch(max_ids=1, max_requests=6)
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(result['completedIds'], ['13651'])
        self.assertEqual(result['requestsThisRun'], 3)
        checked = self.module['verify_run'](self.root, 'test-1', **self.dependencies())
        self.assertEqual(checked['verifiedRequestSlots'], 3)

    def test_only_attested_blocked_run_skips_valid_uncommitted_item(self):
        def fail_after_valid_raw(identifier, folder, limiter, *args, **kwargs):
            self.transport(identifier, folder, limiter, *args, **kwargs)
            if identifier == 'A000001':
                raise RuntimeError('item ledger transition differs')

        blocked = self.run_batch(transport=fail_after_valid_raw)
        self.assertEqual(blocked['phase'], 'blocked')
        self.assertEqual(blocked['completedIds'], ['13651'])
        self.assertEqual(blocked['requestsThisRun'], 6)
        with self.assertRaisesRegex(RuntimeError, 'blocked|incomplete'):
            self.module['check'](self.root, **self.dependencies())

        run = self.root.parent / 'mca-detail-collection/runs/test-1'
        item = run / 'items/A000001'
        self.assertFalse((item / 'receipt.json').exists())
        status_raw, status = self.module['read'](run / 'status.json')
        plan_raw, plan = self.module['read'](run / 'plan.json')
        after = json.loads((item / 'ledger-after.json').read_bytes())
        candidate = {'schemaVersion': 1, 'kind': 'mca-detail-item-receipt',
                     'institutionId': 'A000001',
                     'startedAtUtc': after['requestStartedAtUtc'][-3],
                     'endedAtUtc': status['endedAtUtc'], 'requestSlots': 3,
                     'filesSha256': self.module['inventory'](item),
                     **self.module['FLAGS']}
        queue = self.module['checked_queue'](self.root, self.queue_builder)
        self.assertEqual(self.module['verify_item'](item, queue, 'A000001', candidate), 3)
        attestation = {'schemaVersion': 1, 'kind': 'mca-detail-blocked-run-salvage',
                       'runId': 'test-1',
                       'blockedStatusSha256': digest(status_raw),
                       'planSha256': digest(plan_raw),
                       'runFilesSha256': self.module['inventory'](run),
                       'queueSourceInventorySha256': queue['sourceInventorySha256'],
                       'verifiedIds': ['13651', 'A000001'],
                       'verifiedRequestSlots': 6,
                       'candidateReceipt': candidate, **self.module['FLAGS']}
        salvage = self.root.parent / 'mca-detail-collection/salvages/test-1.json'
        self.put(salvage, attestation)
        proof = self.module['verify_salvage'](self.root, 'test-1', queue)
        self.assertEqual(proof['verifiedIds'], ['13651', 'A000001'])
        self.assertEqual(self.module['check'](self.root, **self.dependencies())['pendingIds'], 1)
        # New official list pages may grow the queue without changing the
        # saved source page that proves either salvaged identifier.
        self.queue['sourceInventorySha256'] = 'f' * 64
        self.queue['sourceFirstPageManifestSha256'] = 'e' * 64
        self.assertEqual(self.module['check'](self.root, **self.dependencies())['pendingIds'], 1)
        self.assertEqual(self.run_batch('test-2', max_ids=1, max_requests=6)['phase'],
                         'finished')
        self.assertEqual(self.calls, ['13651', 'A000001', 'B000002'])
        (item / 'details/A000001.json').write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|inventory|detail|salvage'):
            self.module['check'](self.root, **self.dependencies())

    def test_error_stops_batch_and_blocks_future_run(self):
        def fail(identifier, folder, limiter, *args, **kwargs):
            self.calls.append(identifier)
            limiter.wait()
            self.put(folder / 'clock-events/forbidden.json', {
                'httpStatus': 403, 'kind': 'clock-head', 'category': 'http_403'})
            raise RuntimeError('HTTP 403')
        result = self.run_batch(transport=fail)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['requestsThisRun'], 1)
        self.assertEqual(self.calls, ['13651'])
        self.assertTrue((self.root / 'rate-limit.json').is_file())
        with self.assertRaisesRegex(RuntimeError, 'blocked|incomplete|cooldown'):
            self.run_batch('test-2')
        self.assertEqual(self.calls, ['13651'])

    def test_source_drift_and_bad_response_identity_never_commit(self):
        def drift(*args, **kwargs):
            self.transport(*args, **kwargs)
            (self.root / 'pages/first.json').write_bytes(b'changed')
        result = self.run_batch(transport=drift)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedIds'], [])
        self.assertEqual(len(self.calls), 1)

    def test_invalid_identity_is_audited_before_receipt_commit(self):
        def invalid(identifier, folder, *args, **kwargs):
            self.transport(identifier, folder, *args, **kwargs)
            path = folder / f'detail-checkpoints/{identifier}/orgBaseDetail.json'
            value = json.loads(path.read_bytes())
            value['response']['data'].pop('axbe0001')
            body = raw(value['response'])
            value.update(rawBodyBase64=base64.b64encode(body).decode(), responseSha256=digest(body))
            self.put(path, value)
            combined_path = folder / f'details/{identifier}.json'
            combined = json.loads(combined_path.read_bytes())
            combined['endpoints']['orgBaseDetail'] = value
            self.put(combined_path, combined)
        result = self.run_batch(transport=invalid)
        self.assertEqual(result['phase'], 'blocked')
        folder = self.root.parent / 'mca-detail-collection/runs/test-1'
        self.assertFalse((folder / 'items/13651/receipt.json').exists())
        self.assertFalse((folder / 'receipt.json').exists())

    def test_ledger_snapshot_preserves_original_bytes(self):
        path = self.root / 'hourly-request-budget.json'
        original = json.dumps(json.loads(path.read_bytes()), indent=2).encode() + b'\n'
        path.write_bytes(original)
        self.run_batch(max_ids=1)
        copied = self.root.parent / 'mca-detail-collection/runs/test-1/items/13651/ledger-before.json'
        self.assertEqual(copied.read_bytes(), original)

    def test_running_verification_only_covers_committed_completed_prefix(self):
        self.run_batch(max_ids=1)
        folder = self.root.parent / 'mca-detail-collection/runs/test-1'
        (folder / 'receipt.json').unlink()
        status = json.loads((folder / 'status.json').read_bytes())
        status.update(phase='running', endedAtUtc=None)
        self.put(folder / 'status.json', status)
        result = self.module['verify_run'](self.root, 'test-1', **self.dependencies())
        self.assertFalse(result['runCommitted'])
        self.assertEqual(result['completedIds'], ['13651'])
        with self.assertRaisesRegex(RuntimeError, 'incomplete|blocked'):
            self.run_batch('test-2')

    def test_raw_tamper_and_half_write_are_rejected(self):
        self.run_batch(max_ids=1)
        folder = self.root.parent / 'mca-detail-collection/runs/test-1'
        path = folder / 'items/13651/detail-checkpoints/13651/orgBaseDetail.json'
        path.write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|hash|receipt'):
            self.module['verify_run'](self.root, 'test-1', **self.dependencies())
        with self.assertRaisesRegex(RuntimeError, 'SHA|hash|receipt'):
            self.run_batch('test-2')

    def test_limits_and_production_injection_are_rejected_before_network(self):
        for limits in ({'max_ids': 21}, {'max_requests': 61}, {'max_ids': True}):
            with self.subTest(limits=limits):
                with self.assertRaisesRegex((ValueError, RuntimeError), 'bound|limit'):
                    self.run_batch(**limits)
        with self.assertRaisesRegex(RuntimeError, 'production|replace'):
            self.module['run_batch'](self.module['ROOT'], run_id='unsafe', max_ids=1,
                max_requests=6, transport=self.transport)
        with self.assertRaisesRegex(RuntimeError, 'temporary|fake|transport'):
            self.module['run_batch'](self.root, run_id='unsafe', max_ids=1, max_requests=6)

    def test_runtime_gate_blocks_old_tasks_or_other_process_at_each_boundary(self):
        for bad_call in (1, 2, 3, 4):
            with self.subTest(bad_call=bad_call):
                self.isolate_case(f'gate-{bad_call}')
                self.calls.clear()
                self.runtime_checks.clear()
                calls = 0
                def observer():
                    nonlocal calls
                    calls += 1
                    result = self.observe_runtime()
                    if calls == bad_call:
                        if bad_call == 2:
                            result['processes'] = [{'pid': 123}]
                        else:
                            first = next(iter(result['tasks']))
                            result['tasks'][first] = 'Ready'
                    return result
                result = None
                try:
                    result = self.run_batch(f'blocked-{bad_call}', runtime_observer=observer)
                except RuntimeError as error:
                    self.assertIn('runtime', str(error))
                if bad_call <= 3:
                    self.assertEqual(self.calls, [])
                else:
                    self.assertEqual(self.calls, ['13651'])
                if result is not None:
                    self.assertEqual(result['phase'], 'blocked')
                folder = self.root.parent / f'mca-detail-collection/runs/blocked-{bad_call}'
                if folder.exists():
                    status = json.loads((folder / 'status.json').read_bytes())
                    self.assertEqual(status['phase'], 'blocked')

    def test_plan_or_initial_status_write_failure_leaves_blocked_status(self):
        original = self.module['run_batch'].__globals__['write']
        for target_name in ('plan.json', 'status.json'):
            with self.subTest(target_name=target_name):
                self.isolate_case(f'write-{target_name.split(".")[0]}')
                def fail_once(path, value):
                    if path.name == target_name:
                        raise OSError(f'{target_name} disk error')
                    return original(path, value)
                run_id = 'half-' + target_name.split('.')[0]
                with patch.dict(self.module['run_batch'].__globals__, {'write': fail_once}):
                    result = self.run_batch(run_id)
                self.assertEqual(result['phase'], 'blocked')
                self.assertIn('disk error', result['error'])
                folder = self.root.parent / 'mca-detail-collection/runs' / run_id
                self.assertEqual(json.loads((folder / 'status.json').read_bytes())['phase'], 'blocked')
                self.assertFalse((folder / 'receipt.json').exists())
                self.assertEqual(self.calls, [])

    def test_secondary_diagnostic_error_preserves_first_failure_and_slots(self):
        def fail(identifier, folder, limiter, *args, **kwargs):
            self.calls.append(identifier)
            limiter.wait()
            path = folder / 'errors/bad.json'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'not JSON')
            raise RuntimeError('original HTTP 429')
        result = self.run_batch(transport=fail)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('original HTTP 429', result['error'])
        self.assertEqual(result['requestsThisRun'], 1)
        self.assertIn('auxiliary', result['auxiliaryError'].lower())
        status = self.root.parent / 'mca-detail-collection/runs/test-1/status.json'
        saved = json.loads(status.read_bytes())
        self.assertEqual(saved['error'], result['error'])
        self.assertEqual(saved['requestsThisRun'], 1)
        frozen = self.root.parent / 'mca-detail-collection/runs/test-1/items/13651/ledger-after.json'
        self.assertEqual(frozen.read_bytes(),
                         (self.root / 'hourly-request-budget.json').read_bytes())

    def test_failure_does_not_overwrite_preexisting_ledger_after(self):
        existing = raw({'schemaVersion': 1, 'windowSeconds': 3600,
                        'limit': 60, 'requestStartedAtUtc': []})
        def fail(identifier, folder, limiter, *args, **kwargs):
            self.calls.append(identifier)
            limiter.wait()
            path = folder / 'ledger-after.json'
            path.write_bytes(existing)
            raise RuntimeError('original transport failure')
        result = self.run_batch(transport=fail)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('original transport failure', result['error'])
        self.assertIn('ledger-after', result['auxiliaryError'])
        frozen = self.root.parent / 'mca-detail-collection/runs/test-1/items/13651/ledger-after.json'
        self.assertEqual(frozen.read_bytes(), existing)


if __name__ == '__main__':
    unittest.main()
