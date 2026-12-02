"""Offline recovery behavior; all mutable files live in temporary fixtures."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import subprocess
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-observed-0005-recovery.py'
STATE = runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'))
STATE_FIXTURE = runpy.run_path(str(PROJECT / 'tests/test_mca_interleave_state.py'))
OBSERVED_REL = 'batch-runs/observed-stage-handoff.status.json'
STAGE_REL = 'batch-runs/stage-handoff.status.json'
FAILED_REL = ('national-area-first-pages-20261119/batch-runs/'
              'firstpage-20261119-auto-0005.status.json')
RECOVERY_REL = ('national-area-first-pages-20261119/batch-runs/'
                'firstpage-20261119-auto-0005.recovery.json')
OLD_STAGE_REL = 'task-backups/stage-handoff-blocked-de29ba4c337c0ee9.json'
ENABLE_REL = 'batch-runs/interleave-enable-20261119.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Observed0005RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = STATE_FIXTURE['InterleaveStateTests']()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root.resolve()
        self.now = datetime(2026, 11, 19, 12, tzinfo=timezone.utc)
        self.save(OBSERVED_REL, {
            'schemaVersion': 1, 'phase': 'blocked',
            'checkedAtUtc': '2026-11-19T08:44:50.359789+00:00',
            'stage': None, 'reason': 'RuntimeError: first-page handoff failed or disagrees',
            'childExitCode': None, 'nationalComplete': False,
            'snapshotVerified': False, 'publishable': False,
            'knownLevel4NodeCount': None, 'coverageGaps': [],
        })
        self.original = (self.root / OBSERVED_REL).read_bytes()
        self.save('national-area-tree-seeds-20261119.json', {'seedCount': 100})
        self.seed_sha = sha((self.root / 'national-area-tree-seeds-20261119.json').read_bytes())
        self.save('area-tree-20261119/manifest.json', {
            'treeWalkComplete': True, 'pendingParentIds': [],
            'lastError': None, 'rateLimited': False,
        })
        self.save(FAILED_REL, {
            'runId': 'firstpage-20261119-auto-0005',
            'phase': 'finished', 'exitCode': 2,
            'startedAtUtc': '2026-11-19T08:42:59.131723+00:00',
            'endedAtUtc': '2026-11-19T08:44:12.290286+00:00',
            'requestsThisRun': 1, 'newlySaved': 0, 'rateLimited': False,
            'error': 'FetchError: server clock calibration failed: invalid or slow HTTP Date response',
        })
        self.save(RECOVERY_REL, {'kind': 'verified historical proof'})
        self.old_recovery_sha = sha((self.root / RECOVERY_REL).read_bytes())
        self.save(OLD_STAGE_REL, {
            'phase': 'blocked', 'firstPageExitCode': 2,
            'endedAtUtc': '2026-11-19T08:44:12.411466+00:00',
            'publishable': False,
        })
        self.credential = {'implementationSha256': STATE_FIXTURE['IMPLEMENTATION']}
        self.save(ENABLE_REL, self.credential)
        with patch.dict(self.fixture.child_cycle.__globals__, {'SEED': self.seed_sha}):
            first, detail = self.fixture.child_cycle(6, 1, 50, 1)
        checkpoint = STATE['freeze_cycle'](
            self.root, 1, first_run_id=first, detail_run_id=detail,
            implementation_sha256=self.credential['implementationSha256'],
            prior_recovery_sha256=None,
            prior_0005_recovery_sha256=self.old_recovery_sha)
        self.stage = self.fixture.waiting(checkpoint)
        self.stage.update(
            completedCycles=1, seedCount=100, firstPageBatchCeiling=200,
            priorFirstPage0005RecoverySha256=self.old_recovery_sha,
            interleaveEnableSha256=sha((self.root / ENABLE_REL).read_bytes()))
        self.save(STAGE_REL, self.stage)
        self.save('hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [],
        })
        self.save('rate-limit.json', {'cooldownUntilUtc': '2020-01-01T00:00:00+00:00'})
        self.module = None

    def save(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, sort_keys=True), encoding='utf-8')
        return path

    def load_module(self):
        self.assertTrue(SCRIPT.is_file(), 'Missing reviewed offline recovery tool')
        if self.module is None:
            self.module = runpy.run_path(str(SCRIPT))
            scope = self.module['recover'].__globals__
            case = {**scope['CASE'],
                    'observedStatusSha256': sha(self.original),
                    'failedStatusSha256': sha((self.root / FAILED_REL).read_bytes()),
                    'stageStatusSha256': sha((self.root / OLD_STAGE_REL).read_bytes()),
                    'upstreamRecoverySha256': self.old_recovery_sha}
            patches = [
                patch.dict(scope, {'CASE': case}),
                patch.dict(scope['STAGE'], {
                    'verify_interleave_enable': lambda root: self.credential,
                    'FIRSTPAGE_RECOVERY_0005': {
                        'verify_attestation': lambda root: self.old_recovery_sha},
                }),
            ]
            for item in patches:
                item.start()
                self.addCleanup(item.stop)
        return self.module

    def recover(self, *, apply=False):
        return self.load_module()['recover'](self.root, apply=apply, now=self.now)

    def inventory(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob('*') if p.is_file()}

    def test_default_check_reads_without_creating_any_file(self):
        before = self.inventory()
        result = self.recover()
        self.assertEqual(result['state'], 'eligible_at_read_time')
        self.assertEqual(result['requestsSent'], 0)
        self.assertEqual(self.inventory(), before)

    def test_apply_preserves_original_and_rearms_without_network(self):
        before_ledger = (self.root / 'hourly-request-budget.json').read_bytes()
        with (patch.object(socket, 'create_connection', side_effect=AssertionError('network')),
              patch.object(subprocess, 'run', side_effect=AssertionError('subprocess'))):
            result = self.recover(apply=True)
        self.assertEqual(result['state'], 'rearmed_waiting')
        self.assertEqual(result['requestsSent'], 0)
        status = json.loads((self.root / OBSERVED_REL).read_bytes())
        self.assertEqual((status['phase'], status['stage']), ('waiting', 'first-pages'))
        self.assertFalse(status['nationalComplete'])
        proof = self.root / status['observed0005Recovery']['path']
        self.assertEqual(sha(proof.read_bytes()), status['observed0005Recovery']['sha256'])
        evidence = json.loads(proof.read_bytes())
        self.assertNotIn(chr(92), evidence['backupPath'])
        self.assertNotIn(chr(92), status['observed0005Recovery']['path'])
        self.assertEqual((self.root / evidence['backupPath']).read_bytes(), self.original)
        self.assertEqual((self.root / 'hourly-request-budget.json').read_bytes(), before_ledger)

    def test_one_changed_status_byte_is_rejected_without_rewrite(self):
        self.load_module()
        path = self.root / OBSERVED_REL
        path.write_bytes(self.original + b' ')
        before = path.read_bytes()
        with self.assertRaisesRegex(RuntimeError, 'reviewed Observed'):
            self.recover(apply=True)
        self.assertEqual(path.read_bytes(), before)

    def test_running_or_blocked_upstream_never_rearms(self):
        for phase in ('running', 'blocked', 'finished'):
            with self.subTest(phase=phase):
                self.save(STAGE_REL, {**self.stage, 'phase': phase})
                with self.assertRaisesRegex(RuntimeError, 'clean waiting'):
                    self.recover(apply=True)
                self.assertEqual((self.root / OBSERVED_REL).read_bytes(), self.original)

    def test_downstream_directory_or_log_keeps_blocked(self):
        directory = self.root / 'national-observed-details-20261119'
        directory.mkdir()
        with self.assertRaisesRegex(RuntimeError, 'downstream'):
            self.recover()
        directory.rmdir()
        self.save('batch-runs/observed-stage.level3-probe.log', {})
        with self.assertRaisesRegex(RuntimeError, 'downstream'):
            self.recover()

    def test_missing_or_changed_historical_proof_is_rejected(self):
        self.load_module()
        for relative in (FAILED_REL, RECOVERY_REL, OLD_STAGE_REL):
            with self.subTest(path=relative):
                path = self.root / relative
                original = path.read_bytes()
                path.write_bytes(original + b' ')
                with self.assertRaisesRegex(RuntimeError, 'historical|recovery'):
                    self.recover()
                path.write_bytes(original)

    def test_checkpoint_and_activation_pointer_drift_rejected(self):
        self.save(STAGE_REL, {**self.stage, 'interleaveEnableSha256': '0' * 64})
        with self.assertRaisesRegex(RuntimeError, 'activation'):
            self.recover()
        self.save(STAGE_REL, self.stage)
        path = self.root / 'batch-runs/interleave-checkpoints/cycle-0001.json'
        path.write_bytes(path.read_bytes() + b' ')
        with self.assertRaises((RuntimeError, ValueError)):
            self.recover()

    def test_real_os_lock_conflicts_preserve_source(self):
        module = self.load_module()
        locks = [
            lambda: module['CORE']['exclusive_run_lock'](self.root / 'batch-runs/observed-stage-lock'),
            lambda: module['CORE']['exclusive_run_lock'](self.root / 'batch-runs/stage-handoff-lock'),
            lambda: module['TREE']['controller_lock'](self.root / 'batch-runs'),
            lambda: module['CORE']['exclusive_run_lock'](self.root),
        ]
        for lock in locks:
            with self.subTest(lock=lock):
                with lock():
                    with self.assertRaisesRegex(RuntimeError, 'running'):
                        self.recover(apply=True)
                self.assertEqual((self.root / OBSERVED_REL).read_bytes(), self.original)

    def test_replay_and_prepared_old_proof_cannot_rearm(self):
        self.recover(apply=True)
        with self.assertRaisesRegex(RuntimeError, 'already exists|reviewed Observed'):
            self.recover(apply=True)
        # Restoring the old status cannot make an existing proof reusable.
        (self.root / OBSERVED_REL).write_bytes(self.original)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.recover(apply=True)

    def test_existing_wrong_backup_and_stop_files_reject(self):
        module = self.load_module()
        backup = module['backup_path'](self.root)
        backup.parent.mkdir(exist_ok=True)
        backup.write_bytes(b'not the reviewed original')
        with self.assertRaisesRegex(RuntimeError, 'backup'):
            self.recover(apply=True)
        backup.unlink()
        self.save('batch-runs/observed-stage-handoff.stop', {})
        with self.assertRaisesRegex(RuntimeError, 'stop'):
            self.recover(apply=True)


if __name__ == '__main__':
    unittest.main()
