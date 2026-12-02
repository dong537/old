"""Offline tests for the one-use V1-to-V2 first-page failure attestation."""

from datetime import datetime, timedelta, timezone
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-firstpage-0009-recovery.py'
FIXTURE = PROJECT / 'tests/test_mca_area_first_pages.py'


class Reviewed0009RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.fixture = runpy.run_path(str(FIXTURE))['AreaFirstPageTests']()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.output = self.fixture.output
        self.runs = self.output / 'batch-runs'
        self.prior = self.runs / f"{self.module['PRIOR']}.status.json"
        self.failed = self.runs / f"{self.module['FAILED']}.status.json"
        self.stage = self.root / 'batch-runs/stage-handoff.status.json'
        self.stage.parent.mkdir(exist_ok=True)
        self.enable = self.root / 'batch-runs/interleave-enable-20261119.json'
        self.checkpoint = self.root / 'batch-runs/interleave-checkpoints/cycle-0003.json'
        self.checkpoint.parent.mkdir(parents=True)
        self.start = datetime.now(timezone.utc) - timedelta(hours=3)
        self.end = self.start + timedelta(seconds=4)
        self.now = self.end + timedelta(minutes=2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.fixture.run_batch(self.module['PRIOR'], max_areas=1)
            self.fixture.run_batch(self.module['FAILED'], max_areas=1)
        self.seeds, self.seed_sha = self.module['COLLECTOR']['load_verified_seeds'](
            self.fixture.seed_path, self.fixture.tree)
        self.codes = [seed['sbcode'] for seed in self.seeds['seeds']]

        prior = json.loads(self.prior.read_text(encoding='utf-8'))
        prior.update(endedAtUtc=(self.start - timedelta(seconds=1)).isoformat(),
                     error=None, rateLimited=False)
        self.prior.write_text(json.dumps(prior), encoding='utf-8')
        failed = json.loads(self.failed.read_text(encoding='utf-8'))
        failed.update(startedAtUtc=self.start.isoformat(), endedAtUtc=self.end.isoformat(),
                      attemptedAreas=2, requestsThisRun=3,
                      lastAreaCode=self.codes[2], requestBudgetReached=False,
                      rateLimited=False, exitCode=2, error=self.module['FAILURE'])
        self.failed.write_text(json.dumps(failed), encoding='utf-8')

        # A saved second POST maps to the middle ledger slot; the last slot has
        # no response wrapper, as in the reviewed connection-loss case.
        page_path = self.output / f'area-{self.codes[1]}/pages/00001.json'
        page = json.loads(page_path.read_text(encoding='utf-8'))
        page['requestedAtUtc'] = (self.start + timedelta(seconds=2, milliseconds=10)).isoformat()
        page['fetchedAtUtc'] = (self.start + timedelta(seconds=2, milliseconds=200)).isoformat()
        page_path.write_text(json.dumps(page), encoding='utf-8')
        (self.output / 'manifest.json').unlink()
        saved = self.module['COLLECTOR']['scan_cache'](
            self.output, self.seeds['seeds'], self.seed_sha)
        manifest = self.module['COLLECTOR']['progress_document'](
            self.fixture.seed_path, self.seed_sha, self.seeds['seeds'], saved)
        (self.output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')

        ledger = self.root / 'hourly-request-budget.json'
        ledger.write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [
                (self.start + timedelta(seconds=i)).isoformat() for i in (1, 2, 3)],
        }), encoding='utf-8')
        implementation = {'v1.py': 'a' * 64}
        enable = {'implementationSha256': implementation}
        checkpoint = {'firstPageRunId': self.module['PRIOR'],
                      'detailRunId': 'inc-20261119-0003',
                      'implementationSha256': implementation}
        self.enable.write_text(json.dumps(enable), encoding='utf-8')
        self.checkpoint.write_text(json.dumps(checkpoint), encoding='utf-8')
        stage = {
            'phase': 'blocked', 'stage': 'first-page-controller',
            'activeFirstPageRunId': self.module['FAILED'], 'firstPageExitCode': 2,
            'interleaveEnableSha256': self.sha(self.enable),
            'interleaveCheckpointName': 'cycle-0003.json',
            'interleaveCheckpointSha256': self.sha(self.checkpoint),
            'interleaveImplementationSha256': implementation,
            'completedCycles': 3, 'seedCount': 3, 'publishable': False,
            'endedAtUtc': (self.end + timedelta(seconds=1)).isoformat(),
        }
        self.stage.write_text(json.dumps(stage), encoding='utf-8')
        self.case = {
            'priorStatusSha256': self.sha(self.prior),
            'failedStatusSha256': self.sha(self.failed),
            'stageStatusSha256': self.sha(self.stage),
            'oldEnableSha256': self.sha(self.enable),
            'oldCheckpointSha256': self.sha(self.checkpoint),
            'manifestSha256': self.sha(self.output / 'manifest.json'),
            'ledgerSha256': self.sha(ledger),
            'seedSha256': self.seed_sha, 'seedCount': 3,
            'priorPageCount': 1, 'savedPageCount': 2,
            'failedCode': self.codes[2], 'requestsThisRun': 3,
            'ledgerEntryCount': 3,
        }
        scope = self.module['evidence'].__globals__
        self.patch_case = patch.dict(scope, {
            'CASE': self.case,
            'V1_STAGE': {'verify_interleave_enable': lambda _root: enable},
            'V1_CHECKPOINT': {'_verify_chain': lambda *_args: 3},
        })
        self.patch_case.start()
        self.addCleanup(self.patch_case.stop)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def attest(self):
        return self.module['create_attestation'](
            self.root, authorization='user requested collection continuation', now=self.now)

    def test_freezes_failure_without_changing_v1_status_or_cache(self):
        originals = {path: path.read_bytes() for path in
                     (self.prior, self.failed, self.stage, self.enable, self.checkpoint)}
        result = self.attest()
        self.assertEqual(result['savedPageCount'], 2)
        self.assertEqual(result['failedBatchReservedSlots'], 3)
        self.assertEqual(result['failedCode'], self.codes[2])
        self.assertEqual(result['failureClass'],
                         'likely_read_only_list_post_disconnected_unknown_response')
        for path, raw in originals.items():
            self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(len(self.module['verify_attestation'](self.root, now=self.now)), 64)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.attest()

    def test_allows_verified_successor_to_advance_live_manifest_and_ledger(self):
        self.attest()
        # Emulate a later successful collector write, without any site access.
        self.fixture.fake_fetch(1, self.codes[2],
                                self.output / f'area-{self.codes[2]}',
                                type('Limiter', (), {'interval': 60,
                                                     'hourly_state_path': self.root / 'hourly-request-budget.json'})(),
                                1, 1)
        saved = self.module['COLLECTOR']['scan_cache'](
            self.output, self.seeds['seeds'], self.seed_sha)
        manifest = self.module['COLLECTOR']['progress_document'](
            self.fixture.seed_path, self.seed_sha, self.seeds['seeds'], saved)
        (self.output / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (self.runs / f"{self.module['SUCCESSOR']}.status.json").write_text('{}',
                                                                  encoding='utf-8')
        ledger_path = self.root / 'hourly-request-budget.json'
        ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
        ledger['requestStartedAtUtc'].append((self.end + timedelta(seconds=6)).isoformat())
        ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
        self.assertEqual(len(self.module['verify_attestation'](self.root, now=self.now)), 64)

    def test_rejects_missing_post_slot_or_wrong_failure_status(self):
        ledger_path = self.root / 'hourly-request-budget.json'
        ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
        ledger['requestStartedAtUtc'].pop()
        ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'ledger'):
            self.attest()
        self.assertFalse(self.module['attestation_path'](self.root).exists())
        ledger['requestStartedAtUtc'].append((self.start + timedelta(seconds=3)).isoformat())
        ledger_path.write_text(json.dumps(ledger), encoding='utf-8')
        failed = json.loads(self.failed.read_text(encoding='utf-8'))
        failed['rateLimited'] = True
        self.failed.write_text(json.dumps(failed), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'status'):
            self.attest()

    def test_rejects_tampered_original_page_after_attesting(self):
        self.attest()
        page = self.output / f'area-{self.codes[1]}/pages/00001.json'
        page.write_bytes(page.read_bytes() + b' ')
        with self.assertRaises((RuntimeError, ValueError)):
            self.module['verify_attestation'](self.root, now=self.now)

    def test_rejects_successor_before_attestation(self):
        (self.runs / f"{self.module['SUCCESSOR']}.status.json").write_text('{}',
                                                                  encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'successor already exists'):
            self.attest()

    def test_cli_check_is_read_only_before_and_after_attestation(self):
        scope = self.module['main'].__globals__
        with patch.dict(scope, {'ROOT': self.root}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(self.module['main'](['--check']), 0)
            self.assertIn('evidence-valid', output.getvalue())
            self.assertFalse(self.module['attestation_path'](self.root).exists())
            self.attest()
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(self.module['main'](['--check']), 0)
            self.assertIn('attested', output.getvalue())


if __name__ == '__main__':
    unittest.main()
