"""Offline behavior tests for the private province-root detail ID queue."""

from __future__ import annotations

import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-root-detail-queue-v1.py'
SHA = 'a' * 64


def source(page, run='rootraw-20261120-0001'):
    return {
        'runId': run,
        'areaCode': '410000000000',
        'pageNumber': page,
        'pagePath': f'national-root-page-raw-v1/runs/{run}/pages/area-410000000000/{page:05d}.json',
        'storedFileSha256': SHA,
        'sourceResponseSha256': 'b' * 64,
        'fetchedAtUtc': '2026-11-20T10:00:00+00:00',
    }


class RootDetailQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert SCRIPT.is_file(), 'root-detail queue builder must exist'
        cls.module = runpy.run_path(str(SCRIPT), run_name='root_detail_queue_test')

    def test_deduplicates_exact_ids_retains_all_sources_and_excludes_completed(self):
        pages = [
            {'source': source(2), 'records': [{'axbe0001': '00123'},
                                              {'axbe0001': 'Alpha_123'}]},
            {'source': source(3), 'records': [{'axbe0001': '00123'},
                                              {'axbe0001': 'ALPHA_123'}]},
        ]
        queue = self.module['build_document'](SHA, pages, {'Alpha_123'})
        self.assertEqual(queue['sourcePageCount'], 2)
        self.assertEqual(queue['observedRows'], 4)
        self.assertEqual(queue['observedIdCount'], 3)
        self.assertEqual(queue['alreadyCompletedIdCount'], 1)
        self.assertEqual(queue['pendingIdCount'], 2)
        self.assertEqual([item['institutionId'] for item in queue['items']],
                         ['00123', 'ALPHA_123'])
        self.assertEqual([s['pageNumber'] for s in queue['items'][0]['sourcePages']],
                         [2, 3])
        self.assertFalse(queue['publishable'])
        self.assertFalse(queue['nationalComplete'])

    def test_duplicate_id_on_same_page_and_unsupported_id_fail(self):
        with self.assertRaisesRegex(RuntimeError, 'duplicate ID on one page'):
            self.module['build_document'](SHA, [
                {'source': source(2), 'records': [
                    {'axbe0001': '00123'}, {'axbe0001': '00123'}]}], set())
        with self.assertRaisesRegex(RuntimeError, 'unsupported institution ID'):
            self.module['build_document'](SHA, [
                {'source': source(2), 'records': [{'axbe0001': 12345}]}], set())

    def test_check_is_read_only_and_snapshot_is_immutable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pages = [{'source': source(2),
                      'records': [{'axbe0001': '00123'}]}]
            loaders = {'source_loader': lambda _root: (SHA, pages),
                       'completed_loader': lambda _root: set()}
            checked = self.module['check'](root, **loaders)
            self.assertEqual(checked['pendingIdCount'], 1)
            self.assertFalse((root / 'national-root-detail-queue-v1').exists())
            saved = self.module['build_snapshot'](
                root, 'rootqueue-20261120-0001', **loaders)
            folder = root / 'national-root-detail-queue-v1/snapshots/rootqueue-20261120-0001'
            self.assertTrue((folder / 'receipt.json').is_file())
            self.assertEqual(saved['pendingIdCount'], 1)
            self.assertEqual(json.loads((folder / 'queue.json').read_text(encoding='utf-8'))['items'][0]['institutionId'], '00123')
            self.assertEqual(self.module['verify_snapshot'](root, 'rootqueue-20261120-0001')['pendingIdCount'], 1)
            with self.assertRaises(FileExistsError):
                self.module['build_snapshot'](
                    root, 'rootqueue-20261120-0001', **loaders)
            (folder / 'queue.json').write_text('{"tampered":true}', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'receipt or item count differs'):
                self.module['verify_snapshot'](root, 'rootqueue-20261120-0001')

    def test_source_failure_does_not_create_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def unsealed(_root):
                raise RuntimeError('province run unsealed')

            with self.assertRaisesRegex(RuntimeError, 'unsealed'):
                self.module['build_snapshot'](
                    root, 'rootqueue-20261120-0001',
                    source_loader=unsealed,
                    completed_loader=lambda _root: set())
            self.assertFalse((root / 'national-root-detail-queue-v1').exists())

    def test_only_named_blocked_run_uses_independent_recovery_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'national-root-page-raw-v1/runs/rootraw-20261120-0001'
            folder.mkdir(parents=True)
            receipt = {'filesSha256': {'pages/area-410000000000/00002.json': SHA}}
            raw = self.module['RAW']
            prior = raw.get('verify_recovery')
            calls = []
            raw['verify_recovery'] = lambda value: calls.append(value) or receipt
            try:
                found = self.module['receipt_for_run'](
                    root, folder, {'phase': 'blocked'})
                self.assertIs(found, receipt)
                self.assertEqual(calls, [root])
                with self.assertRaises((FileNotFoundError, RuntimeError)):
                    self.module['receipt_for_run'](
                        root, folder, {'phase': 'finished'})
                self.assertEqual(calls, [root])
            finally:
                if prior is None:
                    del raw['verify_recovery']
                else:
                    raw['verify_recovery'] = prior

    def test_production_rejects_source_or_completion_injection(self):
        with self.assertRaisesRegex(RuntimeError, 'production.*injection'):
            self.module['check'](
                self.module['ROOT'],
                source_loader=lambda _root: (SHA, []),
                completed_loader=lambda _root: set())


if __name__ == '__main__':
    unittest.main()
