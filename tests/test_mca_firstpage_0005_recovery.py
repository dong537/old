"""Offline evidence tests for one reviewed pre-POST first-page failure."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-firstpage-0005-recovery.py'
FIXTURE = PROJECT / 'tests/test_mca_area_first_pages.py'


class Reviewed0005RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.fixture = runpy.run_path(str(FIXTURE))['AreaFirstPageTests']()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        prior_id, failed_id = self.module['PRIOR'], self.module['FAILED']
        self.fixture.run_batch(prior_id, max_areas=2)
        self.runs = self.fixture.output / 'batch-runs'
        self.prior_path = self.runs / f'{prior_id}.status.json'
        self.failed_path = self.runs / f'{failed_id}.status.json'
        self.stage_path = self.root / 'batch-runs/stage-handoff.status.json'
        self.stage_path.parent.mkdir(exist_ok=True)
        self.start = datetime(2026, 11, 19, 8, 42, 59, tzinfo=timezone.utc)
        self.end = self.start + timedelta(seconds=73)
        self.now = self.end + timedelta(minutes=2)
        prior = json.loads(self.prior_path.read_text(encoding='utf-8'))
        prior.update(startedAtUtc=(self.start - timedelta(minutes=4)).isoformat(),
                     endedAtUtc=(self.start - timedelta(seconds=1)).isoformat(),
                     requestBudgetReached=True, requestsThisRun=0)
        self.prior_path.write_text(json.dumps(prior), encoding='utf-8')
        seeds, seed_sha = self.module['COLLECTOR']['load_verified_seeds'](
            self.fixture.seed_path, self.fixture.tree)
        failed = {
            'schemaVersion': 1, 'runId': failed_id, 'phase': 'finished',
            'startedAtUtc': self.start.isoformat(), 'endedAtUtc': self.end.isoformat(),
            'sourceSeedSha256': seed_sha, 'seedCount': 3,
            'reusedCache': 2, 'attemptedAreas': 1, 'newlySaved': 0,
            'pendingAreas': 1, 'requestsThisRun': 1,
            'requestBudgetReached': False, 'rateLimited': False,
            'lastAreaCode': '440113000000', 'exitCode': 2,
            'error': self.module['FAILURE'], 'publishable': False,
        }
        self.failed_path.write_text(json.dumps(failed), encoding='utf-8')
        stage = {
            'phase': 'blocked', 'firstPageExitCode': 2,
            'endedAtUtc': (self.end + timedelta(seconds=1)).isoformat(),
            'seedCount': 3, 'firstPageBatchCeiling': 200,
            'treeFinalRunId': 'tree-fixture-final',
            'priorRecoveryAttestationSha256': 'f' * 64,
            'publishable': False,
        }
        self.stage_path.write_text(json.dumps(stage), encoding='utf-8')
        ledger_path = self.root / 'hourly-request-budget.json'
        ledger_path.write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [(self.end - timedelta(seconds=9)).isoformat()],
        }), encoding='utf-8')
        manifest_path = self.fixture.output / 'manifest.json'
        self.case = {
            'priorStatusSha256': hashlib.sha256(self.prior_path.read_bytes()).hexdigest(),
            'failedStatusSha256': hashlib.sha256(self.failed_path.read_bytes()).hexdigest(),
            'stageStatusSha256': hashlib.sha256(self.stage_path.read_bytes()).hexdigest(),
            'manifestSha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            'ledgerSha256': hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
            'seedSha256': seed_sha, 'seedCount': 3,
            'priorReused': 0, 'priorSaved': 2, 'priorRequests': 0,
            'savedPageCount': 2, 'failedCode': '440113000000',
            'treeFinalRunId': 'tree-fixture-final',
        }
        scope = self.module['evidence'].__globals__
        self.patches = [
            patch.dict(scope, {'CASE': self.case,
                               'OLD_RECOVERY': {'verify_attestation': lambda _root: 'f' * 64}}),
        ]
        for patched in self.patches:
            patched.start()
            self.addCleanup(patched.stop)

    def create(self):
        return self.module['create_attestation'](
            self.root, authorization='reviewed offline failure', now=self.now)

    def test_freezes_one_slot_and_does_not_change_failed_status(self):
        failed_bytes = self.failed_path.read_bytes()
        stage_bytes = self.stage_path.read_bytes()
        result = self.create()
        self.assertEqual(result['savedPageCount'], 2)
        self.assertEqual(result['failedBatchReservedSlots'], 1)
        self.assertEqual(result['headOutcome'], 'unknown_non_429_invalid_or_slow_date')
        self.assertEqual(self.failed_path.read_bytes(), failed_bytes)
        self.assertEqual(self.stage_path.read_bytes(), stage_bytes)
        self.assertEqual(self.module['backup_path'](self.root).read_bytes(), stage_bytes)
        self.assertEqual(len(self.module['verify_attestation'](
            self.root, now=self.now)), 64)
        self.assertFalse((self.runs / f"{self.module['SUCCESSOR']}.status.json").exists())
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.create()

    def test_mutated_status_or_extra_page_cannot_be_attested(self):
        failed = json.loads(self.failed_path.read_text(encoding='utf-8'))
        failed['rateLimited'] = True
        self.failed_path.write_text(json.dumps(failed), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'reviewed status bytes'):
            self.create()
        self.assertFalse(self.module['attestation_path'](self.root).exists())

    def test_ledger_slot_or_cache_tampering_invalidates_sidecar(self):
        self.create()
        ledger = self.root / 'hourly-request-budget.json'
        original = ledger.read_bytes()
        ledger.write_bytes(original + b' ')
        with self.assertRaisesRegex(RuntimeError, 'ledger'):
            self.module['verify_attestation'](self.root, now=self.now)
        ledger.write_bytes(original)
        page = self.fixture.output / 'area-440000000000/pages/00001.json'
        original = page.read_bytes()
        page.write_bytes(original + b' ')
        with self.assertRaises((RuntimeError, ValueError)):
            self.module['verify_attestation'](self.root, now=self.now)

    def test_cannot_attest_after_successor_exists(self):
        (self.runs / f"{self.module['SUCCESSOR']}.status.json").write_text('{}',
                                                              encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'successor already exists'):
            self.create()


if __name__ == '__main__':
    unittest.main()
