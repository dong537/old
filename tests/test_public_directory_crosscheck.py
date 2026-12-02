import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'crosscheck-public-directories.py'


def load_module():
    spec = importlib.util.spec_from_file_location('public_directories', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def credit(prefix):
    alphabet = '0123456789ABCDEFGHJKLMNPQRTUWXY'
    weights = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
    return prefix + alphabet[(31 - sum(alphabet.index(c) * w for c, w in zip(prefix, weights)) % 31) % 31]


class DirectoryCrosscheckTests(unittest.TestCase):
    def setUp(self):
        self.m = load_module()
        self.code = credit('91440101000000001')
        self.company = '广州市康宁养老服务有限公司'
        self.registry = [{'creditCode': self.code, 'name': self.company, 'province': '广东省',
                          'city': '广州市', 'address': '广州市天河区康宁路88号', 'evidence': {'kind': 'test'}}]
        self.institutions = [{'institutionId': 'facility-1', 'institutionName': '康宁养老院',
                              'province': '广东省', 'city': '广州市', 'address': '广州市天河区康宁路88号', 'candidates': []}]

    def page(self, body='', address='广东省广州市天河区康宁路88号', extra=''):
        return f'<main><h1>康宁养老院</h1><dl><dt>地址</dt><dd>{address}</dd></dl><article class="institution-intro">{body}</article>{extra}</main>'

    def observe(self, html):
        return self.m.parse_detail(html, 'https://www.anyang100.com/guangzhou/insitution/123.html')

    def test_operator_relation_preserves_source_without_claiming_current_verification(self):
        o = self.observe(self.page(f'本院由{self.company}负责运营。'))
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(o)
        self.assertEqual([x['institutionId'] for x in r['institutionLinks']], ['facility-1'])
        self.assertEqual(r['subjectLeads'][0]['creditCode'], self.code)
        self.assertEqual(r['subjectLeads'][0]['role'], 'source_reported_operator')
        self.assertFalse(r['subjectLeads'][0]['operatingRelationshipVerified'])
        self.assertIn(self.company, r['subjectLeads'][0]['quote'])

    def test_footer_and_recommendations_cannot_supply_institution_subjects(self):
        html = self.page('本院提供照护服务。', extra=f'<aside class="related">别的养老院由{self.company}运营。</aside>')
        html += f'<footer>主办单位：{self.company}，统一社会信用代码：{self.code}</footer>'
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(self.observe(html))
        self.assertEqual(r['subjectLeads'], [])

    def test_platform_phone_cannot_link_different_named_facilities(self):
        o = self.observe(self.page('平台客服电话：400-127-6788。'))
        self.institutions[0]['institutionName'] = '另一家养老院'
        self.institutions[0]['phone'] = '400-127-6788'
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(o)
        self.assertEqual(r['institutionLinks'], [])

    def test_other_province_same_name_is_rejected(self):
        self.institutions[0]['province'] = '四川省'
        self.institutions[0]['city'] = '成都市'
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(self.observe(self.page()))
        self.assertEqual(r['institutionLinks'], [])

    def test_ambiguous_same_name_remains_multiple_candidates(self):
        another = dict(self.institutions[0], institutionId='facility-2', address='广州市海珠区康宁路22号')
        o = self.observe(self.page(address='广东省广州市'))
        r = self.m.DirectoryCrosschecker(self.institutions + [another], self.registry).crosscheck(o)
        self.assertEqual(len(r['institutionLinks']), 2)
        self.assertTrue(all(x['ambiguous'] for x in r['institutionLinks']))

    def test_future_and_historical_operators_are_explicitly_qualified(self):
        checker = self.m.DirectoryCrosschecker(self.institutions, self.registry)
        for text, expected in [(f'本院计划由{self.company}运营。', 'planned_or_future'),
                               (f'本院曾由{self.company}运营。', 'historical_or_time_limited')]:
            r = checker.crosscheck(self.observe(self.page(text)))
            self.assertEqual(r['subjectLeads'][0]['timeQualification'], expected)
            self.assertFalse(r['subjectLeads'][0]['operatingRelationshipVerified'])

    def test_negated_operators_are_not_positive_operating_relations(self):
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(
            self.observe(self.page(f'本院并非由{self.company}运营。')))
        self.assertTrue(all(x['role'] != 'source_reported_operator' for x in r['subjectLeads']))

    def test_investor_is_not_operator(self):
        r = self.m.DirectoryCrosschecker(self.institutions, self.registry).crosscheck(
            self.observe(self.page(f'本院由{self.company}投资建设。')))
        self.assertEqual(r['subjectLeads'][0]['role'], 'investor')

    def test_labeled_code_requires_valid_checksum(self):
        checker = self.m.DirectoryCrosschecker(self.institutions, self.registry)
        r = checker.crosscheck(self.observe(self.page(f'统一社会信用代码：{self.code}。')))
        self.assertEqual(r['subjectLeads'][0]['creditCode'], self.code)
        invalid = self.code[:-1] + ('0' if self.code[-1] != '0' else '1')
        r = checker.crosscheck(self.observe(self.page(f'统一社会信用代码：{invalid}。')))
        self.assertEqual(r['subjectLeads'], [])

    def test_latin1_mojibake_repaired_without_losing_original_chinese(self):
        damaged = '上海绿地康养城'.encode('utf8').decode('latin1')
        self.assertEqual(self.m.repair_text(damaged), '上海绿地康养城')
        self.assertEqual(self.m.repair_text('广东省广州市'), '广东省广州市')

    def test_contradictory_field_claims_preserved(self):
        o = self.observe(self.page('机构床位50张。', extra='<dl><dt>床位</dt><dd>0张</dd></dl>'))
        self.assertIn('50', o['bodyText'])
        self.assertIn('0张', o['fieldClaims']['床位'])

    def test_missing_heading_is_explicit_parse_error(self):
        with self.assertRaises(self.m.ParseError):
            self.observe('<main>没有机构名称的列表页面</main>')


if __name__ == '__main__':
    unittest.main()
