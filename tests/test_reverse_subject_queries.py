"""Behavior tests for paid reverse lookup selection and budget controls."""

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ReverseQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "reverse_subject_queries", ROOT / "scripts/query-reverse-subjects.py")
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_search_keeps_all_exact_legal_identity_candidates(self):
        data = {"企业信息": [
            {"企业名称": "甲（养老）院", "统一社会信用代码": "first"},
            {"企业名称": "甲(养老)院", "统一社会信用代码": "second"},
            {"企业名称": "乙养老院", "统一社会信用代码": "third"},
        ]}
        self.assertEqual(self.module.exact_search_codes("甲(养老)院", data),
                         ["first", "second"])

    def test_similar_names_never_choose_arbitrary_entity(self):
        data = {"企业信息": [{"企业名称": "甲养老服务公司", "统一社会信用代码": "one"}]}
        self.assertEqual(self.module.exact_search_codes("甲养老院", data), [])

    def test_registration_budget_reserves_exact_price(self):
        self.assertTrue(self.module.can_afford("basic.registration", 3, 3))
        self.assertFalse(self.module.can_afford("basic.registration", 2, 100))
        self.assertFalse(self.module.can_afford("basic.registration", 100, 2))
        self.assertTrue(self.module.can_afford("basic.search", 1, 1))

    def test_search_no_data_does_not_create_registration_requests(self):
        self.assertEqual(self.module.exact_search_codes("甲养老院", {}), [])
        self.assertEqual(self.module.exact_search_codes("甲养老院", None), [])

    def test_billing_mismatch_is_rejected(self):
        response = {"points_charged": 3, "billing": {"points": 1}}
        with self.assertRaisesRegex(ValueError, "billing"):
            self.module.charged_points(response)

    def test_not_found_counts_as_paid_query(self):
        response = {"not_found": True, "points_charged": 3,
                    "billing": {"points": 3, "charged": True}}
        self.assertEqual(self.module.charged_points(response), 3)

    def test_uncertain_transport_response_is_not_a_completed_zero_point_query(self):
        response = {"ok": False, "code": "network_error",
                    "error": "query delivery uncertain"}
        self.assertTrue(self.module.requires_reconciliation(response))
        self.assertFalse(self.module.requires_reconciliation(
            {"ok": False, "code": "insufficient_points"}))
        self.assertTrue(self.module.requires_reconciliation(
            {"ok": False, "code": "http_500"}))
        self.assertTrue(self.module.requires_reconciliation(
            {"ok": True, "data": {}}))

    def test_unknown_error_without_explicit_billing_requires_reconciliation(self):
        self.assertTrue(self.module.requires_reconciliation(
            {"ok": False, "code": "unknown_provider_failure"}))
        self.assertFalse(self.module.requires_reconciliation(
            {"ok": True, "points_charged": 3,
             "billing": {"points": 3, "charged": True}}))

    def test_cached_exact_search_recovers_missing_registration_after_restart(self):
        response = {"ok": True, "dimension": "basic.search", "keyword": "甲养老院",
                    "data": {"企业信息": [{"企业名称": "甲养老院",
                                          "统一社会信用代码": "first"}]}}
        task = {"keyword": "甲养老院", "institutionIds": ["one"]}
        self.assertEqual(self.module.search_followups(task, response, set(), lambda code: True),
                         [{**task, "dimension": "basic.registration", "keyword": "first"}])

    def test_saved_registration_is_not_queried_again_from_search_cache(self):
        response = {"ok": True, "data": {"企业信息": [
            {"企业名称": "甲养老院", "统一社会信用代码": "first"}]}}
        self.assertEqual(self.module.search_followups(
            {"keyword": "甲养老院"}, response, {"first"}, lambda code: True), [])


if __name__ == "__main__":
    unittest.main()
