"""Offline tests for the verified, lossless MCA detail adapter."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-lossless-private-details.py'
FIXTURES = runpy.run_path(str(PROJECT / 'tests/test_mca_field_production_gate.py'))
OUTPUT = 'national-observed-lossless-details-private.v1.json'


class LosslessPrivateDetailsTests(unittest.TestCase):
    def setUp(self):
        self.source = FIXTURES['FieldProductionGateTests'](
            'test_complete_modern_provenance_can_pass_without_publication')
        self.source.setUp()
        self.addCleanup(self.source.doCleanups)
        self.root = self.source.root

    def test_verified_snapshot_keeps_entire_nested_detail_without_interpreting_it(self):
        base = {
            'axbe0003': '甲养老院',
            'ahae0702': None,
            'ahae2572': 'PRIVATE-CONTACT',
            'orgBaseInfo': {'hae15': {'unknownCode': '0', 'amount': 0, 'items': []}},
        }
        care = {
            'ahae2347': 0,
            'ahae2323': None,
            'hae4List': [{'createBy': 'PRIVATE-OPERATOR', 'axbe4005': None}],
        }
        original_details = self.source.details
        self.source.details = lambda identifier='ENTITY001': original_details(
            identifier, base=base, care=care)
        self.source.modern_batch()
        detail_path = (self.root / 'national-observed-details-20261119' /
                       'details' / 'ENTITY001.json')
        source_bytes = detail_path.read_bytes()
        original = json.loads(source_bytes)

        self.assertTrue(SCRIPT.exists(), 'lossless private detail adapter is missing')
        summary = runpy.run_path(str(SCRIPT))['build_lossless_private_details'](self.root)
        document = json.loads((self.root / OUTPUT).read_text(encoding='utf-8'))

        self.assertEqual(summary['recordCount'], 1)
        self.assertEqual(document['recordCount'], 1)
        self.assertFalse(document['publishable'])
        self.assertFalse(document['nationalComplete'])
        self.assertFalse(document['snapshotVerified'])
        self.assertEqual(document['fieldSemantics'], 'unreviewed')
        self.assertEqual(document['privacyReview'], 'required')
        record = document['records'][0]
        self.assertEqual(record['mcaId'], 'ENTITY001')
        self.assertEqual(record['detail'], original)
        self.assertEqual(record['source']['file'],
                         'national-observed-details-20261119/details/ENTITY001.json')
        self.assertEqual(record['source']['fileSha256'],
                         hashlib.sha256(source_bytes).hexdigest())
        self.assertEqual(detail_path.read_bytes(), source_bytes)
        data = record['detail']['endpoints']['orgBaseDetail']['response']['data']
        self.assertIsNone(data['ahae0702'])
        self.assertNotIn('notObserved', data)
        self.assertEqual(data['orgBaseInfo']['hae15']['unknownCode'], '0')
        self.assertEqual(data['orgBaseInfo']['hae15']['amount'], 0)
        self.assertEqual(data['ahae2572'], 'PRIVATE-CONTACT')

    def test_overlay_queue_includes_each_owned_detail_once(self):
        base = self.source.modern_batch(descendants=True)
        self.source.modern_batch(True, base)

        runpy.run_path(str(SCRIPT))['build_lossless_private_details'](self.root)
        document = json.loads((self.root / OUTPUT).read_text(encoding='utf-8'))

        self.assertEqual(document['recordCount'], 2)
        self.assertEqual([row['mcaId'] for row in document['records']],
                         ['ENTITY001', 'ENTITY002'])
        self.assertEqual([row['source']['file'].split('/')[0]
                          for row in document['records']],
                         ['national-observed-details-20261119',
                          'national-level4-observed-details-v1'])
        for row in document['records']:
            path = self.root / row['source']['file']
            self.assertEqual(row['detail'], json.loads(path.read_bytes()))

    def test_invalid_source_chain_cannot_replace_existing_output(self):
        self.source.modern_batch()
        build = runpy.run_path(str(SCRIPT))['build_lossless_private_details']
        build(self.root)
        output = self.root / OUTPUT
        original = output.read_bytes()
        (self.root / 'national-observed-details-20261119' / 'manifest.json').unlink()

        with self.assertRaisesRegex(ValueError, 'source_chain_unverified'):
            build(self.root)
        self.assertEqual(output.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
