"""Business facts omitted by the frozen CSV reach the public history catalog."""

import unittest

from scripts.build_guangdong_official_history import build_catalog, DONGGUAN_PATH, ROOT
from scripts.guangdong_additional_history import RosterTables


class AdditionalHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = build_catalog((ROOT / DONGGUAN_PATH).read_bytes(), [])["records"]

    def test_all_eight_original_rosters_reach_public_history(self):
        expected = {"深圳": 95, "广州": 30, "云浮": 27, "清远": 15,
                    "汕头": 42, "河源": 39, "惠州": 35, "韶关": 29}
        for city, count in expected.items():
            with self.subTest(city=city):
                selected = [record for record in self.records if record["city"] == city]
                self.assertEqual(len(selected), count)
                self.assertTrue(all(record["address"] and record["totalBeds"] is not None for record in selected))
                self.assertTrue(all(record["sourceHashRole"] == "original-document" for record in selected))

    def test_reordered_heyuan_repair_keeps_original_identity(self):
        record = next(record for record in self.records if record["recordId"] == "gd-src-000643")
        self.assertEqual(record["name"], "上坪镇敬老院")
        self.assertEqual(record["totalBeds"], 22)
        self.assertEqual(record["district"], "连平县")
        self.assertEqual(record["address"], "上坪镇辉公地坪105国道旁")
        self.assertEqual(record["sourceRow"], "原件第 32 行")
        other = next(record for record in self.records if record["recordId"] == "gd-src-000048")
        self.assertEqual(other["name"], record["name"])
        self.assertEqual(other["district"], "龙川县")
        self.assertEqual(other["totalBeds"], 28)

    def test_dates_and_administrative_ownership_are_not_inferred(self):
        shenzhen = next(record for record in self.records if record["name"] == "深圳市养老护理院")
        self.assertIsNone(shenzhen["sourceAsOf"])
        self.assertIsNone(shenzhen["district"])
        self.assertEqual(shenzhen["totalBeds"], 730)
        self.assertEqual(shenzhen["nursingBeds"], 730)
        huizhou = next(record for record in self.records if record["name"] == "惠州市华健养护院")
        self.assertEqual(huizhou["district"], "惠城区")
        self.assertEqual(huizhou["sourceAsOf"], "2025-10")
        self.assertIsNone(huizhou["starLevel"])

    def test_nested_table_and_rowspan_keep_column_meaning(self):
        parser = RosterTables()
        parser.feed('<table><tr><td><table><tr><td rowspan="2">区</td><td>A</td></tr>'
                    '<tr><td>B</td></tr></table></td></tr></table>')
        self.assertIn([["区", "A"], ["区", "B"]], parser.tables)

    def test_heyuan_original_month_is_separate_from_publication_date(self):
        records = [record for record in self.records if record["city"] == "河源"]
        self.assertEqual(len(records), 39)
        self.assertTrue(all(record["sourceAsOf"] == "2026-05" for record in records))
        self.assertTrue(all(record["sourcePublishedAt"] == "2026-05-26" for record in records))

    def test_haizhu_original_month_is_separate_from_publication_date(self):
        records = [record for record in self.records if record["city"] == "广州"]
        self.assertEqual(len(records), 30)
        self.assertTrue(all(record["sourceAsOf"] == "2026-09" for record in records))
        self.assertTrue(all(record["sourcePublishedAt"] == "2026-10-08" for record in records))

    def test_jiaoling_original_year_does_not_become_a_precise_date(self):
        records = [record for record in self.records
                   if record["recordId"] in {f"gd-src-{number:06d}" for number in range(644, 649)}]
        self.assertEqual(len(records), 5)
        self.assertTrue(all(record["sourceAsOf"] == "2026年" for record in records))
        self.assertTrue(all(record["sourcePublishedAt"] == "2026-09-03" for record in records))

    def test_shaoguan_original_year_is_separate_from_publication_date(self):
        records = [record for record in self.records if record["city"] == "韶关"]
        self.assertEqual(len(records), 29)
        self.assertTrue(all(record["sourceAsOf"] == "2025年" for record in records))
        self.assertTrue(all(record["sourcePublishedAt"] == "2025-11-20 11:01:35" for record in records))


if __name__ == "__main__":
    unittest.main()
