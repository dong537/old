"""Offline behavior checks for the four-lane MCA controller."""
from __future__ import annotations

from contextlib import nullcontext, redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleaved-controller-v1.py'))
PROBE = runpy.run_path(str(PROJECT / 'scripts/mca-windows-probe-v5.py'))
SHA = 'a' * 64
OTHER_SHA = 'b' * 64


class FakeModules:
    def __init__(self, *, first=1, followup=1, legacy=1, newpage=1,
                 slots=30):
        self.pending = {'first': first, 'followup': followup,
                        'legacy_detail': legacy, 'newpage_detail': newpage}
        self.done = {name: 0 for name in self.pending}
        self.slots = slots
        self.events = []
        self.block_lane = None
        self.bad_mirror = False
        self.bad_old_mirror = False
        self.new_receipts = {}
        self.quiet_calls = 0
        self.fail_quiet_at = None
        self.quiet_failure = None
        self.attestation_valid = False

    def quiet_runtime(self):
        self.quiet_calls += 1
        self.events.append('quiet')
        if self.quiet_calls == self.fail_quiet_at:
            raise self.quiet_failure

    def core_check(self, source):
        return {'phase': 'ready' if self.slots >= 6 else 'waiting_capacity',
                'observedIds': self.pending['legacy_detail'] + self.done['legacy_detail'],
                'completedIds': self.done['legacy_detail'],
                'pendingIds': self.pending['legacy_detail'],
                'availableHourlySlots': self.slots,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}

    def checked_queue(self, source):
        return {'sourceInventorySha256': SHA}

    def area_check(self, source):
        return {'phase': 'ready', 'sourceSeedSha256': SHA,
                'observedFirstPages': self.done['first'],
                'pendingFirstPages': self.pending['first'],
                'observedFollowupPages': self.done['followup'],
                'pendingFollowupPages': self.pending['followup'],
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}

    def new_check(self, source):
        return {'phase': 'ready' if self.slots >= 6 else 'waiting_capacity',
                'observedIds': self.pending['newpage_detail'] + self.done['newpage_detail'],
                'completedIds': self.done['newpage_detail'],
                'pendingIds': self.pending['newpage_detail'],
                'availableHourlySlots': self.slots,
                'candidateInventorySha256': SHA,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}

    def area_run(self, source, *, run_id, lane, max_pages, max_requests):
        assert max_pages == 5 and max_requests == 12
        self.events.append('run:' + lane)
        if self.block_lane == lane:
            return {'phase': 'blocked', 'completedPages': [],
                    'requestsThisRun': 1}
        self.pending[lane] -= 1
        self.done[lane] += 1
        return {'phase': 'finished', 'completedPages': ['370500000000:1'],
                'requestsThisRun': 2}

    def auto_run(self, source, target, identifier, batches, *, max_ids,
                 max_requests):
        assert batches == 1 and max_ids == 5 and max_requests == 30
        self.events.append('run:legacy_detail')
        if self.block_lane == 'legacy_detail':
            return {'phase': 'blocked', 'batches': []}
        self.pending['legacy_detail'] -= 1
        self.done['legacy_detail'] += 1
        return {'phase': 'batch_limit_reached', 'batches': [{
            'newlyCompleted': 1, 'requestSlots': 3,
            'snapshotSha256': SHA}]}

    def new_run(self, source, *, run_id, max_ids, max_requests):
        assert max_ids == 5 and max_requests == 30
        self.events.append('run:newpage_detail')
        if self.block_lane == 'newpage_detail':
            return {'phase': 'blocked', 'completedIds': []}
        self.pending['newpage_detail'] -= 1
        self.done['newpage_detail'] += 1
        identifier = f'NEW{self.done["newpage_detail"]}'
        self.new_receipts[run_id] = [identifier]
        return {'phase': 'finished', 'completedIds': [identifier]}

    def new_verify(self, source, run_id):
        self.events.append('receipt:newpage_detail')
        return {'verified': True, 'runCommitted': True,
                'completedIds': self.new_receipts[run_id],
                'verifiedRequestSlots': 3}

    def area_sync(self, source, target):
        self.events.append('sync:area')
        return {'snapshotSha256': SHA, 'unchanged': False}

    def area_verify(self, source, target):
        self.events.append('verify:area')
        return {'snapshotSha256': OTHER_SHA if self.bad_mirror else SHA,
                'verified': True}

    def old_verify(self, source, target):
        self.events.append('verify:legacy_detail')
        return {'snapshotSha256': SHA,
                'verified': not self.bad_old_mirror}

    def new_sync(self, source, target):
        self.events.append('sync:newpage_detail')
        return {'snapshotSha256': SHA, 'unchanged': False}

    def new_mirror_verify(self, source, target):
        self.events.append('verify:newpage_detail')
        return {'snapshotSha256': SHA, 'verified': True}

    def attest_verify(self, source, target, folder):
        self.events.append('attest:' + folder.name)
        if not self.attestation_valid:
            raise RuntimeError('blocked controller attestation missing')
        return {'verified': True}

    def as_dict(self):
        return {
            'core': {'quiet_runtime': self.quiet_runtime,
                     'check': self.core_check,
                     'checked_queue': self.checked_queue},
            'area': {'check': self.area_check, 'run_batch': self.area_run},
            'auto': {'run_scheduler': self.auto_run},
            'new': {'check': self.new_check, 'run_batch': self.new_run,
                    'verify_run': self.new_verify},
            'sync': {'sync_area_page_observations': self.area_sync,
                     'verify_area_page_observations': self.area_verify,
                     'verify_committed_details': self.old_verify},
            'newsync': {'sync_newpage_details': self.new_sync,
                        'verify_newpage_details': self.new_mirror_verify},
            'attest': {'verify_attestation': self.attest_verify},
        }


class InterleavedControllerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = root / 'newdata'
        self.target.mkdir()
        (self.target / 'latest.json').write_bytes(b'{"old":true}\n')
        self.fake = FakeModules()
        self.sleeps = []
        self.run_id = 'cycle-20261120-testa'

    def run_offline(self, *, max_batches=4, max_wait_seconds=0):
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            return MODULE['run_controller'](
                self.source, self.target, controller_run_id=self.run_id,
                max_batches=max_batches, max_wait_seconds=max_wait_seconds,
                modules=self.fake.as_dict(), locker=lambda root: nullcontext(),
                sleeper=self.sleeps.append,
                clock=lambda: datetime(2026, 11, 20,
                                       tzinfo=timezone.utc))

    def status(self):
        path = (self.source.parent / 'mca-interleaved-controller/runs' /
                self.run_id / 'status.json')
        return json.loads(path.read_bytes())

    def test_check_is_read_only_and_never_opens_network(self):
        pointer = (self.target / 'latest.json').read_bytes()
        controller_root = self.source.parent / 'mca-interleaved-controller'
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            result = MODULE['check_controller'](
                self.source, modules=self.fake.as_dict())
        self.assertEqual(result['phase'], 'ready')
        self.assertFalse(controller_root.exists())
        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer)
        self.assertFalse(result['nationalComplete'])
        self.assertFalse(result['snapshotVerified'])
        self.assertFalse(result['publishable'])

    def test_four_lanes_run_serially_with_mirrors_and_no_publish_claim(self):
        result = self.run_offline()
        self.assertEqual(result['phase'], 'observed_scope_exhausted')
        self.assertEqual([row['lane'] for row in result['batches']],
                         ['first', 'legacy_detail', 'newpage_detail', 'followup'])
        self.assertEqual(result['completedBatches'], 4)
        self.assertEqual(result['counts'], {name: 1 for name in MODULE['LANES']})
        self.assertEqual(self.status(), result)
        self.assertLess(self.fake.events.index('run:newpage_detail'),
                        self.fake.events.index('receipt:newpage_detail'))
        self.assertLess(self.fake.events.index('receipt:newpage_detail'),
                        self.fake.events.index('sync:newpage_detail'))
        self.assertFalse(result['nationalComplete'])
        self.assertFalse(result['snapshotVerified'])
        self.assertFalse(result['publishable'])
        self.assertEqual((self.target / 'latest.json').read_bytes(),
                         b'{"old":true}\n')

    def test_weighted_order_is_one_list_page_per_four_detail_items(self):
        self.fake = FakeModules(first=10, followup=10, legacy=20, newpage=20)
        result = self.run_offline(max_batches=15)
        self.assertEqual(result['phase'], 'batch_limit_reached')
        self.assertEqual([row['lane'] for row in result['batches']],
                         list(MODULE['ORDER']))
        self.assertEqual(sum(row['lane'] in ('first', 'followup')
                             for row in result['batches']), 3)
        self.assertEqual(sum(row['lane'] in ('legacy_detail', 'newpage_detail')
                             for row in result['batches']), 12)

    def test_low_capacity_skips_detail_but_runs_available_list(self):
        self.fake = FakeModules(first=1, followup=0, legacy=1,
                                newpage=0, slots=2)
        result = self.run_offline(max_batches=1)
        self.assertEqual(result['phase'], 'batch_limit_reached')
        self.assertEqual(result['batches'][0]['lane'], 'first')
        self.assertNotIn('run:legacy_detail', self.fake.events)

    def test_capacity_exhaustion_waits_once_then_stops_without_child(self):
        self.fake = FakeModules(first=0, followup=0, legacy=1,
                                newpage=0, slots=2)
        result = self.run_offline(max_wait_seconds=60)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(result['batches'], [])
        self.assertEqual(self.sleeps, [60])
        self.assertEqual(result['idleWaitSeconds'], 60)

    def test_blocked_child_stops_without_mirroring_or_next_lane(self):
        self.fake.block_lane = 'first'
        result = self.run_offline()
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['errorType'], 'RuntimeError')
        self.assertEqual(result['batches'], [])
        self.assertNotIn('sync:area', self.fake.events)
        self.assertNotIn('run:legacy_detail', self.fake.events)

    def test_probe_failure_after_committed_batch_keeps_safe_stage_and_reason(self):
        failure = PROBE['RuntimeProbeError'](
            'processes', 'collector_process_present', 17)
        failure.args = ('private command line must never be saved',)
        self.fake.fail_quiet_at = 5
        self.fake.quiet_failure = failure
        result = self.run_offline()
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedBatches'], 1)
        self.assertEqual(result['batches'][0]['lane'], 'first')
        self.assertEqual(result['probeStage'], 'processes')
        self.assertEqual(result['probeReason'], 'collector_process_present')
        self.assertNotIn('private command line',
                         (self.source.parent / 'mca-interleaved-controller/runs' /
                          self.run_id / 'status.json').read_text(encoding='utf-8'))
        self.assertNotIn('run:legacy_detail', self.fake.events)

    def test_non_probe_failure_keeps_probe_fields_unset(self):
        self.fake.fail_quiet_at = 5
        self.fake.quiet_failure = RuntimeError('private command line must not leak')
        result = self.run_offline()
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedBatches'], 1)
        self.assertEqual(result['errorType'], 'RuntimeError')
        self.assertIsNone(result['probeStage'])
        self.assertIsNone(result['probeReason'])
        self.assertNotIn('private command line',
                         (self.source.parent / 'mca-interleaved-controller/runs' /
                          self.run_id / 'status.json').read_text(encoding='utf-8'))

    def test_readonly_cli_probe_failure_reports_only_safe_stage_and_reason(self):
        failure = PROBE['RuntimeProbeError']('tasks', 'timeout', 15000)
        failure.args = ('private command line must never be printed',)

        def blocked():
            raise failure

        output = io.StringIO()
        with patch.dict(MODULE['main'].__globals__,
                        {'check_controller': blocked}):
            with redirect_stdout(output):
                code = MODULE['main'](['--check'])
        self.assertEqual(code, 2)
        result = json.loads(output.getvalue())
        self.assertEqual(result['probeStage'], 'tasks')
        self.assertEqual(result['probeReason'], 'timeout')
        self.assertNotIn('private command line', output.getvalue())

    def test_mirror_sha_mismatch_blocks_before_checkpoint(self):
        self.fake.bad_mirror = True
        result = self.run_offline()
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['batches'], [])
        self.assertIn('sync:area', self.fake.events)
        self.assertIn('verify:area', self.fake.events)

    def test_reused_controller_id_is_rejected(self):
        self.run_offline(max_batches=1)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.run_offline(max_batches=1)

    def test_prior_controller_receipt_detects_status_tampering(self):
        self.run_offline(max_batches=1)
        original = self.status()
        path = (self.source.parent / 'mca-interleaved-controller/runs' /
                self.run_id / 'status.json')
        original['completedBatches'] = 99
        path.write_text(json.dumps(original), encoding='utf-8')
        self.run_id = 'cycle-20261120-testb'
        with self.assertRaisesRegex(RuntimeError, 'receipt differs'):
            self.run_offline(max_batches=1)

    def test_exact_blocked_controller_needs_attestation_before_new_request(self):
        old = self.source.parent / 'mca-interleaved-controller/runs/cycle-20261120-live1'
        old.mkdir(parents=True)
        old.joinpath('status.json').write_text(json.dumps({
            'controllerRunId': old.name, 'phase': 'blocked',
            'errorType': 'RuntimeProbeError',
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}), encoding='utf-8')
        self.run_id = 'cycle-20261120-testb'
        with self.assertRaisesRegex(RuntimeError, 'attestation'):
            self.run_offline(max_batches=1)
        self.assertNotIn('run:first', self.fake.events)
        self.fake.attestation_valid = True
        result = self.run_offline(max_batches=1)
        self.assertEqual(result['phase'], 'batch_limit_reached')
        self.assertIn('attest:cycle-20261120-live1', self.fake.events)

    def test_other_blocked_controller_cannot_use_one_time_attestation(self):
        old = self.source.parent / 'mca-interleaved-controller/runs/cycle-20261120-other'
        old.mkdir(parents=True)
        old.joinpath('status.json').write_text(json.dumps({
            'controllerRunId': old.name, 'phase': 'blocked',
            'errorType': 'RuntimeProbeError',
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}), encoding='utf-8')
        self.fake.attestation_valid = True
        with self.assertRaisesRegex(RuntimeError, 'manual audit'):
            self.run_offline(max_batches=1)
        self.assertEqual(self.fake.events, [])

    def test_unverified_prior_legacy_mirror_blocks_before_new_requests(self):
        (self.source.parent / 'mca-detail-collection/runs/old-1').mkdir(
            parents=True)
        self.fake.bad_old_mirror = True
        with self.assertRaisesRegex(RuntimeError, 'prior legacy detail mirror'):
            self.run_offline(max_batches=1)
        self.assertFalse((self.source.parent / 'mca-interleaved-controller/runs' /
                          self.run_id).exists())
        self.assertNotIn('run:first', self.fake.events)

    def test_unknown_controller_cache_entry_is_not_ignored(self):
        root = self.source.parent / 'mca-interleaved-controller/runs'
        root.mkdir(parents=True)
        (root / 'stray.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'unknown controller cache'):
            self.run_offline(max_batches=1)

    def test_production_cannot_inject_fake_safety_modules(self):
        with self.assertRaisesRegex(RuntimeError, 'cannot replace'):
            MODULE['run_controller'](
                MODULE['SOURCE'], MODULE['TARGET'],
                controller_run_id=self.run_id,
                modules=self.fake.as_dict(), locker=lambda root: nullcontext(),
                sleeper=lambda seconds: None,
                clock=lambda: datetime(2026, 11, 20,
                                       tzinfo=timezone.utc))


if __name__ == '__main__':
    unittest.main()
