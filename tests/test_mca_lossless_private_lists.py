"""Offline tests for complete private list-row evidence from audited MCA pages."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch
import base64


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-lossless-private-lists.py'
FIXTURES = runpy.run_path(str(PROJECT / 'tests/test_mca_observed_private_normalization.py'))
OUTPUT = 'national-observed-lossless-lists-private.v1.json'
PARTIAL_FIXTURES = runpy.run_path(str(PROJECT / 'tests/test_mca_incremental_details.py'))
PARTIAL_OUTPUT = 'national-partial-observed-lossless-lists-private.v1.json'


class LosslessPrivateListsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = FIXTURES['ModernPrivateNormalizationTests'](
            'test_verified_base_chain_preserves_values_states_and_each_source')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root

    def build(self):
        self.assertTrue(SCRIPT.exists(), 'private list-row adapter is missing')
        return runpy.run_path(str(SCRIPT))['build_lossless_private_lists'](self.root)

    def output(self):
        return json.loads((self.root / OUTPUT).read_text(encoding='utf-8'))

    def test_preserves_unknown_nested_null_and_conflicting_source_values(self):
        original_page = self.fixture.source.page

        def enriched_page(rows, folder='area-110000000000'):
            return original_page([{**row, 'unmapped': {'items': [None, 0, '',
                                             {'sensitive': 'PRIVATE-LIST-VALUE'}]},
                                   'explicitNull': None} for row in rows], folder=folder)

        self.fixture.source.page = enriched_page
        self.fixture.source.modern_batch()
        summary = self.build()
        output = self.output()
        page = self.root / 'national-area-first-pages-20261119/area-110000000000/pages/00001.json'
        original = json.loads(page.read_bytes())
        record = output['records'][0]
        observation = record['listObservations'][0]

        self.assertEqual(summary['recordCount'], 1)
        self.assertEqual(output['observationCount'], 1)
        self.assertFalse(output['publishable'])
        self.assertEqual(observation['row'], original['response']['data']['records'][0])
        self.assertEqual(observation['row']['explicitNull'], None)
        self.assertNotIn('missingField', observation['row'])
        self.assertEqual(observation['row']['unmapped']['items'][3]['sensitive'],
                         'PRIVATE-LIST-VALUE')
        self.assertEqual(observation['source']['endpoint'], 'queryOrganizationDataList')
        self.assertEqual(observation['source']['rowNumber'], 1)
        self.assertEqual(observation['source']['pageNumber'], 1)
        self.assertEqual(observation['source']['fileSha256'],
                         hashlib.sha256(page.read_bytes()).hexdigest())
        self.assertEqual(observation['source']['responseSha256'],
                         original['responseSha256'])
        self.assertEqual(observation['source']['requestedAtUtc'],
                         original['requestedAtUtc'])
        self.assertEqual(observation['source']['fetchedAtUtc'],
                         original['fetchedAtUtc'])
        detail = self.root / 'national-observed-details-20261119/details/ENTITY001.json'
        self.assertNotEqual(observation['row']['axbe0003'],
                            json.loads(detail.read_bytes())['endpoints']
                            ['orgBaseDetail']['response']['data']['axbe0003'])

    def test_two_rows_with_one_id_remain_two_distinct_observations(self):
        queue = self.fixture.source.modern_batch()
        folder = 'national-area-first-pages-20261119/area-110000000000'
        self.fixture.source.page([
            {'axbe0001': 'ENTITY001', 'rawSequence': 1, 'nullable': None},
            {'axbe0001': 'ENTITY001', 'rawSequence': 2},
        ], folder=folder)
        page = self.root / folder / 'pages/00001.json'
        wrapper = json.loads(page.read_bytes())
        item = queue['items'][0]
        reference = item['sourcePages'][0]
        reference['storedFileSha256'] = hashlib.sha256(page.read_bytes()).hexdigest()
        reference['responseSha256'] = wrapper['responseSha256']
        reference['areaIssues'] = ['duplicateIds']
        reference['listCoverageVerified'] = False
        item['sourcePages'].append(dict(reference))
        item['listCoverageVerified'] = False
        item['listCoverageIssues'] = ['duplicateIds']
        self.fixture.reattest_base_queue(queue)
        self.assertTrue(self.fixture.source.audit()['sourceBatchVerification']
                        ['national-observed-details-20261119']['verified'])

        self.build()
        record = self.output()['records'][0]
        self.assertEqual(self.output()['observationCount'], 2)
        self.assertEqual([entry['source']['rowNumber'] for entry in
                          record['listObservations']], [1, 2])
        self.assertEqual([entry['row']['rawSequence'] for entry in
                          record['listObservations']], [1, 2])
        self.assertIn('nullable', record['listObservations'][0]['row'])
        self.assertNotIn('nullable', record['listObservations'][1]['row'])
        self.assertFalse(record['listObservations'][0]['source']
                         ['listCoverageVerified'])

    def test_tampered_source_cannot_replace_existing_output(self):
        self.fixture.source.modern_batch()
        self.build()
        output = self.root / OUTPUT
        original = output.read_bytes()
        page = self.root / 'national-area-first-pages-20261119/area-110000000000/pages/00001.json'
        page.write_bytes(page.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(output.read_bytes(), original)

    def test_overlay_keeps_base_and_incremental_list_rows(self):
        base = self.fixture.source.modern_batch(descendants=True)
        self.fixture.source.modern_batch(True, base)

        self.build()
        output = self.output()
        self.assertEqual(output['recordCount'], 2)
        self.assertEqual(output['observationCount'], 2)
        self.assertEqual([row['mcaId'] for row in output['records']],
                         ['ENTITY001', 'ENTITY002'])
        for row in output['records']:
            observation = row['listObservations'][0]
            page = self.root / observation['source']['file']
            original = json.loads(page.read_bytes())
            self.assertEqual(observation['row'],
                             original['response']['data']['records'][0])
            self.assertEqual(observation['source']['fileSha256'],
                             hashlib.sha256(page.read_bytes()).hexdigest())


class PartialLosslessPrivateListsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = PARTIAL_FIXTURES['IncrementalDetailsTests'](
            'test_partial_manifest_yields_real_observed_ids_only')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.module = runpy.run_path(str(SCRIPT))

    def build(self):
        return self.module['build_partial_lossless_private_lists'](self.root)

    def test_current_partial_pages_export_without_details_or_national_completion(self):
        path = self.fixture.first / 'area-440000000000/pages/00001.json'
        wrapper = json.loads(path.read_bytes())
        wrapper['response']['data']['records'][0].update(
            unknown={'items': [None, '', 0, {'private': 'UNCHANGED'}]}, explicitNull=None)
        raw = json.dumps(wrapper['response'], separators=(',', ':')).encode()
        wrapper['responseSha256'] = hashlib.sha256(raw).hexdigest()
        wrapper['rawBodyBase64'] = base64.b64encode(raw).decode()
        path.write_text(json.dumps(wrapper), encoding='utf-8')
        self.fixture._manifest()

        result = self.build()
        output = json.loads((self.root / PARTIAL_OUTPUT).read_bytes())
        self.assertEqual(result['observationCount'], 2)
        self.assertEqual(output['completedAreaCount'], 1)
        self.assertEqual(output['pendingAreaCount'], 1)
        self.assertEqual(output['scope'], 'partial_first_page_mca_lossless_private_lists')
        self.assertTrue(output['partialObservation'])
        self.assertFalse(output['nationalComplete'])
        self.assertFalse(output['publishable'])
        self.assertFalse(output['snapshotVerified'])
        self.assertEqual(output['records'][0]['row'],
                         wrapper['response']['data']['records'][0])
        self.assertEqual(output['records'][0]['source']['requestedAtUtc'], None)
        self.assertEqual(output['records'][0]['source']['requestedAtState'], 'absent')
        self.assertEqual(output['records'][0]['source']['rowNumber'], 1)
        self.assertEqual(len(output['pages']), 1)
        self.assertEqual(output['pages'][0]['fileSha256'],
                         hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse((self.root / OUTPUT).exists())

    def test_partial_source_tamper_does_not_replace_output(self):
        self.build()
        path = self.root / PARTIAL_OUTPUT
        original = path.read_bytes()
        manifest_path = self.fixture.first / 'manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['completedAreaCount'] = 900
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(path.read_bytes(), original)

    def test_source_growth_during_export_keeps_previous_output(self):
        self.build()
        original = (self.root / PARTIAL_OUTPUT).read_bytes()
        real_build = self.module['partial_dependencies']()['build_partial_queue']
        dependency = self.module['partial_dependencies']()
        calls = []

        def grow_after_first_audit(*args):
            result = real_build(*args)
            calls.append(result)
            if len(calls) == 1:
                self.fixture._page('440100000000', ['ID000003'])
                self.fixture._manifest()
            return result

        with patch.dict(dependency, {'build_partial_queue': grow_after_first_audit}):
            with self.assertRaisesRegex(ValueError, 'source_changed_during_normalization'):
                self.build()
        self.assertEqual((self.root / PARTIAL_OUTPUT).read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
