"""Offline evidence and tampering tests for the one reviewed first-page failure."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-firstpage-0002-recovery.py'
FIXTURE = PROJECT / 'tests/test_mca_area_first_pages.py'


class ReviewedFirstPageRecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture = runpy.run_path(str(FIXTURE))['AreaFirstPageTests']()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.root = fixture.root
        self.module = runpy.run_path(str(SCRIPT))
        self.recovery_globals = self.module['evidence'].__globals__
        prior_id = self.module['PRIOR']
        failed_id = self.module['FAILED']
        fixture.run_batch(prior_id)
        fixture.run_batch(failed_id)
        runs = fixture.output / 'batch-runs'
        prior_path = runs / f'{prior_id}.status.json'
        failed_path = runs / f'{failed_id}.status.json'
        prior = json.loads(prior_path.read_text(encoding='utf-8'))
        failed = json.loads(failed_path.read_text(encoding='utf-8'))
        prior_start = datetime(2026, 11, 19, 0, 0, tzinfo=timezone.utc)
        failed_start = prior_start + timedelta(minutes=2)
        prior.update(startedAtUtc=prior_start.isoformat(),
                     endedAtUtc=(prior_start + timedelta(minutes=1)).isoformat(),
                     requestBudgetReached=True)
        failed.update(startedAtUtc=failed_start.isoformat(),
                      endedAtUtc=(failed_start + timedelta(minutes=3)).isoformat(),
                      exitCode=2, error=self.module['FAILURE'],
                      requestBudgetReached=False,
                      requestsThisRun=3, attemptedAreas=2,
                      lastAreaCode='440113000000')
        prior_path.write_text(json.dumps(prior), encoding='utf-8')
        failed_path.write_text(json.dumps(failed), encoding='utf-8')
        page = fixture.output / 'area-440100000000/pages/00001.json'
        wrapper = json.loads(page.read_text(encoding='utf-8'))
        slot1 = failed_start + timedelta(seconds=10)
        slot2 = failed_start + timedelta(seconds=70)
        slot3 = failed_start + timedelta(seconds=130)
        wrapper['requestedAtUtc'] = (slot2 + timedelta(milliseconds=20)).isoformat()
        page.write_text(json.dumps(wrapper), encoding='utf-8')
        fixture.output.joinpath('manifest.json').unlink()
        collector = self.module['COLLECTOR']
        seeds, seed_sha = collector['load_verified_seeds'](fixture.seed_path, fixture.tree)
        observations = collector['scan_cache'](fixture.output, seeds['seeds'], seed_sha)
        manifest = collector['progress_document'](fixture.seed_path, seed_sha,
                                                   seeds['seeds'], observations)
        fixture.output.joinpath('manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        ledger = {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                  'requestStartedAtUtc': [slot1.isoformat(), slot2.isoformat(), slot3.isoformat()]}
        (self.root / 'hourly-request-budget.json').write_text(json.dumps(ledger), encoding='utf-8')
        stage = {'phase': 'blocked', 'firstPageExitCode': 2, 'seedCount': 3,
                 'firstPageBatchCeiling': 200, 'treeFinalRunId': 'tree-fixture-final',
                 'endedAtUtc': (failed_start + timedelta(minutes=4)).isoformat(),
                 'publishable': False}
        stage_path = self.root / 'batch-runs/stage-handoff.status.json'
        stage_path.parent.mkdir(exist_ok=True)
        stage_path.write_text(json.dumps(stage), encoding='utf-8')
        self.stage_path = stage_path
        self.case = {
            'priorStatusSha256': hashlib.sha256(prior_path.read_bytes()).hexdigest(),
            'failedStatusSha256': hashlib.sha256(failed_path.read_bytes()).hexdigest(),
            'stageStatusSha256': hashlib.sha256(stage_path.read_bytes()).hexdigest(),
            'manifestSha256': hashlib.sha256((fixture.output / 'manifest.json').read_bytes()).hexdigest(),
            'seedSha256': seed_sha, 'seedCount': 3, 'priorSaved': 1,
            'failedSaved': 1, 'requestSlots': 3, 'failedCode': '440113000000',
            'treeFinalRunId': 'tree-fixture-final',
        }
        self.case_patch = patch.dict(self.recovery_globals, {'CASE': self.case})
        self.case_patch.start()
        self.addCleanup(self.case_patch.stop)

    def create(self):
        return self.module['create_attestation'](self.root,
                                                  authorization='offline test reviewed')

    def test_freezes_evidence_and_verifies_without_touching_failed_status(self):
        failed = self.fixture.output / 'batch-runs' / f"{self.module['FAILED']}.status.json"
        raw = failed.read_bytes()
        blocked_stage_raw = self.stage_path.read_bytes()
        result = self.create()
        self.assertEqual(result['savedPageCount'], 2)
        self.assertEqual(result['failedBatchReservedSlots'], 3)
        self.assertEqual(failed.read_bytes(), raw)
        self.assertEqual(self.stage_path.read_bytes(), blocked_stage_raw)
        self.assertEqual(self.module['backup_path'](self.root).read_bytes(), blocked_stage_raw)
        self.assertFalse((self.fixture.output / 'batch-runs' /
                          f"{self.module['SUCCESSOR']}.status.json").exists())
        self.assertEqual(len(self.module['verify_attestation'](self.root)), 64)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.create()

    def test_mutated_page_or_frozen_ledger_blocks_recovery(self):
        self.create()
        page = self.fixture.output / 'area-440100000000/pages/00001.json'
        original = page.read_bytes()
        page.write_bytes(original + b' ')
        with self.assertRaisesRegex((RuntimeError, ValueError), 'cached|evidence'):
            self.module['verify_attestation'](self.root)
        page.write_bytes(original)
        path = self.module['attestation_path'](self.root)
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved['frozenLedgerSha256'] = '0' * 64
        path.write_text(json.dumps(saved), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'frozen recovery evidence'):
            self.module['verify_attestation'](self.root)

    def test_no_429_or_unreviewed_status_can_create_sidecar(self):
        failed_path = (self.fixture.output / 'batch-runs' /
                       f"{self.module['FAILED']}.status.json")
        value = json.loads(failed_path.read_text(encoding='utf-8'))
        value['rateLimited'] = True
        failed_path.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'reviewed status bytes'):
            self.create()
        self.assertFalse(self.module['attestation_path'](self.root).exists())


if __name__ == '__main__':
    unittest.main()
