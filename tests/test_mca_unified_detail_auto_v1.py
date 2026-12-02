"""Offline behavior checks for the serial unified detail controller."""
from contextlib import contextmanager
import json
from pathlib import Path
import runpy
import socket
import unittest
from unittest.mock import patch

import test_mca_unified_detail_raw_v1 as raw_fixture


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-unified-detail-auto-v1.py'
SNAPSHOT = raw_fixture.SNAPSHOT
PREFIX = 'unifieddetail-20261120'


class UnifiedDetailAutoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw_fixture.UnifiedRawDetailTests.setUpClass()
        with patch.object(socket.socket, 'connect',
                          side_effect=AssertionError('offline only')), \
             patch.object(socket, 'create_connection',
                          side_effect=AssertionError('offline only')):
            cls.auto = runpy.run_path(str(SCRIPT), run_name='unified_auto_test')

    def setUp(self):
        self.fixture = raw_fixture.UnifiedRawDetailTests(
            'test_check_is_read_only_and_skips_historical_ids')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.sleeps = []

    @contextmanager
    def locker(self, _folder):
        yield

    def sleeper(self, seconds):
        self.sleeps.append(seconds)

    def child(self, root, *, snapshot_id, run_id, max_ids, max_requests,
              transport=None):
        fixture = self.fixture
        return fixture.module['run_batch'](
            root, snapshot_id=snapshot_id, run_id=run_id,
            max_ids=max_ids, max_requests=max_requests,
            history_loader=fixture.historical,
            transport=transport or fixture.transport,
            limiter_factory=fixture.limiter_factory,
            lockers=fixture.lockers(), clock=lambda: fixture.now,
            runtime_observer=fixture.observe_runtime)

    def run_auto(self, **overrides):
        options = {'snapshot_id': SNAPSHOT, 'prefix': PREFIX,
                   'max_batches': 3, 'max_idle_seconds': 0,
                   'batch': self.child, 'capacity': lambda _root: 60,
                   'locker': self.locker, 'sleeper': self.sleeper}
        options.update(overrides)
        return self.auto['run_controller'](self.fixture.root, **options)

    def test_collects_once_then_resumes_from_sealed_run(self):
        first = self.run_auto()
        self.assertEqual((first['phase'], first['completedBatches'],
                          first['newRawCompletedIds'], first['requestSlots']),
                         ('observed_scope_exhausted', 1, 2, 6))
        self.assertEqual(self.fixture.calls, [raw_fixture.IDS[0],
                                               raw_fixture.IDS[2]])
        second = self.run_auto()
        self.assertEqual((second['phase'], second['completedBatches']),
                         ('observed_scope_exhausted', 1))
        self.assertEqual(len(self.fixture.calls), 2)

    def test_stop_file_halts_at_batch_boundary_and_resume_keeps_id(self):
        stop = (self.fixture.root.parent /
                'mca-unified-detail-raw-v1/auto' / (PREFIX + '.stop'))

        def child_then_stop(*args, **kwargs):
            result = self.child(*args, **kwargs)
            stop.write_text('stop\n', encoding='utf-8')
            return result

        stopped = self.run_auto(batch=child_then_stop)
        self.assertEqual((stopped['phase'], stopped['completedBatches']),
                         ('stopped', 1))
        self.assertTrue(stop.is_file())
        self.assertEqual(len(self.fixture.calls), 2)
        stop.unlink()
        resumed = self.run_auto()
        self.assertEqual(resumed['phase'], 'observed_scope_exhausted')
        self.assertEqual(resumed['nextBatch'], 2)
        self.assertEqual(len(self.fixture.calls), 2)

    def test_budget_waits_without_creating_a_child_run(self):
        result = self.run_auto(capacity=lambda _root: 5)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(result['completedBatches'], 0)
        self.assertEqual(self.fixture.calls, [])
        self.assertFalse((self.fixture.root.parent /
                          'mca-unified-detail-raw-v1/runs').exists())

    def test_blocked_child_stops_and_cannot_be_skipped(self):
        def forbidden(identifier, folder, limiter, *_args, **_kwargs):
            self.fixture.calls.append(identifier)
            limiter.wait()
            self.fixture.put(folder / 'clock-events/forbidden.json', {
                'kind': 'clock-head', 'category': 'http_429',
                'httpStatus': 429})
            raise RuntimeError('HTTP 429')

        def bad_child(*args, **kwargs):
            return self.child(*args, **kwargs, transport=forbidden)

        result = self.run_auto(batch=bad_child)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedBatches'], 0)
        self.assertEqual(self.fixture.calls, [raw_fixture.IDS[0]])
        with self.assertRaisesRegex(RuntimeError, 'blocked|incomplete'):
            self.run_auto()
        self.assertEqual(len(self.fixture.calls), 1)

    def test_gap_or_changed_snapshot_rejects_resume(self):
        runs = self.fixture.root.parent / 'mca-unified-detail-raw-v1/runs'
        (runs / f'{PREFIX}-0002').mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, 'gap'):
            self.run_auto()
        (runs / f'{PREFIX}-0002').rmdir()
        self.run_auto()
        other = 'unifiedqueue-20261120-0002'
        original = (self.fixture.root /
                    f'national-unified-detail-queue-v1/snapshots/{SNAPSHOT}')
        target = original.parent / other
        self.fixture.put(target / 'queue.json', self.fixture.queue)
        self.fixture.put(target / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-unified-detail-queue-receipt',
            'snapshotId': other,
            'rootSnapshotId': self.fixture.queue['rootSnapshotId'],
            'queueSha256': raw_fixture.sha((target / 'queue.json').read_bytes()),
            **raw_fixture.FLAGS})
        with self.assertRaisesRegex(RuntimeError, 'another snapshot'):
            self.run_auto(snapshot_id=other)
        self.assertEqual(len(self.fixture.calls), 2)

    def test_corrupted_sealed_detail_rejects_resume(self):
        self.run_auto()
        path = (self.fixture.root.parent /
                f'mca-unified-detail-raw-v1/runs/{PREFIX}-0001/items/'
                f'{raw_fixture.IDS[0]}/details/{raw_fixture.IDS[0]}.json')
        path.write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'receipt|SHA|inventory'):
            self.run_auto()
        self.assertEqual(len(self.fixture.calls), 2)

    def test_production_dependency_replacement_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'production'):
            self.auto['run_controller'](
                self.auto['ROOT'], snapshot_id=SNAPSHOT,
                prefix=PREFIX, batch=self.child)


if __name__ == '__main__':
    unittest.main()
