"""Offline regression tests for promoting audited incremental MCA details."""

import importlib
import json
import runpy
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-detail-promotion-baseline.py'
ONE, TWO = 'ID000001', 'ID000002'


class DetailPromotionBaselineTests(unittest.TestCase):
    def setUp(self):
        fixture_class = importlib.import_module(
            'tests.test_mca_incremental_details').IncrementalDetailsTests
        self.fixture = fixture_class(
            'test_partial_manifest_yields_real_observed_ids_only')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.module = runpy.run_path(str(SCRIPT))
        self.final = self.fixture.root / 'national-observed-details-20261119'
        self.followup = self.fixture.root / 'national-area-followup-pages-20261119'
        self.baseline = self.final / 'promotion-baseline.v1.json'

    def _paths(self):
        return (self.fixture.seed, self.fixture.tree, self.fixture.first,
                self.followup, self.fixture.output, self.final)

    def _finish_lists(self):
        self.fixture._page('440100000000', [])
        self.fixture._manifest()

    def test_apply_preserves_raw_files_and_records_complete_and_partial_ids(self):
        self.assertEqual(self.fixture._run('incremental-001')['exitCode'], 1)
        queue = self.fixture.module['build_partial_queue'](
            self.fixture.seed, self.fixture.tree, self.fixture.first)
        self.fixture.module['FETCHER']['save_json'](
            self.fixture.output / 'sources' / f'{TWO}.json',
            self.fixture.module['_source_binding'](queue, queue['items'][1]))
        source = (self.fixture.output / 'detail-checkpoints' / TWO /
                  'orgBaseDetail.json')
        self.fixture.module['FETCHER']['save_json'](
            source, self.fixture._detail_wrapper('orgBaseDetail', TWO))
        self._finish_lists()

        result = self.module['apply_baseline'](*self._paths())
        self.assertEqual(result['completedDetailCount'], 1)
        self.assertEqual(result['uniqueIdCount'], 2)
        self.assertEqual([item['institutionId'] for item in result['entries']],
                         [ONE, TWO])
        self.assertEqual(result['entries'][1]['endpointFiles'].keys(),
                         {'orgBaseDetail'})
        self.assertIsNone(result['entries'][1]['detailFileSha256'])
        self.assertEqual(source.read_bytes(), (self.final /
            'detail-checkpoints' / TWO / 'orgBaseDetail.json').read_bytes())
        self.assertEqual(self.fixture.calls, [(ONE, 60, 1, True)])
        self.assertEqual(self.module['check_baseline'](*self._paths()), result)

    def test_existing_baseline_is_idempotent_without_rewriting_report(self):
        self.fixture._run('incremental-001', max_ids=2)
        self._finish_lists()
        first = self.module['apply_baseline'](*self._paths())
        bytes_before = self.baseline.read_bytes()
        report = self.fixture.output / 'promotion-final-manifest.json'
        report_before = report.read_bytes()
        second = self.module['apply_baseline'](*self._paths())
        self.assertEqual(first, second)
        self.assertEqual(bytes_before, self.baseline.read_bytes())
        self.assertEqual(report_before, report.read_bytes())

    def test_tampered_endpoint_blocks_check_without_altering_baseline(self):
        self.fixture._run('incremental-001')
        self._finish_lists()
        self.module['apply_baseline'](*self._paths())
        original = self.baseline.read_bytes()
        path = self.final / 'detail-checkpoints' / ONE / 'orgBaseDetail.json'
        value = json.loads(path.read_text(encoding='utf-8'))
        value['responseSha256'] = '0' * 64
        path.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaises((ValueError, RuntimeError)):
            self.module['check_baseline'](*self._paths())
        self.assertEqual(original, self.baseline.read_bytes())

    def test_tampered_baseline_or_source_binding_blocks_reuse(self):
        self.fixture._run('incremental-001')
        self._finish_lists()
        self.module['apply_baseline'](*self._paths())
        original = self.baseline.read_bytes()
        value = json.loads(original)
        value['completedDetailCount'] = 2
        self.baseline.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'baseline differs'):
            self.module['check_baseline'](*self._paths())
        self.baseline.write_bytes(original)
        binding = self.fixture.output / 'sources' / f'{ONE}.json'
        source = json.loads(binding.read_text(encoding='utf-8'))
        source['attestedAtUtc'] = '2026-11-19T12:00:00+00:00'
        binding.write_text(json.dumps(source), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'baseline differs'):
            self.module['check_baseline'](*self._paths())

    def test_new_final_cache_without_network_status_is_not_baseline_data(self):
        self.fixture._run('incremental-001')
        self._finish_lists()
        self.module['apply_baseline'](*self._paths())
        extra = self.final / 'detail-checkpoints' / TWO / 'orgBaseDetail.json'
        self.fixture.module['FETCHER']['save_json'](
            extra, self.fixture._detail_wrapper('orgBaseDetail', TWO))
        with self.assertRaisesRegex(ValueError, 'unattributed'):
            self.module['check_baseline'](*self._paths())

    def test_unattributed_final_cache_blocks_apply_before_copy(self):
        self.fixture._run('incremental-001')
        self._finish_lists()
        extra = self.final / 'detail-checkpoints' / TWO / 'orgBaseDetail.json'
        self.fixture.module['FETCHER']['save_json'](
            extra, self.fixture._detail_wrapper('orgBaseDetail', TWO))
        with self.assertRaisesRegex(ValueError, 'unattributed'):
            self.module['apply_baseline'](*self._paths())
        self.assertFalse(self.baseline.exists())
        self.assertFalse((self.final / 'detail-checkpoints' / ONE).exists())

    def test_existing_network_status_chain_blocks_new_baseline(self):
        self.fixture._run('incremental-001')
        self._finish_lists()
        runs = self.final / 'batch-runs'
        runs.mkdir(parents=True)
        (runs / 'detail-20261119-auto-0001.status.json').write_text(
            '{}', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'network status'):
            self.module['apply_baseline'](*self._paths())
        self.assertFalse(self.baseline.exists())


if __name__ == '__main__':
    unittest.main()
