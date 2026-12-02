"""Offline checks for sealed nationwide detail collection."""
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
SCRIPT = PROJECT / 'scripts/run-mca-unified-detail-collection-v1.py'
SNAPSHOT = 'unifiedqueue-20261120-0001'
IDS = ('A' * 32, 'B' * 32, 'C' * 32)
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


class UnifiedRawDetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(socket.socket, 'connect',
                          side_effect=AssertionError('offline only')), \
             patch.object(socket, 'create_connection',
                          side_effect=AssertionError('offline only')):
            cls.module = runpy.run_path(str(SCRIPT), run_name='unified_raw_test')

    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect',
                     side_effect=AssertionError('offline only')).start()
        patch.object(socket, 'create_connection',
                     side_effect=AssertionError('offline only')).start()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'source'
        self.root.mkdir()
        self.now = datetime.now(timezone.utc) - timedelta(hours=6)
        self.calls, self.locks = [], []
        self.history = {IDS[1]}
        self.queue = {'schemaVersion': 1,
            'scope': 'sealed-three-lane-observed-detail-ids-only',
            'rootSnapshotId': 'rootqueue-20261120-0001',
            'rootSnapshotReceiptSha256': 'd' * 64,
            'sourceSeedSha256': 'a' * 64, 'pendingIdCount': len(IDS),
            'items': [
                {'institutionId': IDS[0], 'sourceFamilies': [
                    {'lane': 'legacy-first-page', 'sourcePages': [{'path': 'first-a'}]},
                    {'lane': 'province-root', 'sourcePages': [{'path': 'root-a'}]}]},
                {'institutionId': IDS[1], 'sourceFamilies': [
                    {'lane': 'new-area-page', 'sourcePages': [{'path': 'new-b'}]}]},
                {'institutionId': IDS[2], 'sourceFamilies': [
                    {'lane': 'province-root', 'sourcePages': [{'path': 'root-c'}]}]}],
            **FLAGS}
        folder = self.root / 'national-unified-detail-queue-v1/snapshots' / SNAPSHOT
        self.put(folder / 'queue.json', self.queue)
        self.put(folder / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-unified-detail-queue-receipt',
            'snapshotId': SNAPSHOT, 'rootSnapshotId': self.queue['rootSnapshotId'],
            'queueSha256': sha((folder / 'queue.json').read_bytes()), **FLAGS})
        self.ledger([])

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw(value))

    def ledger(self, starts):
        self.put(self.root / 'hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': starts})

    def historical(self, _root, queue):
        self.assertEqual(queue['rootSnapshotReceiptSha256'], 'd' * 64)
        return set(self.history)

    def limiter_factory(self, interval, jitter, cap, path):
        owner = self
        class Limiter:
            requests_started = 0
            blocked = threading.Event()
            block_reason = None
            cooldown_until_utc = None
            def wait(self):
                if self.requests_started >= cap:
                    raise RuntimeError('budget exceeded')
                owner.now += timedelta(seconds=61)
                state = json.loads(path.read_bytes())
                recent = [value for value in state['requestStartedAtUtc']
                          if datetime.fromisoformat(value) > owner.now - timedelta(hours=1)]
                owner.ledger(recent + [owner.now.isoformat()])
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

    def transport(self, identifier, folder, limiter, timeout, attempts,
                  *, preserve_raw):
        self.assertEqual(self.locks, ['stage', 'tree', 'site'])
        self.assertEqual((timeout, attempts, preserve_raw), (30, 1, True))
        self.calls.append(identifier)
        limiter.wait()
        self.put(folder / 'clock-events/head.json', {
            'kind': 'clock-head', 'category': 'calibrated', 'httpStatus': 200,
            'requestedAtUtc': self.now.isoformat(), 'endedAtUtc': self.now.isoformat(),
            'responseSha256': sha(b''), 'rawBodyBase64': ''})
        endpoints = {}
        for name in ('orgBaseDetail', 'yangLaoOrgDetail'):
            limiter.wait()
            response = {'code': 0, 'data': {'axbe0001': identifier}
                        if name == 'orgBaseDetail' else {}}
            body = raw(response)
            wrapper = {'httpStatus': 200,
                'request': {'url': self.module['CORE']['API_BASE'] + name,
                            'method': 'POST', 'params': {'axbe0001': identifier}},
                'response': response, 'rawBodyBase64': base64.b64encode(body).decode(),
                'responseSha256': sha(body), 'requestedAtUtc': self.now.isoformat(),
                'fetchedAtUtc': self.now.isoformat()}
            self.put(folder / f'detail-checkpoints/{identifier}/{name}.json', wrapper)
            endpoints[name] = wrapper
        self.put(folder / f'details/{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': self.now.isoformat(), 'endpoints': endpoints})

    def observe_runtime(self):
        attest = self.module['CORE']['ATTEST']
        names = (*attest['V5']['PROBE']['TASK_NAMES'], attest['TASK_NAME'])
        return {'tasks': {name: 'Disabled' for name in names}, 'processes': []}

    def run_batch(self, run_id='unifieddetail-20261120-0001', **overrides):
        options = {'history_loader': self.historical, 'transport': self.transport,
                   'limiter_factory': self.limiter_factory, 'lockers': self.lockers(),
                   'clock': lambda: self.now,
                   'runtime_observer': self.observe_runtime}
        options.update(overrides)
        return self.module['run_batch'](
            self.root, snapshot_id=SNAPSHOT, run_id=run_id,
            max_ids=2, max_requests=12, **options)

    def test_check_is_read_only_and_skips_historical_ids(self):
        status = self.module['check'](
            self.root, SNAPSHOT, history_loader=self.historical,
            clock=lambda: self.now)
        self.assertEqual((status['pendingIds'], status['historicalCompletedIds']),
                         (2, 1))
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root.parent / 'mca-unified-detail-raw-v1').exists())

    def test_run_preserves_all_sources_and_both_raw_endpoints(self):
        result = self.run_batch()
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(self.calls, [IDS[0], IDS[2]])
        self.assertEqual(result['requestsThisRun'], 6)
        folder = self.root.parent / 'mca-unified-detail-raw-v1/runs/unifieddetail-20261120-0001'
        source = json.loads((folder / 'items' / IDS[0] / 'source.json').read_bytes())
        self.assertEqual(source['sourceFamilies'],
                         self.queue['items'][0]['sourceFamilies'])
        self.assertTrue((folder / 'items' / IDS[2] / 'detail-checkpoints'
                         / IDS[2] / 'yangLaoOrgDetail.json').is_file())
        verified = self.module['verify_run'](self.root, 'unifieddetail-20261120-0001')
        self.assertEqual(verified['verifiedRequestSlots'], 6)
        status = self.module['check'](
            self.root, SNAPSHOT, history_loader=self.historical,
            clock=lambda: self.now)
        self.assertEqual(status['pendingIds'], 0)

    def test_hourly_budget_waits_without_request(self):
        self.ledger([(self.now - timedelta(minutes=55) + timedelta(seconds=61*i)).isoformat()
                     for i in range(55)])
        result = self.run_batch()
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(self.calls, [])

    def assert_forbidden_stops(self, status):
        def forbidden(identifier, folder, limiter, *args, **kwargs):
            self.calls.append(identifier)
            limiter.wait()
            self.put(folder / 'clock-events/forbidden.json', {
                'kind': 'clock-head', 'category': f'http_{status}',
                'httpStatus': status})
            raise RuntimeError(f'HTTP {status}')
        result = self.run_batch(transport=forbidden)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['requestsThisRun'], 1)
        self.assertEqual(self.calls, [IDS[0]])
        self.assertTrue((self.root / 'rate-limit.json').exists())
        with self.assertRaisesRegex(RuntimeError, 'blocked|incomplete'):
            self.run_batch(run_id='unifieddetail-20261120-0002')
        self.assertEqual(self.calls, [IDS[0]])

    def test_403_stops_and_preserves_incomplete_evidence(self):
        self.assert_forbidden_stops(403)

    def test_429_stops_and_persists_shared_cooldown(self):
        self.assert_forbidden_stops(429)
        state = json.loads((self.root / 'rate-limit.json').read_bytes())
        self.assertIn('429', state['reason'])

    def test_tampered_snapshot_fails_before_transport(self):
        path = self.root / 'national-unified-detail-queue-v1/snapshots' / SNAPSHOT / 'queue.json'
        value = json.loads(path.read_bytes())
        value['items'][0]['sourceFamilies'][0]['sourcePages'][0]['path'] = 'changed'
        path.write_bytes(raw(value))
        with self.assertRaisesRegex(RuntimeError, 'snapshot|receipt'):
            self.run_batch()
        self.assertEqual(self.calls, [])

    def test_bad_raw_identity_cannot_complete_an_item(self):
        def corrupt(identifier, folder, limiter, *args, **kwargs):
            self.transport(identifier, folder, limiter, *args, **kwargs)
            path = folder / f'detail-checkpoints/{identifier}/orgBaseDetail.json'
            value = json.loads(path.read_bytes())
            value['response']['data']['axbe0001'] = IDS[2]
            body = raw(value['response'])
            value['rawBodyBase64'] = base64.b64encode(body).decode()
            value['responseSha256'] = sha(body)
            self.put(path, value)
            combined_path = folder / f'details/{identifier}.json'
            combined = json.loads(combined_path.read_bytes())
            combined['endpoints']['orgBaseDetail'] = value
            self.put(combined_path, combined)
        result = self.run_batch(transport=corrupt)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedIds'], [])
        self.assertEqual(result['requestsThisRun'], 3)
        folder = self.root.parent / 'mca-unified-detail-raw-v1/runs/unifieddetail-20261120-0001'
        self.assertFalse((folder / 'receipt.json').exists())
        self.assertFalse((folder / 'items' / IDS[0] / 'receipt.json').exists())

    def test_history_is_rechecked_before_each_item(self):
        checks = []
        def history(_root, _queue):
            checks.append(True)
            return set(self.history) if len(checks) < 3 else set(IDS)
        result = self.run_batch(history_loader=history)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(self.calls, [IDS[0]])
        self.assertEqual(result['completedIds'], [IDS[0]])
        self.assertEqual(result['requestsThisRun'], 3)

    def test_reverification_uses_the_runs_own_frozen_snapshot(self):
        self.run_batch()
        new_id = 'unifiedqueue-20261120-0002'
        old_folder = self.root / 'national-unified-detail-queue-v1/snapshots' / SNAPSHOT
        new_folder = old_folder.parent / new_id
        new_queue = json.loads((old_folder / 'queue.json').read_bytes())
        new_queue['items'] = [new_queue['items'][-1]]
        new_queue['pendingIdCount'] = 1
        self.put(new_folder / 'queue.json', new_queue)
        self.put(new_folder / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-unified-detail-queue-receipt',
            'snapshotId': new_id, 'rootSnapshotId': new_queue['rootSnapshotId'],
            'queueSha256': sha((new_folder / 'queue.json').read_bytes()), **FLAGS})
        status = self.module['check'](
            self.root, new_id, history_loader=self.historical,
            clock=lambda: self.now)
        self.assertEqual(status['pendingIds'], 0)
        verified = self.module['verify_run'](self.root, 'unifieddetail-20261120-0001')
        self.assertTrue(verified['runCommitted'])

    def test_production_dependencies_cannot_be_injected(self):
        with self.assertRaisesRegex(RuntimeError, 'production'):
            self.module['check'](
                self.module['ROOT'], SNAPSHOT,
                history_loader=self.historical)

    def test_snapshot_drift_during_transport_is_saved_as_blocked(self):
        def drift(identifier, folder, limiter, *args, **kwargs):
            self.transport(identifier, folder, limiter, *args, **kwargs)
            queue_path = (self.root / 'national-unified-detail-queue-v1/snapshots'
                          / SNAPSHOT / 'queue.json')
            value = json.loads(queue_path.read_bytes())
            value['sourceSeedSha256'] = 'e' * 64
            queue_path.write_bytes(raw(value))
        result = self.run_batch(transport=drift)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedIds'], [])
        self.assertEqual(result['requestsThisRun'], 3)

    def test_modified_raw_after_sealing_is_rejected(self):
        self.run_batch()
        folder = self.root.parent / 'mca-unified-detail-raw-v1/runs/unifieddetail-20261120-0001'
        path = folder / 'items' / IDS[0] / 'details' / (IDS[0] + '.json')
        path.write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'receipt|SHA|inventory'):
            self.module['verify_run'](self.root, 'unifieddetail-20261120-0001')


if __name__ == '__main__':
    unittest.main()
