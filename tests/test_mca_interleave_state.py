"""Offline checks for immutable serial list/detail handoff checkpoints."""

import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            'scripts/mca-interleave-state.py'))
SEED = 'a' * 64
INVENTORY = 'b' * 64
IMPLEMENTATION = {'scheduler.py': 'c' * 64}


class InterleaveStateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def save(self, path, data):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, sort_keys=True), encoding='utf-8')
        return path

    def child_cycle(self, first_number, detail_number, pending, completed):
        first_id = f'firstpage-20261119-auto-{first_number:04d}'
        detail_id = f'inc-20261119-{detail_number:04d}'
        self.save(f'national-area-first-pages-20261119/batch-runs/{first_id}.status.json', {
            'runId': first_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False, 'pendingAreas': pending,
            'requestsThisRun': 20, 'sourceSeedSha256': SEED,
        })
        self.save('national-area-first-pages-20261119/manifest.json', {
            'sourceSeedSha256': SEED, 'pendingAreaCount': pending,
            'completedAreaCount': 100 - pending, 'allFirstPagesCached': False,
            'nationalComplete': False, 'publishable': False,
        })
        first_raw = (self.root / 'national-area-first-pages-20261119/manifest.json').read_bytes()
        self.save(f'national-incremental-details-20261119/batch-runs/{detail_id}.status.json', {
            'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False, 'requestsThisRun': 2,
            'newlySavedDetails': 1, 'completedDetailCount': completed,
            'sourceInventorySha256': INVENTORY,
        })
        self.save('national-incremental-details-20261119/manifest.json', {
            'sourceSeedSha256': SEED, 'sourceInventorySha256': INVENTORY,
            'sourceFirstPageManifestSha256': hashlib.sha256(first_raw).hexdigest(),
            'completedAreaCount': 100 - pending, 'pendingAreaCount': pending,
            'completedDetailCount': completed, 'nationalComplete': False,
            'publishable': False,
        })
        return first_id, detail_id

    def freeze(self, number, first_id, detail_id, **links):
        return MODULE['freeze_cycle'](
            self.root, number, first_run_id=first_id, detail_run_id=detail_id,
            implementation_sha256=IMPLEMENTATION, prior_recovery_sha256=None,
            prior_0005_recovery_sha256='d' * 64, **links)

    def waiting(self, checkpoint):
        return {
            'phase': 'waiting', 'stage': 'first-page-controller',
            'publishable': False, 'interleaveImplementationSha256': IMPLEMENTATION,
            'interleaveCheckpointName': checkpoint['name'],
            'interleaveCheckpointSha256': checkpoint['sha256'],
            'priorRecoveryAttestationSha256': None,
            'priorFirstPage0005RecoverySha256': 'd' * 64,
        }

    def mutate(self, path, **changes):
        path = self.root / path
        value = json.loads(path.read_text(encoding='utf-8'))
        value.update(changes)
        self.save(path.relative_to(self.root), value)

    def test_independent_run_numbers_and_mutable_live_manifests(self):
        first, detail = self.child_cycle(6, 1, 50, 1)
        one = self.freeze(1, first, detail)
        self.assertEqual(MODULE['verify_waiting'](
            self.root, self.waiting(one),
            current_implementation_sha256=IMPLEMENTATION)['firstPageRunId'], first)
        # A failed/attested first-page batch can consume number 7 while the
        # independent detail sequence advances from 1 to 2.
        first, detail = self.child_cycle(8, 2, 40, 2)
        two = self.freeze(2, first, detail, previous_name=one['name'],
                          previous_sha256=one['sha256'])
        self.assertEqual(MODULE['verify_waiting'](
            self.root, self.waiting(two),
            current_implementation_sha256=IMPLEMENTATION)['detailRunId'], detail)
        snapshot = self.root / 'batch-runs/interleave-checkpoints/cycle-0001.first-manifest.json'
        snapshot.write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'snapshot|checkpoint|manifest'):
            MODULE['verify_waiting'](
                self.root, self.waiting(two),
                current_implementation_sha256=IMPLEMENTATION)

    def test_live_manifest_drift_before_next_batch_blocks(self):
        first, detail = self.child_cycle(6, 1, 50, 1)
        one = self.freeze(1, first, detail)
        self.save('national-area-first-pages-20261119/manifest.json', {
            'sourceSeedSha256': SEED, 'pendingAreaCount': 49,
            'allFirstPagesCached': False,
        })
        with self.assertRaisesRegex(ValueError, 'live manifest'):
            MODULE['verify_waiting'](
                self.root, self.waiting(one),
                current_implementation_sha256=IMPLEMENTATION)

    def test_429_and_detail_error_never_freeze_checkpoint(self):
        first, detail = self.child_cycle(6, 1, 50, 1)
        detail_path = f'national-incremental-details-20261119/batch-runs/{detail}.status.json'
        self.mutate(detail_path, rateLimited=True)
        with self.assertRaisesRegex(ValueError, 'detail child'):
            self.freeze(1, first, detail)
        self.mutate(detail_path, rateLimited=False, error='HTTP 500', exitCode=2)
        with self.assertRaisesRegex(ValueError, 'detail child'):
            self.freeze(1, first, detail)
        self.assertFalse((self.root / 'batch-runs/interleave-checkpoints').exists())

    def test_missing_original_and_hash_drift_reject_resume(self):
        first, detail = self.child_cycle(6, 1, 50, 1)
        one = self.freeze(1, first, detail)
        first_status = (self.root / 'national-area-first-pages-20261119/batch-runs' /
                        f'{first}.status.json')
        first_status.unlink()
        with self.assertRaises((OSError, ValueError)):
            MODULE['verify_waiting'](self.root, self.waiting(one),
                                     current_implementation_sha256=IMPLEMENTATION)
        self.save(first_status.relative_to(self.root), {
            'runId': first, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False, 'pendingAreas': 50,
            'requestsThisRun': 19, 'sourceSeedSha256': SEED,
        })
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            MODULE['verify_waiting'](self.root, self.waiting(one),
                                     current_implementation_sha256=IMPLEMENTATION)

    def test_duplicate_checkpoint_and_stage_pointer_mismatch_reject(self):
        first, detail = self.child_cycle(6, 1, 50, 1)
        one = self.freeze(1, first, detail)
        with self.assertRaisesRegex(ValueError, 'already exist'):
            self.freeze(1, first, detail)
        stage = self.waiting(one)
        stage['interleaveCheckpointSha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'checkpoint'):
            MODULE['verify_waiting'](self.root, stage,
                                     current_implementation_sha256=IMPLEMENTATION)
        stage = self.waiting(one)
        stage['priorFirstPage0005RecoverySha256'] = 'e' * 64
        with self.assertRaisesRegex(ValueError, 'provenance'):
            MODULE['verify_waiting'](self.root, stage,
                                     current_implementation_sha256=IMPLEMENTATION)


if __name__ == '__main__':
    unittest.main()
