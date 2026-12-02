"""Offline tests for a one-use V2-to-V3 expiry recovery attestation."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/attest-mca-inc-0005-expiry-v3.py'
MODULE = runpy.run_path(str(SCRIPT), run_name='mca_expiry_v3_test')


class ExpiryAttestationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = datetime.now(timezone.utc)

    def test_frozen_file_inventory_rejects_changed_or_missing_old_bytes(self):
        path = self.root / 'national-area-first-pages-20261119/area-440000000000/pages/00001.json'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'{"original":true}')
        inventory = MODULE['file_inventory'](self.root, [path])
        MODULE['verify_file_inventory'](self.root, inventory)
        path.write_bytes(b'{"original":false}')
        with self.assertRaisesRegex(RuntimeError, 'frozen file changed'):
            MODULE['verify_file_inventory'](self.root, inventory)
        path.unlink()
        with self.assertRaisesRegex(RuntimeError, 'frozen file missing'):
            MODULE['verify_file_inventory'](self.root, inventory)

    def test_failure_validator_rejects_rate_limit_and_wrong_business_error(self):
        first = {'runId': 'firstpage-20261119-auto-0011', 'phase': 'finished',
                 'exitCode': 1, 'error': None, 'rateLimited': False,
                 'reusedCache': 120, 'newlySaved': 19, 'pendingAreas': 3150,
                 'requestsThisRun': 20, 'seedCount': 3289}
        detail = {'runId': 'inc-20261119-0005', 'phase': 'finished',
                  'exitCode': 2, 'error': 'FetchError: orgBaseDetail: business code 1',
                  'rateLimited': False, 'newlySavedDetails': 1,
                  'completedDetailCount': 27, 'requestsThisRun': 4,
                  'publishable': False}
        stage = {'kind': 'mca-reviewed-interleave-v2', 'phase': 'blocked',
                 'stage': 'incremental-detail-controller', 'completedCycles': 1,
                 'activeFirstPageRunId': first['runId'],
                 'activeDetailRunId': detail['runId'],
                 'error': 'RuntimeError: V2 detail child failed',
                 'publishable': False}
        diagnostic = {'endpoint': 'orgBaseDetail', 'params': {'axbe0001': 'A123456'},
                      'httpStatus': 200, 'businessCode': 1,
                      'message': '请求已过期', 'responseSha256': 'a' * 64}
        expected = {'seedCount': 3289, 'savedPageCount': 139,
                    'priorPageCount': 120, 'incrementalDetailCount': 27}
        MODULE['validate_failure'](stage, first, detail, diagnostic, expected)
        with self.assertRaisesRegex(RuntimeError, 'rate-limited'):
            MODULE['validate_failure'](stage, {**first, 'rateLimited': True},
                                       detail, diagnostic, expected)
        with self.assertRaisesRegex(RuntimeError, 'expired'):
            MODULE['validate_failure'](stage, first, detail,
                                       {**diagnostic, 'message': '其他错误'}, expected)

    def test_one_use_sidecar_is_private_and_verified_by_hash(self):
        proof = {'schemaVersion': 1, 'kind': 'mca-reviewed-inc-0005-expiry-v3-migration',
                 'frozenFileSha256': {}, 'frozenLedgerBase64': 'e30=',
                 'frozenFirstPageManifestBase64': 'e30=',
                 'frozenDetailManifestBase64': 'e30=',
                 'publishable': False}
        with patch.dict(MODULE['create_attestation'].__globals__,
                        {'evidence': lambda *_args, **_kwargs: proof,
                         'recovery_locks': lambda _root: MODULE['nullcontext']()}):
            result = MODULE['create_attestation'](
                self.root, authorization='reviewed expiry recovery', now=self.now)
            self.assertEqual(result['kind'], proof['kind'])
            path = MODULE['attestation_path'](self.root)
            saved = path.read_bytes()
            self.assertEqual(MODULE['verify_attestation'](self.root, now=self.now),
                             hashlib.sha256(saved).hexdigest())
            with self.assertRaisesRegex(RuntimeError, 'already exists'):
                MODULE['create_attestation'](
                    self.root, authorization='reviewed expiry recovery', now=self.now)
            doc = json.loads(saved)
            self.assertFalse(doc['publishable'])
            self.assertEqual(doc['authorization'], 'reviewed expiry recovery')

    def test_create_rejects_successor_or_stop_file_before_evidence(self):
        successor = (self.root / 'national-incremental-details-20261119/batch-runs'
                     / 'inc-20261119-0006.status.json')
        successor.parent.mkdir(parents=True)
        successor.write_text('{}', encoding='utf-8')
        with patch.dict(MODULE['create_attestation'].__globals__, {
                'evidence': lambda *_args, **_kwargs: self.fail('evidence must not run'),
                'recovery_locks': lambda _root: MODULE['nullcontext']()}):
            with self.assertRaisesRegex(RuntimeError, 'successor'):
                MODULE['create_attestation'](
                    self.root, authorization='reviewed expiry recovery', now=self.now)
        successor.unlink()
        stop = self.root / 'batch-runs/interleave-v2.stop'
        stop.parent.mkdir(parents=True, exist_ok=True)
        stop.write_text('stop', encoding='utf-8')
        with patch.dict(MODULE['create_attestation'].__globals__, {
                'evidence': lambda *_args, **_kwargs: self.fail('evidence must not run'),
                'recovery_locks': lambda _root: MODULE['nullcontext']()}):
            with self.assertRaisesRegex(RuntimeError, 'stop file'):
                MODULE['create_attestation'](
                    self.root, authorization='reviewed expiry recovery', now=self.now)


if __name__ == '__main__':
    unittest.main()
