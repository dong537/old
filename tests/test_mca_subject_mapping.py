"""Behavior checks for institution-to-registration evidence, not operator claims."""

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_module():
    spec = importlib.util.spec_from_file_location("mca_subject_mapping", ROOT / "scripts/build-mca-subject-mapping.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def code(prefix):
    alphabet = "0123456789ABCDEFGHJKLMNPQRTUWXY"
    weights = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
    return prefix + alphabet[(31 - sum(alphabet.index(c) * w for c, w in zip(prefix, weights)) % 31) % 31]


A = code("91440101MA0000001")
B = code("91440101MA0000002")
N = code("52440101MA0000003")


def institution(**changes):
    return {"id": "mca-one", "name": "甲养老院有限公司", "province": "广东省", "city": "广州市",
            "district": "越秀区", "address": "广州市越秀区幸福路1号", "body": {},
            "evidence": {"path": "catalog/details/one.json", "snapshotId": "catalog-one"}, **changes}


def subject(**changes):
    return {"name": "甲养老院有限公司", "creditCode": A, "province": "广东省", "city": "广州",
            "address": "广州市越秀区幸福路1号", "subjectType": "有限责任公司", "registrationStatus": "存续",
            "evidence": {"path": "qcc/chunk.json", "snapshotId": "qcc-one", "rowNumber": 2}, **changes}


def reference(**changes):
    return {"name": "甲养老院有限公司", "creditCode": A, "province": "广东省", "city": "广州市",
            "address": "广州市越秀区幸福路1号",
            "evidence": {"path": "reference/chunk.json", "snapshotId": "ref-one", "rowNumber": 3}, **changes}


class MappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module()

    def resolve(self, item=None, subjects=None, references=None):
        return self.module.resolve_records([item or institution()], subjects or [], references or [])[0]

    def test_same_name_city_and_address_selects_identity_without_claiming_operator(self):
        result = self.resolve(subjects=[subject()])
        self.assertEqual(result["state"], "field_matched")
        self.assertEqual(result["selectedCreditCode"], A)
        self.assertFalse(result["operatingRelationshipVerified"])
        self.assertEqual(result["candidates"][0]["subjectName"], "甲养老院有限公司")

    def test_name_alone_is_candidate_and_cross_city_name_is_excluded(self):
        result = self.resolve(subjects=[subject(address="广州市其他路9号")])
        self.assertEqual(result["state"], "candidate")
        self.assertIsNone(result["selectedCreditCode"])
        self.assertEqual(self.resolve(subjects=[subject(city="深圳", address=None)])["state"], "unresolved")

    def test_name_address_reference_resolves_code_even_without_registration_details(self):
        result = self.resolve(references=[reference()])
        self.assertEqual(result["state"], "code_identified")
        self.assertEqual(result["selectedCreditCode"], A)
        self.assertIsNone(result["candidates"][0]["subjectName"])

    def test_reference_name_only_cannot_confirm_a_differently_named_company(self):
        result = self.resolve(subjects=[subject(name="甲运营管理有限公司")], references=[reference(address="其他路")])
        self.assertEqual(result["state"], "candidate")
        self.assertIsNone(result["selectedCreditCode"])

    def test_conflicting_reference_codes_remain_ambiguous(self):
        result = self.resolve(references=[reference(), reference(creditCode=B)])
        self.assertEqual(result["state"], "ambiguous")
        self.assertIsNone(result["selectedCreditCode"])
        self.assertEqual(len(result["candidates"]), 2)

    def test_multiple_sites_keep_their_ids_and_share_one_subject(self):
        rows = self.module.resolve_records([institution(), institution(id="mca-two")], [subject()], [])
        self.assertEqual([r["institutionId"] for r in rows], ["mca-one", "mca-two"])
        self.assertEqual({r["selectedCreditCode"] for r in rows}, {A})

    def test_parent_company_is_not_substituted_for_branch(self):
        self.assertEqual(self.resolve(institution(name="甲养老院有限公司越秀分公司"), [subject()])["state"], "unresolved")

    def test_nonprofit_registration_is_preserved(self):
        result = self.resolve(subjects=[subject(creditCode=N, subjectType="民办非企业单位")])
        self.assertEqual(result["candidates"][0]["subjectType"], "民办非企业单位")
        self.assertEqual(result["selectedCreditCode"], N)

    def test_labeled_credit_code_is_evidence_but_unlabeled_number_is_not(self):
        result = self.resolve(institution(body={"intro": "统一社会信用代码：" + A}), [subject(name="运营公司")])
        self.assertEqual(result["state"], "candidate")
        self.assertIn("body_credit_code", result["candidates"][0]["matchTypes"])
        self.assertEqual(self.resolve(institution(body={"intro": "编号" + A}))["state"], "unresolved")

    def test_invalid_labeled_code_is_not_included(self):
        result = self.resolve(institution(body={"intro": "统一社会信用代码：" + A[:-1] + ("0" if A[-1] != "0" else "1")}))
        self.assertEqual(result["state"], "unresolved")

    def test_conflicting_names_for_one_code_are_visible_and_not_selected(self):
        result = self.resolve(subjects=[subject(), subject(name="另一家公司")])
        self.assertEqual(result["state"], "ambiguous")
        self.assertIn("registry_name_conflict", result["candidates"][0]["conflicts"])

    def test_controlled_active_status_variants_share_conflict_key_but_keep_raw_values(self):
        variants = ["存续", "存续（在营、开业、在册）", "在业", "在营（开业）企业", "开业（存续）"]
        result = self.resolve(subjects=[subject(registrationStatus=status) for status in variants])
        candidate = result["candidates"][0]
        self.assertNotIn("registry_status_versions", candidate["conflicts"])
        self.assertEqual(candidate["registrationStatuses"], sorted(variants))
        self.assertEqual(candidate["normalizedRegistrationStatuses"], ["active"])

    def test_active_and_cancelled_statuses_still_conflict(self):
        result = self.resolve(subjects=[subject(registrationStatus="存续"), subject(registrationStatus="注销")])
        candidate = result["candidates"][0]
        self.assertIn("registry_status_versions", candidate["conflicts"])
        self.assertEqual(candidate["registrationStatuses"], ["存续", "注销"])
        self.assertEqual(candidate["normalizedRegistrationStatuses"], ["active", "注销"])

    def test_different_unknown_statuses_still_conflict_and_raw_values_remain(self):
        result = self.resolve(subjects=[subject(registrationStatus="待核甲"), subject(registrationStatus="待核乙")])
        candidate = result["candidates"][0]
        self.assertIn("registry_status_versions", candidate["conflicts"])
        self.assertEqual(candidate["registrationStatuses"], ["待核甲", "待核乙"])
        self.assertEqual(candidate["normalizedRegistrationStatuses"], ["待核甲", "待核乙"])

    def test_duplicate_id_and_invalid_registry_code_fail(self):
        with self.assertRaisesRegex(ValueError, "duplicate institution"):
            self.module.resolve_records([institution(), institution()], [], [])
        with self.assertRaisesRegex(ValueError, "credit code"):
            self.resolve(subjects=[subject(creditCode="bad")])

    def test_query_queue_deduplicates_and_excludes_already_cached_code(self):
        rows = self.module.resolve_records([institution(), institution(id="mca-two")], [], [reference()])
        queue = self.module.build_query_queue(rows, set())
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["keyword"], A)
        self.assertEqual(queue[0]["institutionIds"], ["mca-one", "mca-two"])
        self.assertEqual(self.module.build_query_queue(rows, {A}), [])

    def test_unresolved_name_queue_is_scoped_by_city(self):
        rows = self.module.resolve_records([institution(), institution(id="mca-two", city="深圳市")], [], [])
        queue = self.module.build_query_queue(rows, set())
        self.assertEqual(len(queue), 2)
        self.assertEqual({q["dimension"] for q in queue}, {"basic.search"})

    def test_normalization_does_not_remove_site_or_branch_words(self):
        self.assertEqual(self.module.normalize_name(" 甲（养老） 院 "), "甲(养老)院")
        self.assertNotEqual(self.module.normalize_name("甲养老院"), self.module.normalize_name("甲养老院分院"))

    def test_output_is_restricted_to_private_output_child(self):
        self.assertEqual(self.module.private_output(ROOT, ROOT / "output/example"), (ROOT / "output/example").resolve())
        for path in (ROOT / "public/data/links", ROOT / "output", ROOT / "output/../../elsewhere"):
            with self.assertRaisesRegex(ValueError, "private"):
                self.module.private_output(ROOT, path)

    def test_explicit_branch_operator_is_retained_instead_of_parent(self):
        body = {"intro": "中心由甲养老院有限公司越秀分公司负责整体运营，服务周边居民。"}
        result = self.resolve(institution(name="社区养老中心", body=body),
                              [subject(), subject(name="甲养老院有限公司越秀分公司", creditCode=B)])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["creditCode"], B)
        self.assertEqual(result["candidates"][0]["matchTypes"], ["self_reported_operator"])
        self.assertFalse(result["operatingRelationshipVerified"])

    def test_source_operator_variants_and_alias_do_not_disappear(self):
        for text in ("中心由政府建设，国有企业甲养老院有限公司承接运营的养老服务综合体。",
                     "2024年4月底前采取临时委托方式，由甲养老院有限公司作为运营主体承担具体管理运营事务。",
                     "中心由政府主导规划，委托甲养老院有限公司（简称‘甲公司’）运营管理。"):
            with self.subTest(text=text):
                result = self.resolve(institution(name="社区养老中心", body={"intro": text}), [subject()])
                self.assertEqual(result["candidates"][0]["matchTypes"], ["self_reported_operator"])
                self.assertIsNone(result["selectedCreditCode"])
                self.assertFalse(result["operatingRelationshipVerified"])

    def test_explicit_cross_province_operator_remains_visible(self):
        result = self.resolve(institution(name="社区养老中心", province="山西省", city="大同市",
                              body={"intro": "中心由甲养老院有限公司负责整体运营。"}), [subject()])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertIn("cross_province_operator", result["candidates"][0]["conflicts"])
        self.assertIsNone(result["selectedCreditCode"])

    def test_official_authority_mention_is_not_an_operator_relation(self):
        result = self.resolve(institution(name="社区养老中心", body={"intro": "中心获甲养老院有限公司参观指导，之后由社区运营。"}), [subject()])
        self.assertEqual(result["state"], "unresolved")

    def test_unknown_operator_full_name_is_retained_for_search(self):
        result = self.resolve(institution(name="社区养老中心", body={"intro": "中心由乙养老服务有限公司东城分公司负责整体运营。"}))
        self.assertEqual(result["operatorNameClues"][0]["name"], "乙养老服务有限公司东城分公司")
        queue = self.module.build_query_queue([result], set())
        self.assertEqual(queue[0]["keyword"], "乙养老服务有限公司东城分公司")

    def test_negative_operation_is_not_a_positive_operator_clue(self):
        result = self.resolve(institution(name="社区养老中心", body={"intro": "中心不再由甲养老院有限公司运营。"}), [subject()])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["operatorNameClues"], [])

    def test_institution_identity_and_separate_operator_are_distinct_roles(self):
        result = self.resolve(institution(body={"intro": "本院由乙运营有限公司负责整体运营。"}),
                              [subject(), subject(name="乙运营有限公司", creditCode=B)])
        self.assertEqual(result["state"], "field_matched")
        self.assertEqual(result["selectedCreditCode"], A)
        self.assertEqual(result["reportedOperatorCodes"], [B])
        self.assertEqual(result["candidates"][1]["roles"], ["source_reported_operator"])

    def test_identified_institution_still_queues_unknown_operator(self):
        result = self.resolve(institution(body={"intro": "本院由乙运营有限公司负责整体运营。"}), [subject()])
        queue = self.module.build_query_queue([result], set())
        self.assertEqual(queue[0]["keyword"], "乙运营有限公司")

    def test_five_real_source_sentences_keep_exact_company_names(self):
        fixtures = [
            ("西长安街街道养老服务中心为街道新建标准化养老项目，总建筑面积1787平方米，由北京恒煦康养服务有限公司兆金分公司负责整体运营，服务涵盖街道全域11个社区", "北京恒煦康养服务有限公司兆金分公司"),
            ("上海普陀区清峪养老院由上海国康养老服务有限公司运营管理，是一所集住养、护理、康复功能于一体的综合性养老服务机构", "上海国康养老服务有限公司"),
            ("上海长宁万宏悦馨养老院是由长宁区政府投资建设，长宁区属国有企业上海万宏养老服务集团有限公司承接运营的普惠型、示范型养老服务综合体", "上海万宏养老服务集团有限公司"),
            ("2023年11月底通过消防验收，2024年4月底前采取临时委托运营的方式，由灵丘县瑞福养老服务有限公司作为运营主体承担具体管理运营事务", "灵丘县瑞福养老服务有限公司"),
            ("北京市昌平区北七家镇养老服务中心由北七家镇政府主导规划，委托北京京能颐寿轩康养有限公司（简称“颐寿轩”）运营管理", "北京京能颐寿轩康养有限公司"),
        ]
        for text, name in fixtures:
            with self.subTest(name=name):
                result = self.resolve(institution(name="场所", body={"intro": text}), [subject(name=name)])
                self.assertEqual(result["operatorNameClues"][0]["name"], name)
                self.assertIn("self_reported_operator", result["candidates"][0]["matchTypes"])
        historical = self.resolve(institution(name="场所", body={"intro": fixtures[3][0]}), [subject(name=fixtures[3][1])])
        self.assertEqual(historical["operatorNameClues"][0]["evidence"]["timeQualification"], "historical_or_time_limited")

    def test_matching_registry_row_with_missing_code_is_retained_but_not_selected(self):
        row = self.resolve()
        issue = {"name": "甲养老院有限公司", "province": "广东省", "city": "广州", "codeState": "missing", "evidence": {"rowNumber": 2}}
        self.module.attach_unencoded_candidates([row], [issue])
        self.assertEqual(row["state"], "candidate")
        self.assertIsNone(row["selectedCreditCode"])
        self.assertEqual(row["unencodedRegistryCandidates"], [issue])

    def test_csv_escapes_formula_without_modifying_json_source_values(self):
        encoded = self.module.csv_bytes(["name"], [["=value"], ["甲养老院"]]).decode("utf-8-sig")
        self.assertIn("'=value", encoded)
        self.assertIn("甲养老院", encoded)

    def test_delegating_authority_is_not_part_of_company_name(self):
        fixtures = [
            ("中心由景谷县民政局委托普洱茶城养老养生服务有限责任公司负责整体运营。", "普洱茶城养老养生服务有限责任公司"),
            ("中心由彩虹街道办事处委托广州谷丰看护家养老产业服务有限公司运营管理。", "广州谷丰看护家养老产业服务有限公司"),
            ("中心由上层股东持股的全资子公司国投宝原(苏州)健康产业有限公司负责整体运营。", "国投宝原(苏州)健康产业有限公司"),
            ("中心由上海信养养老服务有限公司投资运营。", "上海信养养老服务有限公司"),
            ("中心由上海仁泽养老服务有限公司于2019年9月起运营。", "上海仁泽养老服务有限公司"),
            ("中心由河北众诚七星生物科技有限公司负责日常运营。", "河北众诚七星生物科技有限公司"),
        ]
        for text, name in fixtures:
            with self.subTest(text=text):
                result = self.resolve(institution(name="中心", body={"intro": text}), [subject(name=name)])
                self.assertEqual(result["operatorNameClues"][0]["name"], name)
                self.assertEqual(result["reportedOperatorCodes"], [A])

    def test_future_and_delegation_to_are_preserved(self):
        result = self.resolve(institution(name="中心", body={"intro": "荷花养老驿站将由甲养老院有限公司运营。"}), [subject()])
        self.assertEqual(result["operatorNameClues"][0]["evidence"]["timeQualification"], "planned_or_future")
        result = self.resolve(institution(name="中心", body={"intro": "中心委托给甲养老院有限公司进行运营管理。"}), [subject()])
        self.assertEqual(result["operatorNameClues"][0]["name"], "甲养老院有限公司")

    def test_placeholder_address_never_confirms_identity(self):
        result = self.resolve(institution(address="原平台未提供地址"), [subject(address="原平台未提供地址")])
        self.assertEqual(result["state"], "candidate")

    def test_missing_city_only_uses_exact_address_with_same_province(self):
        result = self.resolve(institution(city=""), [subject()])
        self.assertEqual(result["state"], "field_matched")
        result = self.resolve(institution(city="", address=None), [subject()])
        self.assertEqual(result["state"], "unresolved")



if __name__ == "__main__":
    unittest.main()
