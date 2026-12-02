"""Offline behavior checks for a single immutable cross-lane detail ID queue."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-unified-detail-queue-v1.py'
A = 'A' * 32
B = 'B' * 32
C = 'C' * 32
D = 'D' * 32
SHA = 'a' * 64
ROOT_ID = 'rootqueue-20261120-0001'
OUT_ID = 'unifiedqueue-20261120-0001'


def inputs():
    legacy = {'sourceSeedSha256': SHA, 'sourceInventorySha256': 'b' * 64,
              'uniqueIdCount': 2,
              'items': [{'institutionId': A, 'sourcePages': [{'path': 'old-a'}]},
                        {'institutionId': B, 'sourcePages': [{'path': 'old-b'}]}],
              'nationalComplete': False, 'snapshotVerified': False,
              'publishable': False}
    new = {'sourceSeedSha256': SHA, 'sourceInventorySha256': 'c' * 64,
           'uniqueIdCount': 1,
           'items': [{'institutionId': C, 'sourcePages': [{'path': 'new-c'}]}],
           'nationalComplete': False, 'snapshotVerified': False,
           'publishable': False}
    root = {'sourceSeedSha256': SHA, 'pendingIdCount': 2,
            'items': [{'institutionId': A, 'sourcePages': [{'path': 'root-a'}]},
                      {'institutionId': D, 'sourcePages': [{'path': 'root-d'}]}],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}
    return legacy, new, root, {B}, 'd' * 64


class UnifiedDetailQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT), run_name='unified_queue_test')

    def test_deduplicates_pending_ids_and_retains_each_source_family(self):
        document = self.module['build_document'](*inputs(), ROOT_ID)
        self.assertEqual(document['pendingIdCount'], 3)
        self.assertEqual(document['duplicateCandidateItemsAvoided'], 1)
        self.assertEqual(document['mandatoryPostRequestsAvoided'], 2)
        self.assertEqual(document['potentialThreeSlotRequestsAvoided'], 3)
        self.assertEqual([item['institutionId'] for item in document['items']],
                         [A, C, D])
        self.assertEqual(
            [(source['lane'], source['sourcePages'][0]['path'])
             for source in document['items'][0]['sourceFamilies']],
            [('legacy-first-page', 'old-a'), ('province-root', 'root-a')])
        self.assertEqual(document['completedIdCount'], 1)
        self.assertIs(document['nationalComplete'], False)

    def test_snapshot_is_immutable_and_receipt_detects_tampering(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            loader = lambda _root, _snapshot: inputs()
            saved = self.module['build_snapshot'](
                root, ROOT_ID, OUT_ID, input_loader=loader)
            self.assertEqual(saved['phase'], 'saved')
            verified = self.module['verify_snapshot'](root, OUT_ID)
            self.assertEqual(verified['pendingIdCount'], 3)
            with self.assertRaises(FileExistsError):
                self.module['build_snapshot'](
                    root, ROOT_ID, OUT_ID, input_loader=loader)
            queue_path = (root / 'national-unified-detail-queue-v1'
                          / 'snapshots' / OUT_ID / 'queue.json')
            data = json.loads(queue_path.read_text(encoding='utf-8'))
            data['items'][0]['institutionId'] = '0' * 32
            queue_path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(RuntimeError):
                self.module['verify_snapshot'](root, OUT_ID)

    def test_malformed_or_overlapping_input_is_rejected(self):
        old, new, root, done, receipt_sha = inputs()
        new['items'][0]['institutionId'] = A
        with self.assertRaises(RuntimeError):
            self.module['build_document'](
                old, new, root, done, receipt_sha, ROOT_ID)
        old, new, root, done, receipt_sha = inputs()
        root['items'][0]['sourcePages'] = []
        with self.assertRaises(RuntimeError):
            self.module['build_document'](
                old, new, root, done, receipt_sha, ROOT_ID)

    def test_production_input_loader_cannot_be_injected(self):
        with self.assertRaises(RuntimeError):
            self.module['check'](
                self.module['ROOT'], ROOT_ID,
                input_loader=lambda _root, _snapshot: inputs())


if __name__ == '__main__':
    unittest.main()
