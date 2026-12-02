"""离线验证一次性失败批封存；真实 blocked run 只读。"""

from __future__ import annotations

from datetime import datetime, timedelta
import copy
import json
from pathlib import Path
import runpy
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-detail-blocked-salvage.py'
FIXTURE = runpy.run_path(str(PROJECT / 'tests/test_mca_detail_collection.py'),
                         run_name='salvage_fixture')
RUN_ID = 'detail-20261120-1322'
CANDIDATE = '00dd3f99b24948f38ae092930ca147c3'
PREFIX = ['13651', '14294']
FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')


class BlockedSalvageTests(unittest.TestCase):
    def setUp(self):
        self.fx = FIXTURE['DetailCollectionTests'](
            'test_serial_run_prioritizes_five_digit_id_and_rechecks_receipts')
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        ids = ['OLD0001', '7451', *PREFIX, CANDIDATE, 'A000001', 'B000002']
        self.fx.ids = ids
        page = self.fx.root / 'pages/first.json'
        self.fx.put(page, {'records': [{'axbe0001': value} for value in ids]})
        self.fx.page_sha = FIXTURE['digest'](page.read_bytes())
        template = self.fx.queue['items'][0]
        self.fx.queue['items'] = [copy.deepcopy(template) for _ in ids]
        self.fx.queue['uniqueIdCount'] = len(ids)
        for item, identifier in zip(self.fx.queue['items'], ids):
            item['institutionId'] = identifier
            item['sourcePages'][0]['storedFileSha256'] = self.fx.page_sha
        # An old slot expires between the candidate's first and third slots.
        self.fx.ledger([(self.fx.now - timedelta(minutes=52)).isoformat()])
        result = self.fx.run_batch(RUN_ID, max_ids=3, max_requests=30)
        self.assertEqual(result['completedIds'], [*PREFIX, CANDIDATE])
        self.folder = self.fx.root.parent / 'mca-detail-collection/runs' / RUN_ID
        (self.folder / 'receipt.json').unlink()
        (self.folder / 'items' / CANDIDATE / 'receipt.json').unlink()
        plan_path = self.folder / 'plan.json'
        plan = json.loads(plan_path.read_bytes())
        plan.update(maxIds=5, selectedIds=[*PREFIX, CANDIDATE, 'A000001',
                                           'B000002'])
        self.fx.put(plan_path, plan)
        status_path = self.folder / 'status.json'
        status = json.loads(status_path.read_bytes())
        status.update(phase='blocked', completedIds=PREFIX, requestsThisRun=9,
                      error='RuntimeError: item ledger transition differs')
        self.fx.put(status_path, status)
        self.assertTrue(SCRIPT.is_file(), '一次性封存工具尚未实现')
        self.module = runpy.run_path(str(SCRIPT), run_name='salvage_test')

    def build(self):
        return self.module['build_document'](self.fx.root,
                                              queue_builder=self.fx.queue_builder)

    def test_check_binds_full_run_and_candidate_without_writing(self):
        document = self.build()
        self.assertEqual(document['kind'], 'mca-detail-blocked-run-salvage')
        self.assertEqual(document['runId'], RUN_ID)
        self.assertEqual(document['verifiedIds'], [*PREFIX, CANDIDATE])
        self.assertEqual(document['verifiedRequestSlots'], 9)
        self.assertEqual(len(document['runFilesSha256']), 25)
        self.assertEqual(document['queueSourceInventorySha256'], 'c' * 64)
        self.assertTrue(all(document[key] is False for key in FLAGS))
        candidate = document['candidateReceipt']
        self.assertEqual(candidate['institutionId'], CANDIDATE)
        self.assertEqual(candidate['requestSlots'], 3)
        target = self.folder / 'items' / CANDIDATE
        before = json.loads((target / 'ledger-before.json').read_bytes())
        after = json.loads((target / 'ledger-after.json').read_bytes())
        new = [datetime.fromisoformat(value)
               for value in after['requestStartedAtUtc'][-3:]]
        expired = datetime.fromisoformat(
            before['requestStartedAtUtc'][0])
        self.assertGreater(expired, new[0] - timedelta(hours=1))
        self.assertLessEqual(expired, new[-1] - timedelta(hours=1))
        self.assertEqual(candidate['startedAtUtc'],
                         after['requestStartedAtUtc'][-3])
        self.assertFalse((self.fx.root.parent / 'mca-detail-collection/salvages').exists())

    def test_exact_blocked_error_is_required(self):
        path = self.folder / 'status.json'
        status = json.loads(path.read_bytes())
        status['error'] = 'RuntimeError: different failure'
        self.fx.put(path, status)
        with self.assertRaisesRegex(RuntimeError, 'blocked|error|incident'):
            self.build()

    def test_tampered_candidate_endpoint_cannot_be_attested(self):
        path = (self.folder / 'items' / CANDIDATE / 'detail-checkpoints' /
                CANDIDATE / 'orgBaseDetail.json')
        path.write_bytes(b'{}\n')
        with self.assertRaises((RuntimeError, ValueError, KeyError)):
            self.build()

    def test_extra_run_file_cannot_be_silently_sealed(self):
        self.fx.put(self.folder / 'unexpected.json', {'claim': 'false'})
        with self.assertRaisesRegex(RuntimeError, 'inventory'):
            self.build()

    def test_attest_is_exclusive_and_does_not_rewrite_blocked_run(self):
        before = self.module['CORE']['inventory'](self.folder)
        result = self.module['attest'](self.fx.root,
                                       queue_builder=self.fx.queue_builder)
        self.assertEqual(result['verifiedRequestSlots'], 9)
        target = (self.fx.root.parent / 'mca-detail-collection/salvages' /
                  (RUN_ID + '.json'))
        self.assertTrue(target.is_file())
        self.assertEqual(self.module['CORE']['inventory'](self.folder), before)
        with self.assertRaises(FileExistsError):
            self.module['attest'](self.fx.root,
                                  queue_builder=self.fx.queue_builder)

    def test_verify_delegates_to_collector_and_detects_changed_original(self):
        self.module['attest'](self.fx.root,
                              queue_builder=self.fx.queue_builder)
        result = self.module['verify'](self.fx.root,
                                       queue_builder=self.fx.queue_builder)
        self.assertEqual(result['phase'], 'salvaged')
        self.assertEqual(result['verifiedIds'], [*PREFIX, CANDIDATE])
        self.assertEqual(result['verifiedRequestSlots'], 9)
        path = self.folder / 'status.json'
        status = json.loads(path.read_bytes())
        status['auxiliaryError'] = 'changed after attestation'
        self.fx.put(path, status)
        with self.assertRaisesRegex(RuntimeError, 'originals|SHA|inventory'):
            self.module['verify'](self.fx.root,
                                   queue_builder=self.fx.queue_builder)


if __name__ == '__main__':
    unittest.main()
