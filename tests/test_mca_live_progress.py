"""Read-only integration tests for incremental plus historical MCA statistics."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/report-mca-live-progress.py'
FIXTURES = runpy.run_path(str(PROJECT / 'tests/test_mca_incremental_details.py'))
HISTORICAL = runpy.run_path(str(PROJECT / 'tests/test_mca_pipeline_progress.py'))


class McaLiveProgressTests(unittest.TestCase):
    def setUp(self):
        self.source = FIXTURES['IncrementalDetailsTests'](
            'test_partial_manifest_yields_real_observed_ids_only')
        self.source.setUp()
        self.addCleanup(self.source.doCleanups)
        self.root = self.source.root

    def module(self):
        self.assertTrue(SCRIPT.exists(), 'read-only live progress report is missing')
        return runpy.run_path(str(SCRIPT))

    def save_historical(self, identifier):
        save = HISTORICAL['save']
        name = 'area-440000000000-legacy'
        endpoints = {endpoint: self.source._detail_wrapper(endpoint, identifier)
                     for endpoint in ('orgBaseDetail', 'yangLaoOrgDetail')}
        save(self.root / name / f'details/{identifier}.json',
             {'schemaVersion': 1, 'institutionId': identifier, 'endpoints': endpoints})

    def test_complete_pairs_union_avoids_double_counting_and_retains_baseline(self):
        self.assertEqual(self.source._run('report-source', max_ids=2)['exitCode'], 0)
        self.save_historical('ID000001')
        self.save_historical('ID000003')
        HISTORICAL['save'](
            self.root / 'area-440000000000-legacy/pages/00001.json',
            HISTORICAL['list_page']('440000000000', 1, [
                {'axbe0001': 'ID000001', 'axbe0003': 'PRIVATE-NAME'},
                {'axbe0001': 'ID000003'},
            ]))

        report = self.module()['report_live_progress'](self.root)
        self.assertEqual(report['state'], 'consistent')
        self.assertEqual(report['baseline']['observed']['idsWithValidDetailPairs'], 2)
        self.assertEqual(report['incremental']['state'], 'verified_local_cache')
        self.assertEqual(report['incremental']['counts']['completedDualEndpointIds'], 2)
        self.assertEqual(report['combined']['validDetailIdUnion'], 3)
        self.assertEqual(report['combined']['baselineIncrementalOverlap'], 1)
        self.assertEqual(report['combined']['observedIdsWithCompleteDetails'], 3)
        self.assertEqual(report['combined']['observedIdsMissingCompleteDetails'], 0)
        serialized = json.dumps(report, ensure_ascii=False)
        self.assertNotIn('ID000001', serialized)
        self.assertNotIn('PRIVATE-NAME', serialized)
        self.assertFalse(report['nationalComplete'])
        self.assertFalse(report['publishable'])

    def test_single_endpoint_is_partial_and_never_complete(self):
        self.source._run('partial-source', max_ids=1)
        (self.source.output / 'details/ID000001.json').unlink()
        (self.source.output /
         'detail-checkpoints/ID000001/yangLaoOrgDetail.json').unlink()

        report = self.module()['report_live_progress'](self.root)
        self.assertEqual(report['state'], 'consistent')
        self.assertEqual(report['incremental']['counts']['completedDualEndpointIds'], 0)
        self.assertEqual(report['incremental']['counts']['partialCheckpointEndpointFiles'], 1)
        self.assertEqual(report['incremental']['counts']['idsWithPartialCheckpoints'], 1)
        self.assertEqual(report['combined']['observedIdsMissingCompleteDetails'], 2)

    def test_corrupt_incremental_source_is_an_explicit_error_not_zero(self):
        self.source._run('corrupt-source', max_ids=1)
        path = self.source.output / 'detail-checkpoints/ID000001/orgBaseDetail.json'
        item = json.loads(path.read_bytes())
        item['responseSha256'] = '0' * 64
        path.write_text(json.dumps(item), encoding='utf-8')

        report = self.module()['report_live_progress'](self.root)
        self.assertEqual(report['state'], 'error')
        self.assertEqual(report['error']['phase'], 'incremental_cache')
        self.assertEqual(report['incremental']['state'], 'error')
        self.assertIsNone(report['incremental']['counts'])
        self.assertIsNone(report['combined'])
        self.assertNotIn('ID000001', json.dumps(report))

    def test_empty_incremental_cache_is_not_started(self):
        self.source.output.mkdir()
        report = self.module()['report_live_progress'](self.root)
        self.assertEqual(report['state'], 'consistent')
        self.assertEqual(report['incremental']['state'], 'not_started')
        self.assertEqual(report['incremental']['counts']['completedDualEndpointIds'], 0)
        self.assertEqual(report['incremental']['source']['state'], 'verified_partial_first_pages')
        self.assertEqual(report['combined']['observedIdsMissingCompleteDetails'], 2)

    def test_source_mutation_during_report_is_inconsistent(self):
        module = self.module()
        original = module['BASELINE']['audit']

        def changed(root, **kwargs):
            result = original(root, **kwargs)
            HISTORICAL['save'](root / 'batch-runs/tree-new.status.json',
                               {'phase': 'running'})
            return result

        with patch.dict(module['BASELINE'], {'audit': changed}):
            report = module['report_live_progress'](self.root)
        self.assertEqual(report['state'], 'inconsistent')
        self.assertEqual(report['error']['code'], 'source_changed_during_report')
        self.assertIsNone(report['combined'])

    def test_cli_json_and_chinese_summary_never_write_files(self):
        self.module()
        before = {str(path.relative_to(self.root)): path.read_bytes()
                  for path in self.root.rglob('*') if path.is_file()}
        json_run = subprocess.run([sys.executable, str(SCRIPT), '--json',
                                   '--root', str(self.root)], capture_output=True,
                                  text=True, encoding='utf-8', check=False)
        self.assertEqual(json_run.returncode, 0, json_run.stderr)
        self.assertEqual(json.loads(json_run.stdout)['state'], 'consistent')
        text_run = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root)],
                                  capture_output=True, text=True, encoding='utf-8',
                                  check=False)
        self.assertEqual(text_run.returncode, 0, text_run.stderr)
        self.assertIn('完整双端点详情', text_run.stdout)
        self.assertIn('不能视为全国全量', text_run.stdout)
        after = {str(path.relative_to(self.root)): path.read_bytes()
                 for path in self.root.rglob('*') if path.is_file()}
        self.assertEqual(after, before)


if __name__ == '__main__':
    unittest.main()
