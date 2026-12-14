"""Previously omitted official business fields are restored from exact originals."""

import copy
import csv
import json
import unittest
from pathlib import Path

from scripts.guangdong_history_originals import supplemental_original_fields


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "data/private/guangdong-eldercare-source/research-batch15/cleaned/versions/v1-aa3bf6d7cd70aaae/cumulative-roster-candidates.csv"


class GuangdongHistoryOriginalsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads((ROOT / "public/data/guangdong-source-records.v1.json").read_text(encoding="utf-8"))["records"]
        approved = {(r["city"], r["sourceUrl"], r["evidenceType"]) for r in cls.records}
        with FROZEN.open(encoding="utf-8-sig", newline="") as stream:
            cls.rows = [row for row in csv.DictReader(stream)
                        if (row["city"], row["source_url"], row["evidence_type"]) in approved]

    def test_all_previously_unprojected_sources_have_exact_public_facts(self):
        restored = supplemental_original_fields(ROOT, self.records, self.rows)
        self.assertEqual(len(restored), 472)
        self.assertEqual(restored["gd-src-000210"]["address"], "深圳市龙华区观光路1310-1号")
        self.assertEqual(restored["gd-src-000210"]["nursingBeds"], 300)
        self.assertEqual(restored["gd-src-000347"]["statusAsPublished"], "运营中：是")
        self.assertEqual(restored["gd-src-000066"]["creditCode"], "12441802G19093792Q")
        self.assertEqual(restored["gd-src-000692"]["starLevel"], "五星级")
        self.assertIsNone(restored["gd-src-000692"]["district"])
        self.assertEqual(restored["gd-src-000693"]["district"], "惠城区")
        self.assertEqual(restored["gd-src-000081"]["totalBeds"], 166)
        self.assertEqual(restored["gd-src-000756"]["sourceAsOf"], "2026-10")
        self.assertEqual(restored["gd-src-000199"]["district"], "城区")
        self.assertIn("福利三区东路66号", restored["gd-src-000199"]["address"])
        self.assertEqual(restored["gd-src-000643"]["district"], "连平县")
        self.assertEqual(restored["gd-src-000048"]["district"], "龙川县")
        zhongshan = next(record for record in self.records if record["city"] == "中山")
        self.assertEqual(restored[zhongshan["id"]]["address"], "中山市横栏镇康复路3号")
        self.assertEqual(restored[zhongshan["id"]]["totalBeds"], 90)
        self.assertEqual(restored[zhongshan["id"]]["sourceAsOf"], "2026-10-10")
        self.assertEqual(restored["gd-src-000110"]["institutionNature"], "公办公营")
        self.assertEqual(restored["gd-src-000111"]["institutionNature"], "公建民营")
        self.assertEqual(restored["gd-src-000328"]["statusAsPublished"], "暂未运营")
        for facts in restored.values():
            self.assertEqual(facts["sourceHashRole"], "original-document")
            self.assertEqual(len(facts["sourceSha256"]), 64)
            self.assertTrue(facts.get("address"))
            self.assertNotIn("phone", facts)
            self.assertNotIn("legalRepresentative", facts)

    def test_wrong_name_or_source_cannot_receive_an_original_fact(self):
        for key, replacement in (("name", "其他同名机构"), ("sourceUrl", "https://example.com/")):
            records = copy.deepcopy(self.records)
            next(record for record in records if record["id"] == "gd-src-000210")[key] = replacement
            with self.assertRaisesRegex(ValueError, "identity|source"):
                supplemental_original_fields(ROOT, records, self.rows)

    def test_original_row_reference_is_validated_before_join(self):
        rows = copy.deepcopy(self.rows)
        index = next(i for i, record in enumerate(self.records) if record["id"] == "gd-src-000643")
        details = json.loads(rows[index]["details"])
        details["source_row"] = "21"
        rows[index]["details"] = json.dumps(details)
        with self.assertRaisesRegex(ValueError, "identity|row"):
            supplemental_original_fields(ROOT, self.records, rows)

    def test_zhongshan_original_row_reference_is_validated(self):
        rows = copy.deepcopy(self.rows)
        index = next(i for i, record in enumerate(self.records) if record["city"] == "中山")
        details = json.loads(rows[index]["details"])
        details["source_row"] = 5
        rows[index]["details"] = json.dumps(details)
        with self.assertRaisesRegex(ValueError, "identity|row"):
            supplemental_original_fields(ROOT, self.records, rows)


if __name__ == "__main__":
    unittest.main()
