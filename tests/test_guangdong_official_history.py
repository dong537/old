"""Public historical facts stay separate from the original source observation."""

import hashlib
import copy
import json
import unittest
from pathlib import Path

from scripts.build_guangdong_official_history import build_catalog


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/private/guangdong-eldercare-source/research-batch5/pearl/raw/dongguan-2024-07.html"
QCC_CHUNK = ROOT / "public/data/qcc-institutions/p-ee410024807c/c-82a1c1f6deb7/chunk-001.v1.json"
SOURCE_SHA256 = "6a0f6bc4d737862e9895905d86c56cb89dd44e2fde6eb40d22796e4fa52371cb"


class GuangdongOfficialHistoryTests(unittest.TestCase):
    def setUp(self):
        self.source_bytes = SOURCE.read_bytes()
        self.qcc_records = json.loads(QCC_CHUNK.read_text(encoding="utf-8"))["records"]

    def test_frozen_official_source_projects_public_history_with_exact_provenance(self):
        self.assertEqual(hashlib.sha256(self.source_bytes).hexdigest(), SOURCE_SHA256)
        catalog = build_catalog(self.source_bytes, self.qcc_records)

        self.assertEqual(catalog["schemaVersion"], 1)
        self.assertEqual(catalog["snapshotId"], "v1-aa3bf6d7cd70aaae-official-history")
        self.assertEqual(len(catalog["records"]), 781)
        self.assertEqual(sum(record["city"] == "东莞" for record in catalog["records"]), 43)
        history = next(record for record in catalog["records"] if record["recordId"] == "gd-src-000673")
        self.assertEqual(history["recordId"], "gd-src-000673")
        self.assertEqual(history["sourceAsOf"], "2024 年 7 月")
        self.assertEqual(history["sourceRow"], "官方序号 25")
        self.assertEqual(history["sourceSha256"], SOURCE_SHA256)
        self.assertEqual(history["creditCode"], "12441900457229665F")
        self.assertEqual(history["filingNumber"], "44190056")
        self.assertEqual(history["address"], "东莞市企石镇宝华路115号")
        self.assertEqual(history["totalBeds"], 50)
        self.assertEqual(history["nursingBeds"], 50)
        self.assertEqual(history["residentCount"], 55)
        self.assertEqual(history["vacantBeds"], 0)
        self.assertEqual(history["medicalCareIntegration"], "是")
        self.assertEqual(history["designatedMedicalInsurance"], "是")
        self.assertNotIn("phone", history)
        self.assertNotIn("legalRepresentative", history)
        self.assertNotIn("registrar", history)

    def test_associations_compare_credit_code_and_address_without_claiming_missing_address(self):
        history = next(record for record in build_catalog(self.source_bytes, self.qcc_records)["records"] if record["recordId"] == "gd-src-000673")
        associations = {item["referenceId"]: item for item in history["associations"]}

        self.assertEqual(set(associations), {"qi-6bc157e26959-32157", "qi-6bc157e26959-32175"})
        self.assertEqual(associations["qi-6bc157e26959-32157"]["status"], "address-unavailable")
        self.assertEqual(associations["qi-6bc157e26959-32157"]["creditCodeMatch"], "match")
        self.assertEqual(associations["qi-6bc157e26959-32157"]["addressMatch"], "reference-missing")
        self.assertEqual(associations["qi-6bc157e26959-32175"]["status"], "verified")
        self.assertEqual(associations["qi-6bc157e26959-32175"]["creditCodeMatch"], "match")
        self.assertEqual(associations["qi-6bc157e26959-32175"]["addressMatch"], "match")

    def test_frozen_business_fields_are_kept_without_inventing_empty_values(self):
        records = build_catalog(self.source_bytes, self.qcc_records)["records"]
        jiangmen = next(record for record in records if record["name"] == "江门市社会福利院")
        self.assertEqual(jiangmen["totalBeds"], 650)
        self.assertEqual(jiangmen["address"], "江门市江海区江南街道田良里1号之3")
        self.assertEqual(jiangmen["sourceAsOf"], "2026-08-31")
        self.assertIsNone(jiangmen["nursingBeds"])
        self.assertEqual(jiangmen["associations"], [])
        self.assertTrue(any(record["totalBeds"] is None and record["address"] for record in records))

    def test_gaozhou_workbook_restores_dated_address_without_personal_contacts(self):
        records = build_catalog(self.source_bytes, self.qcc_records)["records"]
        maoming = [record for record in records if record["city"] == "茂名"]
        self.assertEqual(len(maoming), 26)
        history = next(record for record in maoming if record["recordId"] == "gd-src-000756")
        self.assertEqual(history["sourceAsOf"], "2026-10")
        self.assertEqual(history["sourcePublishedAt"], "2026-11-04")
        self.assertEqual(history["sourceSha256"], "f294524d6e78906f5189ec6ed22059f5b2053574e21790da312d5ec2b4a9fa75")
        self.assertEqual(history["sourceRow"], "Sheet1!A3:F3;序号1")
        self.assertEqual(history["district"], "高州市")
        self.assertEqual(history["institutionNature"], "公办")
        self.assertEqual(history["address"], "广东省茂名市高州市分界镇世华工业园区")
        self.assertEqual(history["statusAsPublished"], "正常在营")
        self.assertIsNone(history["totalBeds"])
        self.assertNotIn("吕和斌", json.dumps(history, ensure_ascii=False))
        self.assertNotIn("13828617340", json.dumps(history, ensure_ascii=False))

    def test_shanwei_image_and_zhongshan_workbook_fields_reach_public_history(self):
        records = build_catalog(self.source_bytes, self.qcc_records)["records"]
        shanwei = [record for record in records if record["city"] == "汕尾"]
        self.assertEqual(len(shanwei), 11)
        history = next(record for record in shanwei if record["recordId"] == "gd-src-000199")
        self.assertEqual(history["sourceAsOf"], "2026-07-06")
        self.assertEqual(history["sourceSha256"], "7aeafec77644a56219401bb7107ccd31b7ab7879a21445d312af368ce5393fe8")
        self.assertEqual(history["district"], "城区")
        self.assertIn("福利三区东路66号", history["address"])
        self.assertIsNone(history["totalBeds"])
        self.assertIsNone(history["nursingBeds"])
        self.assertEqual(history["associations"], [])

        zhongshan = [record for record in records if record["city"] == "中山"]
        self.assertEqual(len(zhongshan), 29)
        self.assertTrue(all(record["address"] for record in zhongshan))
        self.assertTrue(all(record["sourceAsOf"] == "2026-10-10" for record in zhongshan))
        self.assertEqual(zhongshan[0]["address"], "中山市横栏镇康复路3号")
        self.assertEqual(zhongshan[0]["totalBeds"], 90)

    def test_jiangmen_original_operating_mode_reaches_public_history(self):
        records = build_catalog(self.source_bytes, self.qcc_records)["records"]
        history = next(record for record in records if record["recordId"] == "gd-src-000110")
        self.assertEqual(history["institutionNature"], "公办公营")
        self.assertEqual(history["sourceSha256"], "fe9938a42c67ab1aca5bed55f86c4db0de406411ae83c8ff2fc9570c6d951bf0")
        self.assertEqual(history["sourceHashRole"], "original-document")

    def test_modified_original_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            build_catalog(self.source_bytes + b"changed", self.qcc_records)

    def test_zhaoqing_original_building_area_preserves_decimal_precision(self):
        records = [record for record in build_catalog(self.source_bytes, self.qcc_records)["records"] if record["city"] == "肇庆"]
        self.assertEqual(len(records), 75)
        self.assertEqual(records[0]["buildingAreaSquareMeters"], 1928)
        self.assertEqual(records[2]["buildingAreaSquareMeters"], 1319.15)
        self.assertEqual(records[-1]["buildingAreaSquareMeters"], 5678)
        self.assertTrue(all(record["sourceAsOf"] == "2026-05" for record in records))

    def test_same_credit_code_outside_guangdong_does_not_create_an_association(self):
        references = copy.deepcopy(self.qcc_records)
        for record in references:
            record["sourceFields"]["省份"] = "北京市"
        records = build_catalog(self.source_bytes, references)["records"]
        self.assertTrue(all(not record["associations"] for record in records))


if __name__ == "__main__":
    unittest.main()
