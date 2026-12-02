"""离线测试：MCA 公开投影必须先证实来源与发布条件。"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-public-projection.py'
FIXTURE = runpy.run_path(str(PROJECT / 'tests/test_mca_observed_private_normalization.py'))
LOSSLESS = runpy.run_path(str(PROJECT / 'scripts/build-mca-lossless-private-details.py'))


class McAPublicProjectionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = FIXTURE['ModernPrivateNormalizationTests'](
            'test_verified_base_chain_preserves_values_states_and_each_source')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.export_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.export_dir.cleanup)
        self.output = Path(self.export_dir.name) / 'mca-official-projection.v1.json'

    def module(self):
        self.assertTrue(SCRIPT.exists(), '公开投影实现缺失')
        return runpy.run_path(str(SCRIPT))

    def source(self, *, agree=True):
        self.fixture.source.modern_batch()
        if agree:
            self.fixture.replace_detail_response('orgBaseDetail', {
                'axbe0001': 'ENTITY001', 'axbe0003': '甲养老院',
                'axbe0013': '测试路 1 号', 'areaCode': '110000000000',
                'axbe8004': 0.0, 'axbe8003': 4500.0,
                'ahae2572': 'PRIVATE-PERSON-NEVER-EXPORT',
            })
        self.fixture.build()
        LOSSLESS['build_lossless_private_details'](self.root)
        return self.fixture.read_output()['records'][0]

    def test_unfinished_private_stage_cannot_create_or_replace_export(self):
        self.source()
        module = self.module()
        self.output.write_bytes(b'old-verified-export')
        with self.assertRaises(ValueError):
            module['build_public_projection'](self.root, self.output)
        self.assertEqual(self.output.read_bytes(), b'old-verified-export')
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])

    def test_whitelist_projection_rechecks_each_raw_value_and_hides_private_paths(self):
        record = self.source()
        result = self.module()['project_record'](self.root, record)
        self.assertEqual(result['mcaId'], 'ENTITY001')
        self.assertEqual(result['fields']['facilityName']['value'], '甲养老院')
        self.assertEqual(result['fields']['listedBeds']['value'], 0)
        self.assertEqual(result['fields']['listedMonthlyFeeMin']['value'], 0.0)
        self.assertIsNone(result['fields']['nursingBeds']['value'])
        provenance = result['fields']['facilityName']['provenance']
        self.assertEqual({item['endpoint'] for item in provenance},
                         {'queryOrganizationDataList', 'orgBaseDetail'})
        self.assertTrue(all(len(item['responseSha256']) == 64 for item in provenance))
        encoded = json.dumps(result, ensure_ascii=False)
        self.assertNotIn('PRIVATE-CONTACT-NEVER-EXPORT', encoded)
        self.assertNotIn('PRIVATE-PERSON-NEVER-EXPORT', encoded)
        self.assertNotIn('national-observed-details-20261119/details', encoded)
        self.assertNotIn(str(self.root), encoded)

    def test_source_value_or_hash_tamper_is_rejected(self):
        record = self.source()
        module = self.module()
        changed = deepcopy(record)
        changed['fields']['facilityName'][0]['value'] = '伪造机构'
        with self.assertRaises(ValueError):
            module['project_record'](self.root, changed)
        changed = deepcopy(record)
        changed['fields']['facilityName'][0]['source']['fileSha256'] = '0' * 64
        with self.assertRaises(ValueError):
            module['project_record'](self.root, changed)

    def test_list_row_without_platform_id_is_rejected_even_if_wrapper_is_rehashed(self):
        record = self.source()
        relative = record['fields']['facilityName'][0]['source']['file']
        path = self.root / relative
        wrapper = json.loads(path.read_text(encoding='utf-8'))
        wrapper['response']['data']['records'][0].pop('axbe0001')
        path.write_text(json.dumps(wrapper, ensure_ascii=False), encoding='utf-8')
        new_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        for observations in record['fields'].values():
            for evidence in observations:
                if evidence['source']['file'] == relative:
                    evidence['source']['fileSha256'] = new_hash
        with self.assertRaisesRegex(ValueError, 'field_source_identity'):
            self.module()['project_record'](self.root, record)

    def test_conflicting_list_and_detail_values_block_publication(self):
        record = self.source(agree=False)
        with self.assertRaisesRegex(ValueError, 'field_conflict'):
            self.module()['project_record'](self.root, record)

    def test_release_checks_require_independent_coverage_and_field_approval(self):
        checks = self.module()['release_blockers']
        coverage = {'nationalComplete': True, 'snapshotVerified': True,
                    'publishable': True, 'summary': {
                        'zeroOmissionProven': True,
                        'sourceChangedDuringAudit': False, 'reasons': []},
                    'auditFingerprintSha256': 'a' * 64}
        field = {'scope': 'modern_private_institution_endpoints',
                 'productionReady': True, 'snapshotVerified': True,
                 'publishable': True, 'blockingCodes': [],
                 'gates': {key: True for key in
                           self.module()['FIELD_GATE_NAMES']},
                 'inputFileSetSha256': 'b' * 64,
                 'fieldContractSha256': 'c' * 64}
        self.assertEqual(checks(coverage, field, 'b' * 64), [])
        coverage['summary']['zeroOmissionProven'] = False
        self.assertIn('coverage_unproven', checks(coverage, field, 'b' * 64))
        coverage['summary']['zeroOmissionProven'] = True
        field['gates']['bulk_republication_review_complete'] = False
        self.assertIn('field_release_unapproved', checks(coverage, field, 'b' * 64))
        field['gates']['bulk_republication_review_complete'] = True
        self.assertIn('field_source_changed', checks(coverage, field, 'd' * 64))

    def test_writer_is_atomic_and_excludes_unapproved_fields_after_verified_gate(self):
        self.source()
        module = self.module()
        source = module['HANDOFF']['normalization_source'](self.root)
        proof = {**source,
                 'normalizedSha256': 'd' * 64,
                 'losslessSha256': 'e' * 64,
                 'coverageAuditSha256': 'f' * 64,
                 'fieldContractSha256': '1' * 64}
        builder = module['build_public_projection']
        with patch.dict(builder.__globals__, {'preflight': lambda _root: proof}):
            summary = builder(self.root, self.output)
        self.assertEqual(summary['recordCount'], 1)
        document = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertEqual(document['recordCount'], 1)
        self.assertEqual(document['records'][0]['fields']['facilityName']['value'],
                         '甲养老院')
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])
        raw = self.output.read_text(encoding='utf-8')
        self.assertNotIn('PRIVATE-CONTACT-NEVER-EXPORT', raw)
        self.assertNotIn('PRIVATE-PERSON-NEVER-EXPORT', raw)


if __name__ == '__main__':
    unittest.main()
