"""Offline behavior tests for the one-time two-cycle V5 scheduler handoff."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import nullcontext
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/adopt-mca-v5-two-cycle-scheduler.py'


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class TwoCycleAdoptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT), run_name='test_v5_two_cycle_adoption')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'source'
        self.acks = Path(self.temp.name) / 'scheduler' / 'acks'
        self.root.mkdir(parents=True)
        self.proof = {
            'cycle7CheckpointSha256': '0' * 64,
            'recoveryLedgerSha256': 'b' * 64,
            'priorRequestSlots': 88, 'firstRequestSlots': 11,
            'firstPageRunId': 'firstpage-20261119-auto-0022',
            'attestationSha256': 'a' * 64,
        }
        prior_cp, ledger, pages, details, cumulative = (
            '0' * 64, 'b' * 64, 205, 58, 99)
        self.snapshots = []
        for cycle, new_pages, new_details, slots in ((1, 0, 1, 3),
                                                       (2, 1, 1, 5)):
            folder = self.root / 'batch-runs/interleave-v5-continuation-checkpoints'
            folder.mkdir(parents=True, exist_ok=True)
            stem = f'cycle-{cycle:04d}'
            pages += new_pages
            details += new_details
            cumulative += slots
            final_ledger = str(cycle + 2) * 64
            cp = {
                'schemaVersion': 1, 'kind': 'mca-v5-continuation-cycle',
                'cycleNumber': cycle, 'attestationSha256': 'a' * 64,
                'priorCheckpointSha256': prior_cp,
                'implementationSha256': {'controller': 'f' * 64},
                'firstRunId': None if cycle == 1 else 'firstpage-20261119-auto-0023',
                'detailRunId': f'inc-20261119-{cycle + 15:04d}',
                'firstOutcome': 'detail_recovery' if cycle == 1 else 'partial',
                'newListPages': new_pages, 'newCompleteDetails': new_details,
                'requestSlots': slots, 'savedPageCount': pages,
                'completedDetailCount': details,
                'fileSha256': {'ledgerBefore': ledger,
                               'ledgerFinal': final_ledger},
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False,
            }
            cp_raw = canonical(cp)
            (folder / f'{stem}.json').write_bytes(cp_raw)
            checkpoint_sha = sha(cp_raw)
            snapshot_sha = str(cycle) * 64
            waiting = {
                'schemaVersion': 1, 'kind': 'mca-v5-continuation',
                'phase': 'waiting', 'completedCycles': cycle,
                'checkpointName': f'{stem}.json',
                'checkpointSha256': checkpoint_sha,
                'mirrorReceiptName': f'{stem}.mirror-receipt.json',
                'savedPageCount': pages, 'completedDetailCount': details,
                'cumulativeRequestSlots': cumulative,
                'ledgerFinalSha256': final_ledger,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False,
            }
            waiting_raw = canonical(waiting)
            (folder / f'{stem}.waiting-status.json').write_bytes(waiting_raw)
            receipt = {
                'schemaVersion': 1,
                'kind': 'mca-v5-continuation-mirror-receipt',
                'cycleNumber': cycle,
                'checkpointSha256': checkpoint_sha,
                'waitingStatusSha256': sha(waiting_raw),
                'mirrorSnapshotSha256': snapshot_sha,
                'sourceInventorySha256': 'e' * 64,
                'cumulativeRequestSlots': cumulative,
                'publishable': False,
            }
            (folder / f'{stem}.mirror-receipt.json').write_bytes(canonical(receipt))
            self.snapshots.append((cp, waiting, receipt, checkpoint_sha))
            prior_cp, ledger = checkpoint_sha, final_ledger
        status = self.root / 'batch-runs/interleave-v5-continuation.status.json'
        status.write_bytes(canonical(self.snapshots[-1][1]))
        self.check = {
            'schemaVersion': 1, 'kind': 'mca-v5-continuation',
            'phase': 'ready', 'cycle': 3,
            'priorCheckpointSha256': prior_cp,
            'priorMirrorSnapshotSha256': self.snapshots[-1][2]['mirrorSnapshotSha256'],
            'savedPageCount': pages, 'completedDetailCount': details,
            'cumulativeRequestSlots': cumulative, 'requestsSent': 0,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }
        self.history = {
            **self.check, 'phase': 'verified_waiting',
            'completedCycles': 2, 'checkpointSha256': prior_cp,
            'mirrorSnapshotSha256': self.snapshots[-1][2]['mirrorSnapshotSha256'],
        }

    def adopt(self, *, check=None, history=None, proof=None):
        return self.module['adopt_two_cycles'](
            root=self.root, ack_dir=self.acks,
            lock_context=lambda _root: nullcontext(),
            commit=True,
            observer=lambda _root: (check or self.check,
                                    history or self.history,
                                    proof or self.proof))

    def test_success_writes_two_reviewed_acks_after_full_validation(self):
        before = {p: p.read_bytes() for p in self.root.rglob('*.json')}
        result = self.adopt()
        self.assertEqual(result['phase'], 'adopted_two_cycles')
        self.assertEqual(result['cycle'], 3)
        self.assertEqual(result['cumulativeRequestSlots'], 107)
        for cycle in (1, 2):
            ack = json.loads((self.acks / f'cycle-{cycle:04d}.json').read_bytes())
            self.assertEqual(ack['source'], 'manual-adoption')
            self.assertEqual(ack['cycleNumber'], cycle)
            self.assertEqual(ack['checkpointSha256'], self.snapshots[cycle - 1][3])
            self.assertEqual(ack['cumulativeRequestSlots'], 102 if cycle == 1 else 107)
        self.assertEqual(before,
                         {p: p.read_bytes() for p in self.root.rglob('*.json')})

    def test_tampered_checkpoint_rejected_before_any_ack(self):
        path = (self.root / 'batch-runs/interleave-v5-continuation-checkpoints/'
                'cycle-0001.json')
        value = json.loads(path.read_bytes())
        value['newCompleteDetails'] = 2
        path.write_bytes(canonical(value))
        with self.assertRaises(RuntimeError):
            self.adopt()
        self.assertFalse(self.acks.exists())

    def test_changed_attestation_binding_rejected(self):
        with self.assertRaises(RuntimeError):
            self.adopt(proof={**self.proof, 'attestationSha256': 'f' * 64})
        self.assertFalse(self.acks.exists())

    def test_partial_ack_one_resumes_without_rewriting_it(self):
        self.adopt()
        first = self.acks / 'cycle-0001.json'
        before = first.read_bytes()
        (self.acks / 'cycle-0002.json').unlink()
        result = self.adopt()
        self.assertEqual(result['phase'], 'adopted_two_cycles')
        self.assertEqual(result['newAcks'], [2])
        self.assertEqual(first.read_bytes(), before)
        self.assertTrue((self.acks / 'cycle-0002.json').exists())

    def test_existing_wrong_ack_refuses_second_write(self):
        self.adopt()
        first = self.acks / 'cycle-0001.json'
        bad = json.loads(first.read_bytes())
        bad['checkpointSha256'] = 'f' * 64
        first.write_bytes(canonical(bad))
        (self.acks / 'cycle-0002.json').unlink()
        with self.assertRaises(RuntimeError):
            self.adopt()
        self.assertFalse((self.acks / 'cycle-0002.json').exists())

    def test_history_mismatch_refuses_all_writes(self):
        bad_history = {**self.history, 'cumulativeRequestSlots': 108}
        with self.assertRaises(RuntimeError):
            self.adopt(history=bad_history)
        self.assertFalse(self.acks.exists())

    def test_unexpected_future_ack_refused(self):
        self.acks.mkdir(parents=True)
        (self.acks / 'cycle-0003.json').write_bytes(b'{}\n')
        with self.assertRaises(RuntimeError):
            self.adopt()
        self.assertFalse((self.acks / 'cycle-0001.json').exists())

    def test_atomic_staging_is_outside_ack_directory(self):
        original_link = os.link
        observed = []

        def inspected_link(source, target):
            observed.append((Path(source).parent, Path(target).parent))
            return original_link(source, target)

        with mock.patch.object(
                self.module['atomic_exclusive'].__globals__['os'], 'link',
                side_effect=inspected_link):
            self.adopt()
        self.assertEqual(len(observed), 2)
        self.assertTrue(all(source == self.acks.parent and target == self.acks
                            for source, target in observed))

    def test_crash_leftover_staging_file_does_not_block_valid_adoption(self):
        self.acks.parent.mkdir(parents=True)
        leftover = self.acks.parent / '.cycle-0001.json.crash.tmp'
        leftover.write_bytes(b'partial')
        result = self.adopt()
        self.assertEqual(result['newAcks'], [1, 2])
        self.assertEqual(leftover.read_bytes(), b'partial')
        self.assertTrue((self.acks / 'cycle-0002.json').exists())

    def test_check_only_does_not_publish_ack(self):
        result = self.module['adopt_two_cycles'](
            root=self.root, ack_dir=self.acks,
            lock_context=lambda _root: nullcontext(),
            observer=lambda _root: (self.check, self.history, self.proof),
            commit=False)
        self.assertEqual(result['phase'], 'ready_to_adopt')
        self.assertEqual(result['missingAcks'], [1, 2])
        self.assertFalse(self.acks.exists())


if __name__ == '__main__':
    unittest.main()
