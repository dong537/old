"""Offline contract tests for the v3.35 community-facilities projection."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts' / 'build-community-facilities.py'


class CommunityFacilitiesProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'data' / 'master_org_v335_final.csv'
        self.source.parent.mkdir(parents=True)
        self.qc = self.root / 'qc' / 'v335_active_switch_check.json'
        self.qc.parent.mkdir(parents=True)
        self.rows = [
            self.row('facility-1', '社区日间照料中心', '幸福路 12 号', '幸福路12号',
                     '广东省', '广州市', '天河区'),
            self.row('facility-2', '社区养老服务站', '2组', '2组',
                     '广东省', '', '越秀区'),
            self.row('facility-3', '地址空缺设施', '', '', '北京市', '北京市', ''),
        ]
        self.write_source()

    @staticmethod
    def row(record_id, name, address, clean, province, city, district):
        return {
            'org_id': record_id,
            'org_name_norm': name,
            'province_g': province,
            'city_g': city,
            'district_g': district,
            'address': address,
            'addr_clean': clean,
            'facility_class': '村级/社区设施',
            'src_id': 'mca-community-20261215',
            'src_publisher': '民政部全国养老服务信息平台',
            'src_title': '全国养老服务信息平台-社区养老服务机构和设施全量导出',
            'src_url': 'https://yanglao.mca.gov.cn/#/index/communityServiceList',
            'src_as_of': '2026-12-15',
            'src_license': '公开可引用',
            'can_publish': '是',
            'phone': 'PRIVATE-CONTACT',
            'lng': '113.123456',
            'lat': '23.123456',
            'org_type_tags': 'PRIVATE-TAG',
            '工商状态': 'PRIVATE-REGISTRY',
        }

    def write_source(self):
        fields = list(self.rows[0])
        with self.source.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(self.rows)
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.qc.write_text(json.dumps({'sha256': {'master_v335': digest}}), encoding='utf-8')

    def module(self):
        self.assertTrue(SCRIPT.exists(), '社区设施公开投影脚本缺失')
        return runpy.run_path(str(SCRIPT))

    def test_projection_uses_whitelist_and_marks_missing_region_without_guessing(self):
        module = self.module()
        result = module['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                         expected_record_count=len(self.rows))
        manifest = result['manifest']
        records = [record for chunk in result['chunks'].values() for record in chunk['records']]
        by_id = {record['id']: record for record in records}

        self.assertEqual(manifest['recordCount'], 3)
        self.assertEqual(len(records), 3)
        self.assertEqual(by_id['facility-2']['city'], None)
        self.assertEqual(by_id['facility-2']['addressStatus'], 'suspect')
        self.assertEqual(by_id['facility-2']['address'], None)
        self.assertEqual(by_id['facility-3']['addressStatus'], 'not_provided')
        self.assertEqual(by_id['facility-3']['address'], None)
        self.assertEqual(by_id['facility-1']['address'], '幸福路12号')
        self.assertEqual(by_id['facility-1']['addressStatus'], 'recorded')
        self.assertEqual(set(by_id['facility-1']), {
            'id', 'name', 'province', 'city', 'district', 'address',
            'addressStatus', 'facilityClass', 'source',
        })
        encoded = json.dumps(result, ensure_ascii=False)
        for private_value in ('PRIVATE-CONTACT', 'PRIVATE-TAG', 'PRIVATE-REGISTRY', '113.123456'):
            self.assertNotIn(private_value, encoded)

        manifest_cities = [city for province in manifest['provinces'] for city in province['cities']]
        unassigned = next(city for city in manifest_cities if city['slug'] == 'unassigned')
        self.assertIsNone(unassigned['name'])
        self.assertEqual(unassigned['label'], '未标注地市')

    def test_untrusted_address_values_are_not_written_to_the_projection(self):
        suspicious = [
            ('同名机构', '同名机构', '同名机构'),
            ('坐标设施', '村委会，坐标：124.205655,47.216782', '村委会，坐标：124.205655,47.216782'),
            ('证件号设施', '130503196002105846', '130503196002105846'),
            ('嵌入证件号设施', '幸福路12号130503196002105846', '幸福路12号130503196002105846'),
            ('短地址设施', '115号', '115号'),
            ('遮蔽设施', '[已遮蔽]', '[已遮蔽]'),
            ('某村村养老服务站', '某村村养老服务站', '某村村养老服务站'),
        ]
        self.rows = [
            self.row(f'facility-{index}', name, address, clean, '四川省', '成都市', '武侯区')
            for index, (name, address, clean) in enumerate(suspicious, 1)
        ]
        self.write_source()
        module = self.module()
        result = module['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                         expected_record_count=len(self.rows))
        records = next(iter(result['chunks'].values()))['records']

        self.assertTrue(all(record['addressStatus'] == 'suspect' for record in records))
        self.assertTrue(all(record['address'] is None for record in records))
        encoded = json.dumps(records, ensure_ascii=False)
        self.assertNotIn('130503196002105846', encoded)
        self.assertNotIn('124.205655', encoded)
        self.assertNotIn('某村村养老服务站', [record['address'] for record in records])

    def test_registration_authority_label_in_an_address_is_suppressed(self):
        address = '农业东路与九如东路交叉口西南角郑东新区外国语学校门面房C14、C16、C17'
        cases = [
            (address + '法人登记机关', address),
            (address, address + '法人登记机关'),
            (address + '法人登记机关', address + '法人登记机关'),
            (address + ' 法人 登记机关 ', address + ' 法人\t登记机关 '),
        ]
        self.rows = [
            self.row(f'facility-{index}', '社区养老服务站', raw, clean, '河南省', '郑州市', '金水区')
            for index, (raw, clean) in enumerate(cases, 1)
        ]
        self.write_source()
        result = self.module()['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                                expected_record_count=len(self.rows))
        records = next(iter(result['chunks'].values()))['records']

        for record in records:
            with self.subTest(record_id=record['id']):
                self.assertIsNone(record['address'])
                self.assertEqual(record['addressStatus'], 'suspect')
        self.assertNotIn('登记机关', json.dumps(records, ensure_ascii=False))

    def test_duplicate_ids_and_nonpublishable_rows_block_the_whole_projection(self):
        self.rows[1]['org_id'] = self.rows[0]['org_id']
        self.write_source()
        with self.assertRaisesRegex(ValueError, 'duplicate_id'):
            self.module()['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                           expected_record_count=len(self.rows))

        self.rows[1]['org_id'] = 'facility-2'
        self.rows[1]['can_publish'] = '否'
        self.write_source()
        with self.assertRaisesRegex(ValueError, 'publication_gate'):
            self.module()['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                           expected_record_count=len(self.rows))

    def test_input_hash_must_match_the_v335_switch_receipt(self):
        self.qc.write_text(json.dumps({'sha256': {'master_v335': '0' * 64}}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'source_hash_mismatch'):
            self.module()['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                           expected_record_count=len(self.rows))

    def test_manifest_has_fixed_source_identity_and_default_preview_is_limited(self):
        module = self.module()
        result = module['build_dataset'](self.source, self.root / 'public', qc_path=self.qc,
                                         expected_record_count=len(self.rows))
        manifest = result['manifest']

        self.assertEqual(manifest['schemaVersion'], '1.0')
        self.assertEqual(manifest['datasetId'], 'community-facilities')
        self.assertEqual(manifest['source']['id'], 'mca-community-20261215')
        self.assertEqual(manifest['source']['asOf'], '2026-12-15')
        self.assertEqual(result['initial']['recordCount'], 1)
        self.assertLessEqual(len(result['initial']['records']), 10)

    def test_writer_outputs_versioned_chunks_and_manifest_references_existing_files(self):
        module = self.module()
        output = self.root / 'public' / 'data' / 'community-facilities'
        dataset = module['build_dataset'](self.source, output, qc_path=self.qc,
                                          expected_record_count=len(self.rows))
        module['write_dataset'](dataset, output)

        manifest = json.loads((output / 'manifest.v1.json').read_text(encoding='utf-8'))
        initial = json.loads((output / 'initial.v1.json').read_text(encoding='utf-8'))
        self.assertEqual(initial['recordCount'], 1)
        for province in manifest['provinces']:
            for city in province['cities']:
                relative = city['url'].replace('/data/community-facilities/', '', 1)
                self.assertTrue((output / relative).is_file())
        self.assertFalse(list(output.rglob('*.tmp')))


if __name__ == '__main__':
    unittest.main()
