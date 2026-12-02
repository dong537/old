"""Offline behavior tests for the bounded observed-detail scheduler."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-observed-auto.py'))
SHA = 'a' * 64


class FakeCore:
    def __init__(self, root, *, total=3, completed=0, slots=30):
        self.root = root
        self.total = total
        self.completed = completed
        self.slots = slots
        self.live = False
        self.block = False
        self.events = []
        self.statuses = {}
        self.source_sha = SHA

    def quiet_runtime(self):
        self.events.append('quiet_runtime')
        if self.live:
            raise RuntimeError('collector process present')

    def checked_queue(self, root):
        self.events.append('checked_queue')
        return {'sourceInventorySha256': self.source_sha,
                'uniqueIdCount': self.total}

    def check(self, root):
        self.events.append('check')
        return {'phase': 'ready' if self.slots >= 6 else 'waiting_capacity',
                'observedIds': self.total, 'completedIds': self.completed,
                'pendingIds': self.total - self.completed,
                'availableHourlySlots': self.slots,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}

    def run_batch(self, root, *, run_id, max_ids, max_requests):
        self.events.append('run_batch')
        self.calls.append((run_id, max_ids, max_requests))
        if self.block:
            return {'phase': 'blocked', 'runId': run_id,
                    'error': 'RuntimeError: HTTP 429'}
        n = min(max_ids, self.total - self.completed,
                max_requests // 3, self.slots // 3)
        prior = self.completed
        self.completed += n
        self.slots -= n * 3
        folder = self.root.parent / 'mca-detail-collection' / 'runs' / run_id
        folder.mkdir(parents=True)
        (folder / 'receipt.json').write_bytes(b'{"sealed":true}\n')
        status = {'phase': 'finished', 'runId': run_id,
                  'completedIds': [f'ID{i}' for i in range(prior, prior + n)],
                  'requestsThisRun': n * 3, 'verified': True,
                  'runCommitted': True}
        self.statuses[run_id] = status
        return status

    def verify_run(self, root, run_id):
        self.events.append('verify_run')
        return dict(self.statuses[run_id])

    def as_dict(self):
        self.calls = []
        return {name: getattr(self, name) for name in
                ('quiet_runtime', 'checked_queue', 'check',
                 'run_batch', 'verify_run')}


class ObservedDetailAutoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = self.root / 'newdata'
        self.target.mkdir()
        (self.target / 'latest.json').write_bytes(b'{"old":true}\n')
        self.scheduler_id = 'detailauto-20261120-test1'
        self.core = FakeCore(self.source)
        self.core_dict = self.core.as_dict()
        self.sleeps = []
        self.synced = []
        self.audits = []

    def auditor(self, source, target, core):
        self.audits.append((source, target))
        return {'verified': True, 'snapshotSha256': SHA}

    def syncer(self, source, target):
        self.core.events.append('sync')
        self.synced.append((source, target))
        return {'syncSha': SHA, 'verifySha': SHA, 'verified': True}

    def sleeper(self, seconds):
        self.sleeps.append(seconds)

    def scheduler_folder(self):
        return (self.root / 'mca-detail-collection' / 'schedulers' /
                self.scheduler_id)

    def run_offline(self, **kwargs):
        mirror_auditor = kwargs.pop('mirror_auditor', self.auditor)
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            return MODULE['run_scheduler'](
                self.source, self.target, self.scheduler_id,
                core=self.core_dict, syncer=self.syncer, sleeper=self.sleeper,
                controller_lock=lambda root: nullcontext(),
                clock=lambda: datetime(2026, 11, 20, tzinfo=timezone.utc),
                mirror_auditor=mirror_auditor,
                **kwargs)

    def test_live_collector_blocks_before_scheduler_status_exists(self):
        self.core.live = True
        with self.assertRaisesRegex(RuntimeError, 'collector process'):
            self.run_offline(max_batches=1)
        self.assertFalse(self.scheduler_folder().exists())
        self.assertNotIn('run_batch', self.core.events)
        self.assertEqual(self.audits, [])

    def test_unaccepted_or_unsynced_prior_run_blocks_before_status(self):
        def reject_mirror(source, target, core):
            raise RuntimeError('prior detail run not mirrored')

        with self.assertRaisesRegex(RuntimeError, 'not mirrored'):
            MODULE['run_scheduler'](
                self.source, self.target, self.scheduler_id, 1,
                core=self.core_dict, syncer=self.syncer, sleeper=self.sleeper,
                controller_lock=lambda root: nullcontext(),
                clock=lambda: datetime(2026, 11, 20, tzinfo=timezone.utc),
                mirror_auditor=reject_mirror)
        self.assertFalse(self.scheduler_folder().exists())
        self.assertNotIn('run_batch', self.core.events)

    def test_actual_mirror_audit_rejects_new_receipt_not_in_snapshot(self):
        mirror = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))
        run_id = 'manual-1'
        folder = (self.root / 'mca-detail-collection' / 'runs' / run_id /
                  'items' / 'TEST001')
        folder.mkdir(parents=True)
        source_raw = b'{"source":1}\n'
        (folder / 'source.json').write_bytes(source_raw)
        (folder / 'receipt.json').write_bytes(json.dumps({
            'kind': 'mca-detail-item-receipt', 'institutionId': 'TEST001',
            'filesSha256': {'source.json': MODULE['digest'](source_raw)}}).encode())
        mirror['sync_committed_details'](
            self.source, self.target,
            verifier=lambda root, rid: {'runId': rid, 'phase': 'finished',
                                         'completedIds': ['TEST001']})
        completed = ['TEST001']
        core = {'verify_run': lambda root, rid: {'completedIds': completed}}
        report = MODULE['audit_existing_mirror'](self.source, self.target, core)
        self.assertTrue(report['verified'])
        completed.append('TEST002')
        with self.assertRaisesRegex(RuntimeError, 'not mirrored'):
            MODULE['audit_existing_mirror'](self.source, self.target, core)

    def test_successful_batch_verifies_child_and_mirrors_before_checkpoint(self):
        report = self.run_offline(max_batches=1)
        saved = json.loads((self.scheduler_folder() / 'status.json').read_bytes())
        self.assertEqual(report['phase'], 'observed_queue_exhausted')
        self.assertEqual(saved['completedBatches'], 1)
        self.assertEqual(saved['completedIds'], 3)
        self.assertEqual(saved['pendingIds'], 0)
        self.assertEqual(saved['batches'][0]['newlyCompleted'], 3)
        self.assertEqual(saved['batches'][0]['snapshotSha256'], SHA)
        self.assertEqual(self.core.calls, [(self.scheduler_id + '-0001', 5, 30)])
        self.assertLess(self.core.events.index('run_batch'),
                        self.core.events.index('verify_run'))
        self.assertLess(self.core.events.index('verify_run'),
                        self.core.events.index('sync'))
        self.assertEqual(self.synced, [(self.source.resolve(), self.target.resolve())])
        self.assertEqual(len(self.audits), 2)
        self.assertFalse(saved['nationalComplete'])
        self.assertFalse(saved['snapshotVerified'])
        self.assertFalse(saved['publishable'])
        self.assertEqual(list(self.scheduler_folder().glob('.status-*')), [])

    def test_capacity_waits_locally_then_rechecks_without_using_child_id(self):
        self.core.slots = 0

        def release_after_wait(seconds):
            self.sleeps.append(seconds)
            self.core.slots = 30

        self.sleeper = release_after_wait
        report = self.run_offline(max_batches=1)
        self.assertEqual(report['completedBatches'], 1)
        self.assertEqual(self.sleeps, [60])
        self.assertGreaterEqual(self.core.events.count('check'), 3)
        self.assertEqual(len(self.core.calls), 1)

    def test_persistent_capacity_shortage_exits_after_one_local_recheck(self):
        self.core.slots = 0
        report = self.run_offline(max_batches=3)
        self.assertEqual(report['phase'], 'waiting_capacity')
        self.assertEqual(report['completedBatches'], 0)
        self.assertEqual(self.sleeps, [60])
        self.assertEqual(self.core.calls, [])
        self.assertFalse(report['nationalComplete'])

    def test_capacity_lost_inside_child_does_not_claim_batch_limit_progress(self):
        def empty_child(root, *, run_id, max_ids, max_requests):
            self.core.events.append('run_batch')
            self.core.calls.append((run_id, max_ids, max_requests))
            self.core.slots = 0
            folder = self.root / 'mca-detail-collection' / 'runs' / run_id
            folder.mkdir(parents=True)
            (folder / 'receipt.json').write_bytes(b'{"sealed":true}\n')
            status = {'phase': 'waiting_capacity', 'runId': run_id,
                      'completedIds': [], 'requestsThisRun': 0,
                      'verified': True, 'runCommitted': True}
            self.core.statuses[run_id] = status
            return status

        self.core_dict['run_batch'] = empty_child
        report = self.run_offline(max_batches=1)
        self.assertEqual(report['phase'], 'waiting_capacity')
        self.assertEqual(report['completedBatches'], 1)
        self.assertEqual(report['pendingIds'], 3)

    def test_clean_exhaustion_is_not_national_completion(self):
        self.core.total = 0
        report = self.run_offline(max_batches=2)
        self.assertEqual(report['phase'], 'observed_queue_exhausted')
        self.assertEqual(report['completedBatches'], 0)
        self.assertFalse(report['nationalComplete'])
        self.assertNotIn('run_batch', self.core.events)

    def test_blocked_child_stops_without_sync_or_new_child(self):
        self.core.block = True
        report = self.run_offline(max_batches=3)
        self.assertEqual(report['phase'], 'blocked')
        self.assertEqual(len(self.core.calls), 1)
        self.assertEqual(self.synced, [])
        self.assertEqual(json.loads((self.scheduler_folder() / 'status.json').read_bytes())['phase'],
                         'blocked')

    def test_source_drift_after_capacity_wait_blocks(self):
        self.core.slots = 0

        def drift(seconds):
            self.core.slots = 30
            self.core.source_sha = 'b' * 64

        self.sleeper = drift
        report = self.run_offline(max_batches=1)
        self.assertEqual(report['phase'], 'blocked')
        self.assertEqual(self.core.calls, [])

    def test_sync_sha_mismatch_blocks_and_keeps_child_id_consumed(self):
        def bad_sync(source, target):
            return {'syncSha': SHA, 'verifySha': 'b' * 64, 'verified': True}

        self.syncer = bad_sync
        report = self.run_offline(max_batches=2)
        self.assertEqual(report['phase'], 'blocked')
        self.assertEqual(len(self.core.calls), 1)
        self.assertTrue((self.source.parent / 'mca-detail-collection' / 'runs' /
                         (self.scheduler_id + '-0001')).exists())
        with self.assertRaises((FileExistsError, RuntimeError)):
            self.run_offline(max_batches=2)
        self.assertEqual(len(self.core.calls), 1)

    def test_post_sync_audit_rejects_missing_new_receipt(self):
        calls = []

        def auditor(source, target, core):
            calls.append((source, target))
            if len(calls) == 2:
                raise RuntimeError('new receipt missing from mirror')
            return {'verified': True, 'snapshotSha256': SHA}

        report = self.run_offline(max_batches=1, mirror_auditor=auditor)
        self.assertEqual(report['phase'], 'blocked')
        self.assertIn('new receipt missing', report['error'])
        self.assertEqual(report['completedBatches'], 0)
        self.assertEqual(len(self.core.calls), 1)
        self.assertEqual(len(self.synced), 1)
        self.assertEqual(len(calls), 2)

    def test_post_sync_audit_sha_mismatch_blocks(self):
        calls = []

        def auditor(source, target, core):
            calls.append((source, target))
            return {'verified': True, 'snapshotSha256': SHA if len(calls) == 1 else 'b' * 64}

        report = self.run_offline(max_batches=1, mirror_auditor=auditor)
        self.assertEqual(report['phase'], 'blocked')
        self.assertIn('snapshot SHA', report['error'])
        self.assertEqual(report['completedBatches'], 0)
        self.assertEqual(len(calls), 2)

    def test_old_newdata_pointer_change_blocks(self):
        def bad_sync(source, target):
            (self.target / 'latest.json').write_bytes(b'{"changed":true}\n')
            return {'syncSha': SHA, 'verifySha': SHA, 'verified': True}

        self.syncer = bad_sync
        report = self.run_offline(max_batches=1)
        self.assertEqual(report['phase'], 'blocked')

    def test_two_batches_use_distinct_ids_and_pause_between_them(self):
        self.core.total = 2
        report = self.run_offline(max_batches=2, max_ids=1)
        self.assertEqual(report['phase'], 'observed_queue_exhausted')
        self.assertEqual(report['completedBatches'], 2)
        self.assertEqual([call[0] for call in self.core.calls],
                         [self.scheduler_id + '-0001', self.scheduler_id + '-0002'])
        self.assertEqual(self.sleeps, [300])
        self.assertEqual(len(self.synced), 2)

    def test_offline_sync_cli_uses_existing_write_and_verify_commands(self):
        calls = []
        reports = iter(({'snapshotSha256': SHA},
                        {'snapshotSha256': SHA, 'verified': True}))

        def local_process(command, **kwargs):
            calls.append(command)
            self.assertEqual(command[1], str(MODULE['SYNC_PATH']))
            self.assertEqual(command[-4:], ['--source', str(self.source),
                                             '--target', str(self.target)])
            return SimpleNamespace(returncode=0, stdout=json.dumps(next(reports)))

        with patch.object(MODULE['subprocess'], 'run', side_effect=local_process):
            with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
                report = MODULE['sync_cli'](self.source, self.target)
        self.assertEqual([command[2] for command in calls],
                         ['--committed-details', '--verify-committed-details'])
        self.assertTrue(report['verified'])
        self.assertEqual(report['syncSha'], SHA)

    def test_offline_sync_cli_failure_names_stage_and_exit_code_without_payload(self):
        for failed_flag, code in (('--committed-details', 17),
                                  ('--verify-committed-details', 23)):
            with self.subTest(failed_flag=failed_flag):
                calls = []

                def local_process(command, **kwargs):
                    calls.append(command[2])
                    if command[2] == failed_flag:
                        return SimpleNamespace(returncode=code,
                                               stdout='private response',
                                               stderr='private contact')
                    return SimpleNamespace(returncode=0,
                                           stdout=json.dumps({'snapshotSha256': SHA}),
                                           stderr='')

                with patch.object(MODULE['subprocess'], 'run', side_effect=local_process):
                    with patch.object(socket, 'socket',
                                      side_effect=AssertionError('network forbidden')):
                        with self.assertRaises(RuntimeError) as captured:
                            MODULE['sync_cli'](self.source, self.target)
                message = str(captured.exception)
                self.assertIn(failed_flag, message)
                self.assertIn(str(code), message)
                self.assertNotIn('private response', message)
                self.assertNotIn('private contact', message)


if __name__ == '__main__':
    unittest.main()
