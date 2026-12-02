"""Synthetic, offline verification of the V4 grey checkpoint contract."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v4-grey.py'),
                        run_name='mca_v4_grey_verifier_test')
V4 = MODULE['V4']
ATTEST = MODULE['ATTEST']


def serialized(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


class GreyVerificationTests(unittest.TestCase):
    def fixture(self, folder):
        """Write a complete tiny checkpoint bundle to a temporary directory."""
        now = datetime.now(timezone.utc).replace(microsecond=0)
        at = lambda seconds: (now + timedelta(seconds=seconds)).isoformat()
        proof_sha = 'a' * 64
        old_ledger = serialized({'schemaVersion': 1, 'limit': 60,
                                 'windowSeconds': 3600,
                                 'requestStartedAtUtc': [at(-600)]})
        new_ledger = serialized({'schemaVersion': 1, 'limit': 60,
                                 'windowSeconds': 3600,
                                 'requestStartedAtUtc': [at(-600), at(-210), at(-90)]})
        first = {'runId': ATTEST['FIRST_SUCCESSOR'], 'phase': 'finished',
                 'exitCode': 1, 'error': None, 'rateLimited': False,
                 'newlySaved': 1, 'lastAreaCode': ATTEST['FAILED_CODE'],
                 'requestsThisRun': 1, 'startedAtUtc': at(-240),
                 'endedAtUtc': at(-180)}
        detail = {'runId': ATTEST['DETAIL_SUCCESSOR'], 'phase': 'finished',
                  'exitCode': 1, 'error': None, 'rateLimited': False,
                  'newlySavedDetails': 1, 'completedDetailCount': 41,
                  'requestsThisRun': 1, 'startedAtUtc': at(-120),
                  'endedAtUtc': at(-60)}
        first_raw, detail_raw = serialized(first), serialized(detail)
        first_manifest, detail_manifest = b'{"first":159}\n', b'{"details":41}\n'
        proof = {'completedDetailCount': 40,
                 'sourceSha256': {'hourlyLedger': V4['digest'](old_ledger)}}
        checkpoint = {
            'schemaVersion': 1, 'kind': 'mca-interleave-v4-one-shot-grey',
            'v4ProofSha256': proof_sha,
            'priorV3CheckpointSha256': ATTEST['CASE']['checkpoint'],
            'firstRunId': ATTEST['FIRST_SUCCESSOR'],
            'detailRunId': ATTEST['DETAIL_SUCCESSOR'],
            'newListPages': 1, 'newCompleteDetails': 1,
            'fileSha256': {
                'firstStatus': V4['digest'](first_raw),
                'detailStatus': V4['digest'](detail_raw),
                'firstManifest': V4['digest'](first_manifest),
                'detailManifest': V4['digest'](detail_manifest),
                'hourlyLedger': V4['digest'](new_ledger),
            },
            'nationalComplete': False, 'publishable': False,
        }
        checkpoint_raw = ATTEST['canonical'](checkpoint)
        state = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v4',
            'phase': 'finished', 'stage': 'incremental-detail-controller',
            'proofSha256': proof_sha,
            'activeFirstPageRunId': ATTEST['FIRST_SUCCESSOR'],
            'activeDetailRunId': ATTEST['DETAIL_SUCCESSOR'],
            'checkpointName': V4['CHECKPOINT_REL'].name,
            'checkpointSha256': V4['digest'](checkpoint_raw),
            'newListPages': 1, 'newCompleteDetails': 1,
            'nationalComplete': False, 'publishable': False,
            'implementationSha256': V4['implementation'](),
            'firstStatusSha256': V4['digest'](first_raw),
            'firstManifestSha256': V4['digest'](first_manifest),
            'ledgerBeforeSha256': V4['digest'](old_ledger),
            'ledgerAfterFirstSha256': 'b' * 64,
            'ledgerFinalSha256': V4['digest'](new_ledger),
            'startedAtUtc': at(-300), 'endedAtUtc': at(0),
        }
        files = {
            'checkpoint': checkpoint_raw, 'first': first_raw,
            'detail': detail_raw, 'first-manifest': first_manifest,
            'detail-manifest': detail_manifest, 'before-ledger': old_ledger,
            'after-ledger': new_ledger,
        }
        for name, raw in files.items():
            (folder / name).write_bytes(raw)
        return {
            'status': state, 'proof': proof, 'proof_sha': proof_sha,
            'checkpoint': checkpoint,
            'checkpoint_raw': (folder / 'checkpoint').read_bytes(),
            'first': first, 'first_raw': (folder / 'first').read_bytes(),
            'detail': detail, 'detail_raw': (folder / 'detail').read_bytes(),
            'first_manifest': (folder / 'first-manifest').read_bytes(),
            'detail_manifest': (folder / 'detail-manifest').read_bytes(),
            'first_snapshot': (folder / 'first-manifest').read_bytes(),
            'detail_snapshot': (folder / 'detail-manifest').read_bytes(),
            'before_ledger': (folder / 'before-ledger').read_bytes(),
            'after_ledger': (folder / 'after-ledger').read_bytes(),
        }

    def test_verified_finished_bundle_and_tampered_snapshot(self):
        with tempfile.TemporaryDirectory() as name:
            bundle = self.fixture(Path(name))
            result = MODULE['verify_bundle'](**bundle)
            self.assertEqual(result['phase'], 'verified_finished')
            self.assertEqual(result['requestSlots'], 2)
            with self.assertRaisesRegex(RuntimeError, 'snapshots or ledger'):
                MODULE['verify_bundle'](**{**bundle,
                    'detail_snapshot': b'{"details":42}\n'})

    def test_unaccounted_request_slot_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            bundle = self.fixture(Path(name))
            current = json.loads(bundle['after_ledger'])
            current['requestStartedAtUtc'].insert(1,
                (datetime.now(timezone.utc).replace(microsecond=0)
                 - timedelta(minutes=8)).isoformat())
            with self.assertRaisesRegex(RuntimeError, 'outside V4'):
                MODULE['verify_ledger_delta'](
                    bundle['before_ledger'], serialized(current),
                    bundle['first'], bundle['detail'])

    def test_false_finished_count_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            bundle = self.fixture(Path(name))
            with self.assertRaisesRegex(RuntimeError, 'finished state'):
                MODULE['verify_bundle'](**{**bundle,
                    'status': {**bundle['status'], 'newCompleteDetails': 2}})


if __name__ == '__main__':
    unittest.main()
