"""Behavior checks for private, offline registration enrichment."""

from copy import deepcopy
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/enrich-institution-subject-reverse.py"


def load_module(test):
    test.assertTrue(SCRIPT.is_file(), "independent enrichment entry point is missing")
    spec = importlib.util.spec_from_file_location("subject_reverse", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def code(prefix):
    alphabet = "0123456789ABCDEFGHJKLMNPQRTUWXY"
    weights = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
    return prefix + alphabet[(31 - sum(alphabet.index(c) * w for c, w in zip(prefix, weights)) % 31) % 31]


A = code("91440101MA0000001")
B = code("52440101MA0000002")
PUBLIC = code("12440101MA0000003")
EVIDENCE = {"kind": "registryApiResponse", "path": "raw/one.json", "sha256": "a" * 64}


def institution(**changes):
    return {"id": "site-1", "name": "甲养老服务有限公司", "province": "广东省", "city": "广州市",
            "district": "越秀区", "address": "广州市越秀区幸福路1号", "body": {},
            "evidence": {"kind": "sourceCsv", "path": "original.csv", "sha256": "b" * 64,
                         "rowNumber": 2, "sourceStatus": "ok"}, **changes}


def response(**changes):
    return {"ok": True, "dimension": "basic.registration", "keyword": A, "points_charged": 3,
            "no_data": False, "not_found": False,
            "data": {"企业名称": "甲养老服务有限公司", "统一社会信用代码": A,
                     "企业类型": "有限责任公司", "登记状态": "存续", "注册地址": "广州市越秀区幸福路1号",
                     "所属地区": "广东省广州市越秀区",
                     "地区信息": {"省份": "广东省", "城市": "广州市", "区域": "越秀区", "地区代码": "440104"}},
            **changes}


class ReverseEnrichmentTests(unittest.TestCase):
    def test_registration_uses_structured_region_and_keeps_response_provenance(self):
        module = load_module(self)
        payload = response()
        payload["data"]["所属地区"] = "广东省深圳市"
        registrations, search, attempt = module.adapt_response(payload, EVIDENCE)
        self.assertEqual(search, [])
        self.assertEqual(registrations[0]["city"], "广州市")
        self.assertEqual(registrations[0]["creditCode"], A)
        self.assertEqual(registrations[0]["evidence"]["sha256"], "a" * 64)
        self.assertEqual(attempt["status"], "found")

    def test_region_code_supplies_province_without_inventing_unknown_city(self):
        module = load_module(self)
        data = response()["data"]
        data["所属地区"] = ""
        data["地区信息"] = {"地区代码": "440104"}
        rows, _, _ = module.adapt_response(response(data=data), EVIDENCE)
        self.assertEqual((rows[0]["province"], rows[0]["city"]), ("广东省", ""))

    def test_public_institution_uses_its_schema_and_preserves_all_registration_fields(self):
        module = load_module(self)
        data = {"名称": "甲区养老服务中心", "统一社会信用代码": PUBLIC, "机构类型": "事业单位",
                "地址": "广州市越秀区幸福路1号", "注册地址": "不适用的企业字段",
                "举办单位": "甲区民政局", "开办资金": "100万元", "经费来源": "财政补助",
                "登记号": "事业登字001号", "登记机关": "甲区事业单位登记管理局",
                "有效期": "2026-01-01至2031-01-01", "宗旨和业务范围": "提供养老服务",
                "登记状态": "正常", "地区信息": {"省份": "广东省", "城市": "广州市", "地区代码": "440104"}}
        original = deepcopy(data)
        try:
            rows, searches, _ = module.adapt_response(response(keyword=PUBLIC, data=data), EVIDENCE)
        except ValueError as error:
            self.fail("public institution schema was rejected: " + str(error))
        self.assertEqual(searches, [])
        self.assertEqual((rows[0]["name"], rows[0]["subjectType"], rows[0]["address"]),
                         ("甲区养老服务中心", "事业单位", "广州市越秀区幸福路1号"))
        self.assertEqual(rows[0].get("registrationFields"), original)
        data["地区信息"]["城市"] = "深圳市"
        self.assertEqual(rows[0]["registrationFields"]["地区信息"]["城市"], "广州市")

    def test_social_organization_uses_residence_and_preserves_certificate_fields(self):
        module = load_module(self)
        data = {"企业名称": "甲老年养护院", "名称": "甲老年养护院", "统一社会信用代码": B,
                "社会组织类型": "民办非企业单位", "住所": "广州市越秀区幸福路1号",
                "注册地址": "不适用的企业字段", "注册资金": "50万元", "业务主管单位": "甲区民政局",
                "登记管理机关": "甲区民政局", "证书有效期": "2026-01-01至2030-01-01",
                "证书状态": "有效", "曾用名": "甲区老年公寓", "业务范围": "养老服务",
                "登记状态": "正常", "所属地区": "广东省广州市越秀区"}
        rows, _, _ = module.adapt_response(response(keyword=B, data=data), EVIDENCE)
        self.assertEqual((rows[0]["subjectType"], rows[0]["address"]),
                         ("民办非企业单位", "广州市越秀区幸福路1号"))
        self.assertEqual(rows[0].get("registrationFields"), data)

    def test_business_registration_never_uses_nonbusiness_address_as_fallback(self):
        module = load_module(self)
        for prefix in ("91440101MA0000004", "92440101MA0000004"):
            credit_code = code(prefix)
            data = {"企业名称": "甲养老服务主体", "统一社会信用代码": credit_code,
                    "企业类型": "个体工商户" if credit_code.startswith("92") else "有限责任公司",
                    "地址": "事业单位地址", "住所": "社会组织住所", "所属地区": "广东省广州市越秀区"}
            rows, _, _ = module.adapt_response(response(keyword=credit_code, data=data), EVIDENCE)
            self.assertIsNone(rows[0]["address"])
            self.assertEqual(rows[0].get("registrationFields"), data)

    def test_not_found_is_attempted_and_is_never_a_registration(self):
        module = load_module(self)
        rows, search, attempt = module.adapt_response(response(not_found=True, data={"无匹配项": "无"}), EVIDENCE)
        self.assertEqual((rows, search), ([], []))
        self.assertEqual(attempt["status"], "not_found")
        item = institution(body={"intro": "统一社会信用代码：" + A})
        baseline = module.mapping.resolve_records([item], [], [])
        result = module.enrich_records([item], [], baseline, [], [attempt])
        self.assertEqual(result["queue"], [])
        self.assertEqual(result["records"][0]["candidates"][0]["creditCode"], A)
        self.assertFalse(result["records"][0]["candidates"][0]["registrationAvailable"])

    def test_search_candidate_does_not_become_registration_or_operator_confirmation(self):
        module = load_module(self)
        payload = response(dimension="basic.search", keyword="甲养老服务有限公司", points_charged=1,
                           data={"企业信息": [{"企业名称": "甲养老服务有限公司", "统一社会信用代码": A, "状态": "存续"}]})
        rows, searches, attempt = module.adapt_response(payload, EVIDENCE)
        self.assertEqual(rows, [])
        item = institution()
        baseline = module.mapping.resolve_records([item], [], [])
        result = module.enrich_records([item], [], baseline, searches, [attempt])
        self.assertEqual(result["records"][0]["candidates"], [])
        self.assertFalse(result["records"][0]["operatingRelationshipVerified"])
        self.assertEqual([(q["dimension"], q["keyword"]) for q in result["queue"]], [("basic.registration", A)])

    def test_similar_search_name_is_review_only_and_not_selected_for_registration(self):
        module = load_module(self)
        payload = response(dimension="basic.search", keyword="甲养老服务有限公司",
                           data={"企业信息": {"企业名称": "甲养老服务有限公司分公司", "统一社会信用代码": A}})
        _, searches, attempt = module.adapt_response(payload, EVIDENCE)
        item = institution()
        result = module.enrich_records([item], [], module.mapping.resolve_records([item], [], []), searches, [attempt])
        self.assertEqual(result["queue"], [])
        self.assertEqual(result["searchCandidates"][0]["identityReview"], "name_differs")

    def test_exact_search_name_with_other_city_code_is_review_only(self):
        module = load_module(self)
        outside = code("91440301MA0000001")
        payload = response(dimension="basic.search", keyword="甲养老服务有限公司",
                           data={"企业信息": {"企业名称": "甲养老服务有限公司", "统一社会信用代码": outside}})
        _, searches, attempt = module.adapt_response(payload, EVIDENCE)
        item = institution(areaCode="440104")
        result = module.enrich_records([item], [], module.mapping.resolve_records([item], [], []), searches, [attempt])
        self.assertEqual(result["queue"], [])
        self.assertEqual(result["searchCandidates"][0]["identityReview"], "region_differs")
        self.assertEqual(result["records"][0]["entitySearchCandidates"][0]["creditCode"], outside)

    def test_historical_alias_query_still_retains_an_exact_institution_candidate(self):
        module = load_module(self)
        payload = response(dimension="basic.search", keyword="甲养老",
                           data={"企业信息": {"企业名称": "甲养老服务有限公司", "统一社会信用代码": A}})
        _, searches, attempt = module.adapt_response(payload, EVIDENCE)
        item = institution(areaCode="440104")
        result = module.enrich_records([item], [], module.mapping.resolve_records([item], [], []), searches, [attempt])
        self.assertEqual(len(result["records"][0]["entitySearchCandidates"]), 1)
        self.assertEqual(result["searchCandidates"][0]["identityReview"], "exact_candidate_name_query_differs")
        self.assertIn(("basic.registration", A), [(q["dimension"], q["keyword"]) for q in result["queue"]])
        self.assertEqual(result["records"][0]["candidates"], [])

    def test_new_registration_can_match_identity_but_never_verifies_operation(self):
        module = load_module(self)
        rows, _, attempt = module.adapt_response(response(), EVIDENCE)
        item = institution()
        baseline = module.mapping.resolve_records([item], [], [])
        original = deepcopy(baseline)
        result = module.enrich_records([item], rows, baseline, [], [attempt])
        self.assertEqual(result["records"][0]["selectedCreditCode"], A)
        self.assertEqual(result["records"][0]["candidates"][0]["roles"], ["registration_identity"])
        self.assertFalse(result["records"][0]["operatingRelationshipVerified"])
        self.assertEqual(baseline, original)
        self.assertEqual(result["newRelations"][0]["changeType"], "new_candidate")

    def test_baseline_candidate_is_retained_when_new_inputs_do_not_find_it(self):
        module = load_module(self)
        item = institution(body={"intro": "统一社会信用代码：" + B})
        baseline = module.mapping.resolve_records([item], [], [])
        altered = institution(body={})
        result = module.enrich_records([altered], [], baseline, [], [])
        self.assertEqual(result["records"][0]["candidates"][0]["creditCode"], B)
        self.assertIsNone(result["records"][0]["selectedCreditCode"])

    def test_retained_conflicting_candidate_cannot_leave_a_selected_identity(self):
        module = load_module(self)
        item = institution()
        rows, _, _ = module.adapt_response(response(), EVIDENCE)
        other = {**rows[0], "creditCode": B}
        baseline = module.mapping.resolve_records([item], [*rows, other], [])
        self.assertEqual(baseline[0]["state"], "ambiguous")
        result = module.enrich_records([item], rows, baseline, [], [])
        self.assertEqual(result["records"][0]["state"], "ambiguous")
        self.assertIsNone(result["records"][0]["selectedCreditCode"])

    def test_code_name_conflict_stays_ambiguous_with_both_sources(self):
        module = load_module(self)
        rows, _, _ = module.adapt_response(response(), EVIDENCE)
        second = {**rows[0], "name": "另一主体有限公司", "evidence": {**EVIDENCE, "sha256": "c" * 64}}
        item = institution()
        result = module.enrich_records([item], [*rows, second], module.mapping.resolve_records([item], [], []), [], [])
        candidate = result["records"][0]["candidates"][0]
        self.assertEqual(result["records"][0]["state"], "ambiguous")
        self.assertEqual(len(candidate["registrationEvidence"]), 2)
        self.assertIn("registry_name_conflict", candidate["conflicts"])

    def test_ledger_sha_mismatch_fails_and_bom_responses_are_supported(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "raw.json"
            raw.write_text(json.dumps(response(), ensure_ascii=False), encoding="utf-8-sig")
            digest = hashlib.sha256(raw.read_bytes()).hexdigest()
            ledger = root / "ledger.jsonl"
            ledger.write_text(json.dumps({"dimension": "basic.registration", "keyword": A,
                "raw_path": "raw.json", "sha256": digest, "startedAt": "2026-11-30T01:00:00Z",
                "finishedAt": "2026-11-30T01:00:01Z"}) + "\n", encoding="utf-8")
            rows, _, attempts, sources = module.load_response_sources([(root, ledger)], [])
            self.assertEqual(rows[0]["creditCode"], A)
            self.assertEqual(rows[0]["evidence"].get("fetchedAt"), "2026-11-30T01:00:01Z")
            self.assertEqual(rows[0]["evidence"].get("queryLedgerRowNumber"), 1)
            self.assertEqual(len(attempts), 1)
            self.assertEqual(len(sources), 2)
            ledger.write_text(json.dumps({"dimension": "basic.registration", "keyword": A,
                "raw_path": "raw.json", "sha256": "0" * 64}) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA"):
                module.load_response_sources([(root, ledger)], [])

    def test_new_collector_response_sha_is_verified(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "raw.json").write_text(json.dumps(response()), encoding="utf-8")
            ledger = root / "ledger.jsonl"
            ledger.write_text(json.dumps({"dimension": "basic.registration", "keyword": A,
                "rawPath": "raw.json", "responseSha256": "0" * 64}) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA"):
                module.load_response_sources([(root, ledger)], [])

    def test_ledger_response_must_match_requested_dimension_and_keyword(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "raw.json").write_text(json.dumps(response()), encoding="utf-8")
            ledger = root / "ledger.jsonl"
            ledger.write_text(json.dumps({"dimension": "basic.registration", "keyword": B,
                "rawPath": "raw.json"}) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "query identity"):
                module.load_response_sources([(root, ledger)], [])

    def test_duplicate_raw_reference_must_validate_query_identity_before_deduplication(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "raw.json"
            raw.write_text(json.dumps(response()), encoding="utf-8")
            ledger = root / "ledger.jsonl"
            ledger.write_text("\n".join(json.dumps(row) for row in (
                {"dimension": "basic.registration", "keyword": A, "rawPath": "raw.json"},
                {"dimension": "basic.registration", "keyword": B, "rawPath": "raw.json"},
            )) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "query identity"):
                module.load_response_sources([(root, ledger)], [])

    def test_same_raw_duplicate_query_is_deduplicated_but_distinct_api_dirs_are_kept(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first"
            second = root / "second"
            first.mkdir()
            second.mkdir()
            first_raw = first / "same-name.json"
            second_raw = second / "same-name.json"
            first_raw.write_text(json.dumps(response()), encoding="utf-8")
            second_payload = response(keyword=B)
            second_payload["data"]["统一社会信用代码"] = B
            second_raw.write_text(json.dumps(second_payload), encoding="utf-8")
            first_ledger = first / "ledger.jsonl"
            first_ledger.write_text("\n".join(json.dumps(row) for row in (
                {"dimension": "basic.registration", "keyword": A, "rawPath": "same-name.json"},
                {"dimension": "basic.registration", "keyword": A, "rawPath": "same-name.json"},
            )) + "\n", encoding="utf-8")
            second_ledger = second / "ledger.jsonl"
            second_ledger.write_text(json.dumps({"dimension": "basic.registration", "keyword": B,
                                                  "rawPath": "same-name.json"}) + "\n", encoding="utf-8")
            rows, _, attempts, sources = module.load_response_sources(
                [(first, first_ledger), (second, second_ledger)], [])
            self.assertEqual({row["creditCode"] for row in rows}, {A, B})
            self.assertEqual(len(attempts), 2)
            raw_sources = [source for source in sources if source.get("path", "").endswith("same-name.json")]
            self.assertEqual(len(raw_sources), 2)

    def test_attempts_without_response_are_not_automatically_retried(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger = root / "ledger.jsonl"
            ledger.write_text(json.dumps({"dimension": "basic.search", "keyword": "甲养老服务有限公司",
                                          "phase": "started"}) + "\n", encoding="utf-8")
            rows, _, attempts, _ = module.load_response_sources([(root, ledger)], [])
            self.assertEqual(rows, [])
            item = institution()
            result = module.enrich_records([item], [], module.mapping.resolve_records([item], [], []), [], attempts)
            self.assertEqual(result["queue"], [])
            self.assertEqual(attempts[0]["status"], "response_unavailable")

    def test_network_failure_recovers_identity_from_hash_verified_intent_without_changing_raw(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "raw").mkdir()
            (root / "intents").mkdir()
            identifier = hashlib.sha256(("basic.registration\0" + A).encode()).hexdigest()
            raw = root / "raw" / (identifier + ".json")
            original = json.dumps({"ok": False, "code": "network_error", "error": "timed out"}).encode()
            raw.write_bytes(original)
            (root / "intents" / (identifier + ".json")).write_text(json.dumps({
                "dimension": "basic.registration", "keyword": A, "startedAt": "2026-11-30T01:00:00Z"}), encoding="utf-8")
            try:
                rows, hits, attempts, sources = module.load_response_sources([], [raw])
            except ValueError as error:
                self.fail("known failed request could not be reconciled: " + str(error))
            self.assertEqual((rows, hits), ([], []))
            self.assertEqual((attempts[0]["dimension"], attempts[0]["keyword"], attempts[0]["status"]),
                             ("basic.registration", A, "error"))
            self.assertEqual(attempts[0]["evidence"].get("identityRecovery"), "requestIntent")
            self.assertEqual(raw.read_bytes(), original)

    def test_failed_response_uses_ledger_identity_and_keeps_fetch_time(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "error.json"
            raw.write_text(json.dumps({"ok": False, "code": "bad_response"}), encoding="utf-8")
            ledger = root / "ledger.jsonl"
            ledger.write_text(json.dumps({"dimension": "basic.search", "keyword": "甲养老服务有限公司",
                "rawPath": "error.json", "responseSha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
                "finishedAt": "2026-11-30T01:00:01Z"}) + "\n", encoding="utf-8")
            try:
                rows, hits, attempts, _ = module.load_response_sources([(root, ledger)], [])
            except ValueError as error:
                self.fail("ledger identity was not used for failed response: " + str(error))
            self.assertEqual((rows, hits), ([], []))
            self.assertEqual(attempts[0]["evidence"].get("identityRecovery"), "queryLedger")
            self.assertEqual(attempts[0]["evidence"]["fetchedAt"], "2026-11-30T01:00:01Z")

    def test_unidentified_failed_response_is_visible_as_unresolved(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / "orphan.json"
            raw.write_text(json.dumps({"ok": False, "code": "http_502"}), encoding="utf-8")
            try:
                rows, hits, attempts, sources = module.load_response_sources([], [raw])
            except ValueError as error:
                self.fail("unidentified failure was not isolated: " + str(error))
            self.assertEqual((rows, hits, attempts), ([], [], []))
            failures = [source for source in sources if source.get("status") == "unresolved"]
            self.assertEqual(len(failures), 1)
            item = institution()
            result = module.enrich_records([item], [], module.mapping.resolve_records([item], [], []), [], [])
            outputs, summary = module.make_outputs([item], [], result, [], {"responseFailures": failures})
            self.assertEqual(summary.get("status"), "unresolved")
            self.assertEqual(json.loads(outputs["manifest.json"]).get("status"), "unresolved")
            self.assertEqual(len(json.loads(outputs["response-failures.json"])["records"]), 1)

    def test_failure_intent_with_wrong_task_hash_is_unresolved(self):
        module = load_module(self)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "raw").mkdir()
            (root / "intents").mkdir()
            raw = root / "raw/wrong-hash.json"
            raw.write_text(json.dumps({"ok": False, "code": "network_error"}), encoding="utf-8")
            (root / "intents/wrong-hash.json").write_text(json.dumps({"dimension": "basic.registration", "keyword": A}), encoding="utf-8")
            try:
                rows, hits, attempts, sources = module.load_response_sources([], [raw])
            except ValueError as error:
                self.fail("untrusted intent was not isolated: " + str(error))
            self.assertEqual((rows, hits, attempts), ([], [], []))
            self.assertEqual(sources[0].get("failureReason"), "intent_task_hash_mismatch")

    def test_invalid_registration_code_is_rejected_instead_of_cached(self):
        module = load_module(self)
        data = response()["data"]
        data["统一社会信用代码"] = "0" * 18
        with self.assertRaisesRegex(ValueError, "credit code"):
            module.adapt_response(response(data=data), EVIDENCE)

    def test_original_file_change_cannot_be_accepted_as_the_same_baseline(self):
        module = load_module(self)
        self.assertTrue(callable(getattr(module, "verify_original_sources", None)), "original source verification is missing")
        expected = [{"path": str(ROOT / "original.csv"), "sha256": "a" * 64}]
        module.verify_original_sources(expected, expected)
        with self.assertRaisesRegex(ValueError, "original source SHA"):
            module.verify_original_sources([{**expected[0], "sha256": "b" * 64}], expected)

    def test_output_contract_has_records_and_hashes_and_escapes_csv_formula(self):
        module = load_module(self)
        item = institution(name="=SUM(A1)")
        baseline = module.mapping.resolve_records([item], [], [])
        result = module.enrich_records([item], [], baseline, [], [])
        outputs, summary = module.make_outputs([item], [], result, [], {"baselineSha256": "d" * 64})
        for name in ("registry-rows.json", "institutions-input.json", "queue.json", "attempted-queries.json", "institutions.json"):
            self.assertIn("records", json.loads(outputs[name]))
        self.assertEqual(summary["operatingRelationshipsVerified"], 0)
        self.assertIn("'=SUM(A1)", outputs["逐家主体反查.csv"].decode("utf-8-sig"))
        manifest = json.loads(outputs["manifest.json"])
        for name, record in manifest["outputs"].items():
            self.assertEqual(hashlib.sha256(outputs[name]).hexdigest(), record["sha256"])

    def test_review_csvs_match_queue_and_province_state_counts(self):
        module = load_module(self)
        items = [institution(), institution(id="site-2", name="乙敬老院", province="湖南省", city="长沙市")]
        baseline = module.mapping.resolve_records(items, [], [])
        result = module.enrich_records(items, [], baseline, [], [])
        result["queue"].append({"dimension": "basic.registration", "keyword": B,
            "province": "广东省", "city": "广州市", "institutionIds": ["site-1"],
            "requiresIdentityReview": False, "reason": "exact_search_name_missing_registration"})
        outputs, _ = module.make_outputs(items, [], result, [], {})
        for name in ("待查主体.csv", "分省反查统计.csv"):
            self.assertIn(name, outputs, "review CSV is missing: " + name)
        tasks = list(csv.DictReader(io.StringIO(outputs["待查主体.csv"].decode("utf-8-sig"))))
        self.assertEqual(tuple(tasks[0]), ("接口维度", "查询关键词", "省份", "城市", "机构ID", "待查原因", "预计单次积分"))
        self.assertEqual(len(tasks), len(result["queue"]))
        self.assertEqual({row["预计单次积分"] for row in tasks if row["接口维度"] == "basic.search"}, {"1"})
        self.assertEqual({row["预计单次积分"] for row in tasks if row["接口维度"] == "basic.registration"}, {"3"})
        self.assertTrue(all(row["待查原因"] for row in tasks))
        provinces = list(csv.DictReader(io.StringIO(outputs["分省反查统计.csv"].decode("utf-8-sig"))))
        expected_headers = ("省份", "机构总数", *module.mapping.STATE_LABELS.values())
        self.assertEqual(tuple(provinces[0]), expected_headers)
        self.assertEqual(len(provinces), 2)
        self.assertEqual(sum(int(row["机构总数"]) for row in provinces), len(items))
        for row in provinces:
            self.assertEqual(sum(int(row[label]) for label in module.mapping.STATE_LABELS.values()), int(row["机构总数"]))
        manifest = json.loads(outputs["manifest.json"])
        self.assertTrue({"待查主体.csv", "分省反查统计.csv"}.issubset(manifest["outputs"]))


if __name__ == "__main__":
    unittest.main()
